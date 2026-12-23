"""Foreground CORE pilot on private pipes inherited from its launching client."""
import argparse
from dataclasses import asdict
import json
import os
import select
import signal
import sqlite3
import stat
import sys

from boot_clock import elapsed_seconds
from install_state import InstallationBusy, StateIncompatible
from local_core import LocalCore
from panel_refresh import PanelRefresh
from panel_status import publish_stopping_from_launcher

MAX_LINE = 64
TICK_SECONDS = 1.0


def _reply(data):
    line = json.dumps(data, separators=(",", ":"), allow_nan=False).encode("ascii") + b"\n"
    # A slow parent does not block the heartbeat or graceful shutdown. Each
    # reply is below the minimum POSIX PIPE_BUF and is written in one call.
    written = os.write(1, line)
    if written != len(line):
        raise BlockingIOError


def serve(core, stopping, panel=None, body_pilot=None, auto_adapt=None, status_port=None, object_mount=None, sensor_fixture=None):
    pending = b""
    next_tick = elapsed_seconds()
    panel_status = "waiting"
    while not stopping():
        now = elapsed_seconds()
        if now >= next_tick:
            health = core.tick_from_launcher()
            if object_mount is not None and health.state == "ready":
                object_mount.start_when_ready()
            if sensor_fixture is not None:
                sensor_fixture.advance(object_mount.sensor_binding() if health.state == "ready" else None)
            if auto_adapt is not None and health.state == "ready":
                auto_adapt.start_when_ready()
            if panel is not None:
                try:
                    if panel.refresh_if_due() is not None:
                        panel_status = "exported"
                except (OSError, ValueError, sqlite3.Error):
                    # The last complete snapshot may still exist, but the
                    # reader independently checks its age. Do not retry here.
                    panel_status = "unavailable"
            next_tick = elapsed_seconds() + TICK_SECONDS
        ready, _, _ = select.select([0], [], [], max(0, next_tick - elapsed_seconds()))
        if stopping():
            return 0
        if not ready:
            continue
        chunk = os.read(0, MAX_LINE)
        if not chunk:
            return 0
        pending += chunk
        while b"\n" in pending:
            command, pending = pending.split(b"\n", 1)
            if len(command) > MAX_LINE:
                _reply({"status": "invalid_frame"})
                return 2
            if command == b"status":
                reply = {"status": "ok", "health": asdict(core.snapshot())}
                if panel is not None:
                    reply["panel_export"] = panel_status
                if auto_adapt is not None:
                    reply["auto_adapt"] = auto_adapt.status()
                if object_mount is not None:
                    reply["object_mount"] = object_mount.status()
                if sensor_fixture is not None:
                    sensor_fixture.advance(object_mount.sensor_binding()
                                           if reply["health"]["state"] == "ready" else None)
                    reply["object_sensor_fixture"] = sensor_fixture.status()
                _reply(reply)
            elif status_port is not None and command == b"status_endpoint":
                _reply({"status": "ok", **status_port.handoff()})
            elif body_pilot is not None and command.startswith(b"pilot "):
                _reply(body_pilot.request(command) if core.snapshot().state == "ready"
                       else {"status": "not_ready"})
            else:
                _reply({"status": "denied"})
        if len(pending) > MAX_LINE:
            _reply({"status": "invalid_frame"})
            return 2
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", required=True, help="existing private pilot directory")
    parser.add_argument("--panel-dir", help="explicit existing private status directory")
    parser.add_argument("--body-fixture-pilot", action="store_true",
                        help="enable fixed synthetic body commands on private pipes only")
    parser.add_argument("--fixture-frame-fd", type=int, help="inherited synthetic input pipe")
    parser.add_argument("--auto-adapt", action="store_true",
                        help="observe local device changes and use explicitly supplied fixture input")
    parser.add_argument("--loopback-status", action="store_true",
                        help="read-only IPv4 loopback status (preferred port 1337)")
    parser.add_argument("--object-passport-fd", type=int,
                        help="read one local object passport through a private inherited pipe")
    parser.add_argument("--object-presence-fd", type=int,
                        help="optional private pipe that stays empty until the object detaches")
    parser.add_argument("--object-sensor-fixture-fds", type=int, nargs=2,
                        metavar=("REQUEST_FD", "RESPONSE_FD"),
                        help="local synthetic range challenge and response pipes")
    args = parser.parse_args(argv)
    if args.object_presence_fd is not None and args.object_passport_fd is None:
        parser.error("object presence requires a passport")
    object_fds = [fd for fd in (args.object_passport_fd, args.object_presence_fd) if fd is not None]
    if args.object_sensor_fixture_fds is not None:
        if args.object_presence_fd is None:
            parser.error("object sensor fixture requires monitored presence")
        object_fds.extend(args.object_sensor_fixture_fds)
    if object_fds:
        if (min(object_fds) < 3 or args.body_fixture_pilot or len(object_fds) != len(set(object_fds))
                or args.fixture_frame_fd in object_fds):
            parser.error("object passport and presence require distinct private pipes and no body fixture")
        pipe_identities = set()
        for fd in object_fds:
            try:
                f = os.fstat(fd)
                fifo = stat.S_ISFIFO(f.st_mode)
                key = (f.st_dev, f.st_ino)
            except OSError:
                fifo = False
            if not fifo or key in pipe_identities:
                parser.error("object passport, presence and fixture require distinct pipes")
            pipe_identities.add(key)
            os.set_inheritable(fd, False)
    if args.fixture_frame_fd is not None and not args.body_fixture_pilot:
        parser.error("fixture frame input requires --body-fixture-pilot")
    if args.body_fixture_pilot and args.panel_dir is not None:
        parser.error("body fixture cannot publish panel status")
    if not all(stat.S_ISFIFO(os.fstat(fd).st_mode) for fd in (0, 1)):
        print("private_client_pipes_required", file=sys.stderr)
        return 2
    os.set_blocking(1, False)
    stop = False

    def request_stop(*_):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    try:
        with LocalCore(args.state_dir) as core:
            panel = None if args.panel_dir is None else PanelRefresh(core, args.panel_dir)
            body_pilot = None
            if args.body_fixture_pilot:
                from body_local_pilot import BodyLocalPilot
                source = None
                if args.fixture_frame_fd is not None:
                    from fixture_frame_pipe import FixtureFramePipe
                    try:
                        source = FixtureFramePipe(args.fixture_frame_fd)
                    except (OSError, ValueError):
                        print("fixture_frame_pipe_required", file=sys.stderr)
                        return 2
                try:
                    body_pilot = BodyLocalPilot(args.state_dir, source,
                                                report_attachment=core.set_body_from_launcher)
                except BaseException:
                    if source is not None:
                        source.close()
                    raise
            auto_adapt = None
            if args.auto_adapt or (args.object_passport_fd is None and not args.body_fixture_pilot):
                from auto_adapt_boot import AutoAdaptBoot
                auto_adapt = AutoAdaptBoot(body_pilot, search_connectors=True, monitor_changes=True)
            object_mount = None
            if args.object_passport_fd is not None:
                from object_mount import ObjectMount
                object_mount = ObjectMount(args.state_dir, args.object_passport_fd, args.object_presence_fd,
                                           report_attachment=core.set_body_from_launcher)
            sensor_fixture = None
            if args.object_sensor_fixture_fds is not None:
                from object_sensor_fixture import ObjectSensorFixture
                sensor_fixture = ObjectSensorFixture(*args.object_sensor_fixture_fds)
            status_port = None
            try:
                if args.loopback_status:
                    from loopback_status import LoopbackStatus
                    status_port = LoopbackStatus(lambda: core.snapshot().state)
                return serve(core, lambda: stop, panel, body_pilot, auto_adapt, status_port, object_mount, sensor_fixture)
            finally:
                if auto_adapt is not None:
                    auto_adapt.close()
                if sensor_fixture is not None:
                    sensor_fixture.close()
                if object_mount is not None:
                    object_mount.close()
                if status_port is not None:
                    status_port.close()
                if body_pilot is not None:
                    body_pilot.close()
                if panel is not None:
                    try:
                        publish_stopping_from_launcher(core, args.panel_dir)
                    except (OSError, ValueError, sqlite3.Error):
                        # The reader still expires the previous snapshot.
                        pass
    except BrokenPipeError:
        return 0
    except BlockingIOError:
        print("local_client_backpressure", file=sys.stderr)
        return 2
    except (InstallationBusy, StateIncompatible) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error):
        print("local_service_io_error", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
