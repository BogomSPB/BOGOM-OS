"""Fixed synthetic commands for a trusted launcher on inherited local pipes."""
from dataclasses import asdict
from pathlib import Path

from body_adapt_demo import BodyAdaptFixture, FixtureSessionRead
from body_diaries import AVATAR, BODY_SCHEMA, NEW, OLD, BodyDiaries
from install_state import StateIncompatible, inspect_store
from self_model_demo import _SAMPLE
from virtual_turn import VirtualRoom

_BODIES = {b.body_id: b for b in (OLD, AVATAR, NEW)}
_TURN = {b'pilot turn right': 'right', b'pilot turn left': 'left'}
_ENTER = {b"pilot old": OLD, b"pilot avatar": AVATAR, b"pilot new": NEW}


class BodyLocalPilot:
    """No client-supplied bodies, permissions, observations, commands or paths."""

    def __init__(self, state_dir, frame_source=None, *, report_attachment=None):
        path = Path(state_dir) / "body-pilot.sqlite3"
        inspect_store(path, BODY_SCHEMA)
        self._store = BodyDiaries(path)
        path.chmod(0o600)
        self._adapt = BodyAdaptFixture(self._store, recipe_directory=path.parent)
        self._grant = ()
        self._source = frame_source
        self._report_attachment = report_attachment
        active = self._store.active_snapshot()
        self._epoch = active["session"] if active is not None else 0
        self._tick = self._store.latest_fixture_tick()
        self._body = None
        self._room = None
        if active is not None:
            previous = _BODIES.get(active["body"].get("body_id"))
            if previous is None or active["body"] != (asdict(previous) | {
                    "capabilities": list(previous.capabilities)}):
                raise StateIncompatible("unknown_body_fixture_state")
            self._enter(previous)

    def _enter(self, body):
        self._tick += 1
        self._epoch = self._store.enter(body, expected=self._epoch, tick=self._tick)
        self._body = body
        self._grant = ()
        self._room = VirtualRoom(self._epoch) if body == AVATAR else None
        if self._report_attachment is not None:
            # Only the fixed vision input identifies a direction in this fixture.
            interfaces = ("vision.observe",) if "vision" in body.capabilities else ()
            self._report_attachment(kind="avatar" if body == AVATAR else "device",
                                    body_id=body.body_id, capabilities=interfaces)

    def boot_from_supplied_source(self):
        # The launcher opted in and passed a private synthetic pipe. No paths
        # or permissions can be supplied in the client request.
        if self._source is None:
            return "not_supplied"
        if not self._source.connected():
            return "disconnected"
        self._enter(AVATAR)
        result = self.request(b"pilot frame")
        if result.get("frame_verified"):
            return "fixture_verified"
        return result.get("frame_result", "unverified")

    def boot_source_status(self):
        if self._source is None or not self._source.connected():
            return "disconnected"
        current = self._adapt.status("cup", self._grant, session=self._epoch, now=self._tick)
        return "fixture_verified" if current["fixture_frame_verified"] else "unverified"

    def close(self):
        if self._source is not None:
            self._source.close()

    def request(self, command):
        self._tick += 1
        if command in _ENTER:
            self._enter(_ENTER[command])
        elif command in _TURN:
            if self._room is None or self._source is not None:
                return {"status": "denied"}
            return {"status": "ok", "fixture": True, **self._room.test_turn(_TURN[command])}
        elif command not in (b"pilot status", b"pilot frame", b"pilot remember"):
            return {"status": "denied"}
        if self._body is None:
            return {"status": "no_fixture_body"}
        frame_result = None
        if self._source is not None and not self._source.connected():
            self._grant = ()
        if command == b"pilot frame" and self._body == AVATAR:
            frame_result, sample = (self._source.read(self._epoch) if self._source is not None
                                    else ("built_in_fixture", _SAMPLE))
            self._grant = () if sample is None else (FixtureSessionRead(self._epoch, self._tick + 4),)
            if sample is not None:
                status = self._adapt.verify_frame(sample, self._grant, session=self._epoch, now=self._tick)
                if status != "candidate_validated_in_fixture":
                    frame_result = status
        elif command == b"pilot remember":
            if self._body != AVATAR:
                return {"status": "denied"}
            self._store.remember("cup", "virtual desk", session=self._epoch,
                                 tick=self._tick, horizon=30)
        current = self._adapt.status("cup", self._grant, session=self._epoch, now=self._tick)
        last_seen = next((r["value"] for r in current["memory"]), None)
        report = {"status": "ok", "fixture": True, "body": current["body"],
                  "session": self._epoch, "frame_verified": current["fixture_frame_verified"],
                  "last_seen": last_seen, "learned_frame_order": current["learned_frame_order"],
                  "adapter_origin": current["adapter_origin"]}
        if self._source is not None:
            report["frame_source"] = "fixture_pipe" if self._source.connected() else "disconnected"
            if report["frame_source"] == "disconnected":
                self._grant = ()
                report["frame_verified"] = False
                report["learned_frame_order"] = None
                report["adapter_origin"] = None
            if frame_result is not None:
                report["frame_result"] = frame_result
        return report
