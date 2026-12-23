"""Small opt-in read-only status endpoint; IPv4 loopback, no remote access."""
import errno
import hmac
import json
import os
import re
import secrets
import socket
from threading import Event, Thread
import time

HOST = "127.0.0.1"
PREFERRED_PORT = 1337
LIMIT = 4096
TIMEOUT = 0.4
_END = b"\r\n\r\n"
_HEADER = re.compile(rb"[A-Za-z0-9-]{1,48}")
_STATES = frozenset({"starting", "ready", "degraded", "paused", "needs_reconciliation", "stopping"})


def request_status(data, host, token):
    """Allow just one bodyless, authenticated status request."""
    if type(data) is not bytes or len(data) > LIMIT or not data.endswith(_END):
        return 400
    lines = data[:-4].split(b"\r\n")
    if len(lines) > 24:
        return 400
    parts = lines[0].split(b" ")
    if len(parts) != 3 or parts[2] != b"HTTP/1.1":
        return 400
    headers = {}
    for line in lines[1:]:
        name, sep, value = line.partition(b":")
        name = name.lower()
        value = value.strip(b" \t")
        if (not sep or not _HEADER.fullmatch(name) or name in headers
                or any(c < 32 or c >= 127 for c in value)):
            return 400
        headers[name] = value
    if (headers.get(b"host") != host or b"origin" in headers or b"transfer-encoding" in headers
            or headers.get(b"content-length", b"0") != b"0"):
        return 403
    if not hmac.compare_digest(headers.get(b"authorization", b""), b"Bearer " + token):
        return 403
    if parts[0] != b"GET":
        return 405
    if parts[1] != b"/status":
        return 404
    return 200


class LoopbackStatus:
    def __init__(self, state, *, preferred_port=PREFERRED_PORT):
        if type(preferred_port) is not int or (preferred_port and not 1024 <= preferred_port <= 65535):
            raise ValueError("invalid_preferred_status_port")
        self._state = state
        self._preferred_port = preferred_port
        self._fallback = False
        self._token = secrets.token_urlsafe(32).encode("ascii")
        self._stop = Event()
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if os.name == "posix":
                # Permit a clean listener restart while its old connections
                # finish; do not enable SO_REUSEPORT or displace a listener.
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                listener.bind((HOST, preferred_port))
            except OSError as exc:
                if not preferred_port or exc.errno != errno.EADDRINUSE:
                    raise
                listener.bind((HOST, 0))
                self._fallback = True
            listener.listen(4)
            listener.settimeout(0.1)
            self._port = listener.getsockname()[1]
            self._listener = listener
            self._thread = Thread(target=self._serve, daemon=True)
            self._thread.start()
        except BaseException:
            listener.close()
            raise

    def handoff(self):
        """For the launching client on inherited pipes only."""
        return {"host": HOST, "port": self._port, "path": "/status",
                "preferred_port": self._preferred_port, "fallback": self._fallback,
                "token": self._token.decode("ascii")}

    def _serve(self):
        while not self._stop.is_set():
            try:
                connection, _ = self._listener.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            with connection:
                try:
                    self._respond(connection)
                except OSError:
                    pass

    def _respond(self, connection):
        data = bytearray()
        deadline = time.monotonic() + TIMEOUT
        while len(data) < LIMIT and _END not in data:
            left = deadline - time.monotonic()
            if left <= 0 or self._stop.is_set():
                return
            connection.settimeout(left)
            chunk = connection.recv(LIMIT - len(data))
            if not chunk:
                return
            data += chunk
        host = f"{HOST}:{self._port}".encode("ascii")
        code = request_status(bytes(data), host, self._token)
        if code == 200 and not self._stop.is_set():
            try:
                state = self._state()
            except Exception:
                state = "degraded"
            if state not in _STATES:
                state = "degraded"
            result = {"schema": "bogom.core.loopback-status/v1", "state": state}
        else:
            result = {"status": "denied"}
        body = json.dumps(result, separators=(",", ":")).encode("ascii")
        connection.settimeout(TIMEOUT)
        head = (f"HTTP/1.1 {code} {'OK' if code == 200 else 'Rejected'}\r\n"
                f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n"
                "Cache-Control: no-store\r\nConnection: close\r\n\r\n").encode("ascii")
        connection.sendall(head + body)

    def close(self):
        self._stop.set()
        self._listener.close()
        self._thread.join(timeout=1.0)
