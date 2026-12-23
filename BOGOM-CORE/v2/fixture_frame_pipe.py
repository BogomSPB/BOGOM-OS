"""One fixed synthetic test pattern over a launcher-inherited anonymous pipe."""
import fcntl
import os
import select
import stat
import time

_PACKET_BYTES = 24  # Eight-byte session number plus fixed 16-byte ADAPT sample.


class FixtureFramePipe:
    """Bounded reads; not a camera driver or permission to open a device."""

    def __init__(self, fd):
        if (type(fd) is not int or fd <= 2 or not stat.S_ISFIFO(os.fstat(fd).st_mode)
                or fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE != os.O_RDONLY):
            raise ValueError("fixture_frame_pipe_required")
        self._fd = fd
        os.set_blocking(fd, False)

    def close(self):
        if self._fd is not None:
            fd, self._fd = self._fd, None
            os.close(fd)

    def connected(self):
        if self._fd is None:
            return False
        poll = select.poll()
        poll.register(self._fd, select.POLLHUP | select.POLLERR | select.POLLNVAL)
        if poll.poll(0):
            self.close()
            return False
        return True

    def read(self, session):
        """Return a fresh packet or discard the partial pipe on framing failure."""
        if not self.connected():
            return "source_disconnected", None
        deadline = time.monotonic() + 0.25
        data = bytearray()
        while len(data) < _PACKET_BYTES:
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([self._fd], [], [], left)[0]:
                if data:
                    self.close()
                    return "incomplete_packet", None
                return "source_timeout", None
            try:
                chunk = os.read(self._fd, _PACKET_BYTES - len(data))
            except BlockingIOError:
                continue
            if not chunk:
                self.close()
                return "source_disconnected", None
            data += chunk
        if not self.connected():
            return "source_disconnected", None
        if int.from_bytes(data[:8], "big") != session:
            return "wrong_session", None
        return "received", bytes(data[8:])
