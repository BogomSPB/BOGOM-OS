"""Simulate handoff from CORE diaries to a fresh ADAPT check in each session."""
import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile

from adapt_inventory import ChannelHint, ExistingReadGrant
from adapt_simulator import Offer, PIXELS
from body_diaries import AVATAR, NEW, OLD, BodyDiaries
from self_model_demo import FixtureSelfCheck, _SAMPLE

_CHANNEL = "fixture.avatar.camera"
_OFFER = Offer(ChannelHint(_CHANNEL, "vision", True), "fixture.future", 7)


@dataclass(frozen=True)
class FixtureSessionRead:
    """A trusted scenario input, not a credential and not issued by this bridge."""
    session: int
    expires_at: int


def _reads(grants, session):
    return tuple(ExistingReadGrant(_CHANNEL, g.expires_at) for g in grants
                 if type(g) is FixtureSessionRead and type(g.session) is int and g.session == session)


class BodyAdaptFixture:
    """A synthetic bridge only, with no external transport or hardware permission."""

    def __init__(self, diaries, *, recipe_directory=None):
        self._diaries = diaries
        self._recipe_directory = recipe_directory
        self._check = None
        self._session = None

    def _recipe_path(self, body):
        if self._recipe_directory is None:
            return None
        binding = ("fixture.frame-order.1", body["body_id"], body["world"], body["firmware"],
                   _CHANNEL, _OFFER.protocol, _OFFER.version)
        key = hashlib.sha256(json.dumps(binding).encode("ascii")).hexdigest()
        return Path(self._recipe_directory) / ("fixture-adapter-" + key + ".order")

    @staticmethod
    def _read_order(path):
        if path is not None:
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
                with os.fdopen(fd, "rb") as source:
                    if stat.S_ISREG(os.fstat(fd).st_mode):
                        data = source.read(4)
                        if sorted(data) == sorted(b"RGB"):
                            return data.decode("ascii")
            except OSError:
                pass
        return None

    @staticmethod
    def _save_order(path, order):
        # Атомарно сохраняем три байта правила. Разрешение или изображение сюда не попадает.
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
                tmp = Path(out.name)
                out.write(order.encode("ascii"))
                out.flush()
                os.fsync(out.fileno())
            os.replace(tmp, path)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)

    def _active(self, expected, now):
        active = self._diaries.active_snapshot()
        if (type(expected) is not int or active is None or active["session"] != expected
                or type(now) is not int or now < active["since"]):
            raise PermissionError("fixture_session_not_current")
        if expected != self._session:
            self._session = expected
            self._check = None
        return active

    @staticmethod
    def _bound(active):
        body = active["body"]
        return (body["body_id"] == AVATAR.body_id and body["kind"] == AVATAR.kind
                and body["world"] == AVATAR.world and "vision" in body["capabilities"])

    def verify_frame(self, sample, grants, *, session, now):
        active = self._active(session, now)
        if not self._bound(active):
            return "fixture_camera_not_bound"
        path = self._recipe_path(active["body"])
        if self._check is None:
            self._check = FixtureSelfCheck(offer=_OFFER, description=None, calibration=(b"NEXT", PIXELS),
                                           cached_order=self._read_order(path))
        reads = _reads(grants, session)
        result = self._check.verify(sample, reads, now=now)
        # Another coordinator using the same store may have moved on during the check.
        self._active(session, now)
        if path is not None and result == "candidate_validated_in_fixture":
            check = self._check.report(reads, now=now)["fixture_check"]
            if self._read_order(path) != check["learned_order"]:
                try:
                    self._save_order(path, check["learned_order"])
                except OSError:
                    # Локальная проверка кадра действительна и на носителе только для чтения.
                    pass
        return result

    def status(self, topic, grants, *, session, now):
        active = self._active(session, now)
        bound = self._bound(active)
        check = (self._check.report(_reads(grants, session), now=now)["fixture_check"]
                 if bound and self._check is not None else {})
        memory = self._diaries.recall(topic, tick=now)
        self._active(session, now)
        return {"scope": "synthetic_local_only", "body": active["body"]["body_id"],
                "session": session, "fixture_camera_bound": bound,
                "fixture_frame_verified": check.get("verified", False), "real_vision_verified": False,
                "learned_frame_order": check.get("learned_order"),
                "adapter_origin": check.get("adapter_origin"),
                "memory": memory}


def demo(path):
    store = BodyDiaries(path)
    bridge = BodyAdaptFixture(store)
    old = store.enter(OLD, expected=0, tick=1)
    store.remember("cup", "near the sink", session=old, tick=2, horizon=3)
    avatar = store.enter(AVATAR, expected=old, tick=4)
    store.remember("cup", "on the virtual desk", session=avatar, tick=4, horizon=20)
    grant = (FixtureSessionRead(avatar, 20),)
    bridge.verify_frame(_SAMPLE, grant, session=avatar, now=4)
    avatar_verified = bridge.status("cup", grant, session=avatar, now=4)
    new = store.enter(NEW, expected=avatar, tick=5)
    new_status = bridge.status("cup", (), session=new, now=5)
    returned = store.enter(AVATAR, expected=new, tick=6)
    return_before = bridge.status("cup", (), session=returned, now=6)
    # This synthetic grant is explicitly supplied again for the new session.
    bridge.verify_frame(_SAMPLE, (FixtureSessionRead(returned, 21),), session=returned, now=6)
    return_after = bridge.status("cup", (FixtureSessionRead(returned, 21),), session=returned, now=6)
    return {"avatar_verified": avatar_verified, "new_vacuum": new_status,
            "return_before_read": return_before, "return_after_read": return_after}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(demo(Path(tmp) / "diaries.sqlite"), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
