"""One proof of response from a trusted local synthetic range adapter."""
import json
import os
import secrets
import select
import time

INTERFACE = "fixture.range.v1"
LIMIT = 1024
WINDOW = 2.0
TTL = 3.0
EXPECTED = b"\t800\n"


class ObjectSensorFixture:
    def __init__(self, request_fd, response_fd, *, now=time.monotonic):
        self._request, self._response, self._now = request_fd, response_fd, now
        for fd in (request_fd, response_fd):
            os.set_blocking(fd, False)
        self._poll = select.poll()
        self._poll.register(request_fd, select.POLLOUT)
        self._poll.register(response_fd, select.POLLIN)
        self._body = self._expected = None
        self._buf = bytearray()
        self._limit = 0.0
        self._state = "waiting_for_object"

    def _stop(self, reason):
        self._state = reason
        self._expected = None
        self._buf.clear()
        self.close()

    def close(self):
        for attr in ("_request", "_response"):
            fd = getattr(self, attr)
            if fd is not None:
                setattr(self, attr, None)
                os.close(fd)

    def advance(self, binding):
        if self._response is None:
            return
        if binding is None:
            if self._body is not None:
                self._stop("binding_lost")
            return
        if self._body is not None and self._body != binding:
            self._stop("binding_lost")
            return
        now = self._now()
        if self._body is None:
            object_id, diary_session, interfaces = binding
            if INTERFACE not in interfaces:
                self._stop("interface_not_declared")
                return
            self._body = binding
            msg = json.dumps({"object_id": object_id, "diary_session": diary_session,
                              "nonce": secrets.token_hex(16), "interface": INTERFACE},
                             separators=(",", ":"), ensure_ascii=True).encode("ascii")
            try:
                if os.write(self._request, msg + b"\n") != len(msg) + 1:
                    raise BlockingIOError
            except OSError:
                self._stop("adapter_unavailable")
                return
            self._expected = msg + EXPECTED
            self._state = "awaiting_fixture"
            self._limit = now + WINDOW
        if now >= self._limit:
            self._stop("expired" if self._state == "fixture_verified" else "timed_out")
            return
        events = dict(self._poll.poll(0))
        # A final response may still be buffered after its writer has exited.
        # Both adapter endpoints must be live when a confirmation is observed.
        if any(mask & (select.POLLERR | select.POLLHUP | select.POLLNVAL)
               for mask in events.values()):
            self._stop("adapter_disconnected")
            return
        if not events.get(self._response, 0) & select.POLLIN:
            return
        try:
            chunk = os.read(self._response, LIMIT + 1 - len(self._buf))
        except BlockingIOError:
            return
        except OSError:
            self._stop("adapter_unavailable")
            return
        if not chunk:
            self._stop("adapter_disconnected")
            return
        if self._state != "awaiting_fixture":
            self._stop("unexpected_adapter_data")
            return
        self._buf.extend(chunk)
        if len(self._buf) > LIMIT:
            self._stop("fixture_rejected")
        elif b"\n" in self._buf:
            if self._buf != self._expected:
                self._stop("fixture_rejected")
                return
            self._buf.clear()
            self._expected = None
            self._limit = now + TTL
            self._state = "fixture_verified"

    def status(self):
        return {"interface": INTERFACE, "state": self._state,
                "real_sensor_verified": False, "movement_enabled": False}
