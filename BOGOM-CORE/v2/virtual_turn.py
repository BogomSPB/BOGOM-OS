"""Simulated turn verified by pixels, never by the angle in a receipt."""
from dataclasses import dataclass

WIDTH, HEIGHT = 64, 32
WORLD, BODY = "virtual-room", "avatar"
RED, BLUE = bytes((255, 24, 24)), bytes((24, 24, 255))


@dataclass(frozen=True)
class Frame:
    world: str
    body: str
    session: int
    sequence: int
    rgb: bytes


@dataclass(frozen=True)
class DispatchReceipt:
    world: str
    body: str
    session: int
    direction: str
    boundary: int
    accepted: bool


def center_marker(frame):
    if (type(frame) is not Frame or type(frame.rgb) is not bytes
            or len(frame.rgb) != WIDTH * HEIGHT * 3):
        return None
    samples = [frame.rgb[(y * WIDTH + x) * 3:(y * WIDTH + x) * 3 + 3]
               for y in range(14, 18) for x in range(30, 34)]
    return "red" if samples.count(RED) >= 12 else "blue" if samples.count(BLUE) >= 12 else None


def verify_turn(before, receipt, after):
    """No scene coordinates, angle or acknowledgement alone can confirm a turn."""
    if type(receipt) is not DispatchReceipt or receipt.accepted is not True:
        return "not_accepted"
    if (type(before) is not Frame or type(after) is not Frame or
            (before.world, before.body, before.session) != (receipt.world, receipt.body, receipt.session) or
            (after.world, after.body, after.session) != (receipt.world, receipt.body, receipt.session)):
        return "wrong_source"
    if (not all(type(n) is int and n >= 0 for n in
                (before.sequence, receipt.boundary, after.sequence))
            or not before.sequence <= receipt.boundary < after.sequence):
        return "no_fresh_frame"
    expected = {"right": ("red", "blue"), "left": ("blue", "red")}.get(receipt.direction)
    if expected is None or (center_marker(before), center_marker(after)) != expected:
        return "unconfirmed"
    return "confirmed"


class VirtualRoom:
    """Tiny offline CPU renderer. Its state is not passed to the verifier."""

    def __init__(self, session):
        self._session = session
        self._sequence = 0
        self._yaw = 0

    def capture(self):
        image = bytearray(WIDTH * HEIGHT * 3)
        for degrees, color in ((0, RED), (35, BLUE)):
            offset = degrees - self._yaw
            if abs(offset) > 25:
                continue
            center = round(WIDTH / 2 + offset * WIDTH / 50)
            for y in range(10, 22):
                for x in range(max(0, center - 6), min(WIDTH, center + 6)):
                    i = (y * WIDTH + x) * 3
                    image[i:i + 3] = color
        self._sequence += 1
        return Frame(WORLD, BODY, self._session, self._sequence, bytes(image))

    def apply_fixture(self, direction):
        if direction not in ("right", "left"):
            raise ValueError("unsupported fixture direction")
        self._yaw += 35 if direction == "right" else -35
        return self.acknowledge(direction)

    def acknowledge(self, direction, *, accepted=True):
        return DispatchReceipt(WORLD, BODY, self._session, direction, self._sequence, accepted)

    def test_turn(self, direction):
        before = self.capture()
        receipt = self.apply_fixture(direction)
        after = self.capture()
        return {"result": verify_turn(before, receipt, after), "accepted": receipt.accepted,
                "before": center_marker(before), "after": center_marker(after),
                "source": "virtual_cpu_fixture"}
