"""Local fixture for parallel SOUL diaries, with no device execution or real credentials."""
from contextlib import contextmanager, closing
from dataclasses import dataclass, asdict
import argparse
import json
from pathlib import Path
import sqlite3
import tempfile


BODY_SCHEMA = tuple(part.strip() for part in """
              CREATE TABLE IF NOT EXISTS bodies(
                id TEXT PRIMARY KEY, genesis TEXT NOT NULL, latest TEXT NOT NULL,
                first_tick INTEGER NOT NULL);
              CREATE TABLE IF NOT EXISTS changes(
                seq INTEGER PRIMARY KEY, source TEXT REFERENCES bodies(id),
                target TEXT NOT NULL REFERENCES bodies(id), tick INTEGER NOT NULL,
                event TEXT NOT NULL, snapshot TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS notes(
                seq INTEGER PRIMARY KEY, body TEXT NOT NULL REFERENCES bodies(id),
                topic TEXT NOT NULL, value TEXT NOT NULL, observed INTEGER NOT NULL,
                horizon INTEGER NOT NULL);
            """.split(";") if part.strip())

@dataclass(frozen=True)
class Body:
    body_id: str           # Synthetic provisioned identity, not a model name.
    kind: str
    world: str
    firmware: str
    capabilities: tuple[str, ...]


class BodyDiaries:
    """One trusted local fixture coordinator; epoch numbers are not credentials."""

    def __init__(self, path):
        self._path = path
        with self._db(write=True) as db:
            for definition in BODY_SCHEMA:
                db.execute(definition)

    @contextmanager
    def _db(self, *, write=False):
        with closing(sqlite3.connect(self._path)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            with db:
                yield db

    @staticmethod
    def _tip(db):
        return db.execute("SELECT * FROM changes ORDER BY seq DESC LIMIT 1").fetchone()

    @staticmethod
    def _require(tip, expected):
        if type(expected) is not int or expected != (tip["seq"] if tip else 0):
            raise PermissionError("stale_fixture_session")

    @staticmethod
    def _tick(tick):
        if type(tick) is not int or not 0 <= tick < 2**62:
            raise ValueError("invalid fixture time")

    def enter(self, body, *, expected, tick):
        """Atomically switch active body and open its diary if absent."""
        self._tick(tick)
        if (type(body) is not Body or not all(type(v) is str and 0 < len(v) <= 128 for v in
                (body.body_id, body.kind, body.world, body.firmware))
                or type(body.capabilities) is not tuple or len(body.capabilities) > 32
                or not all(type(v) is str and 0 < len(v) <= 128 for v in body.capabilities)):
            raise ValueError("invalid fixture body")
        snapshot = json.dumps(asdict(body), sort_keys=True)
        with self._db(write=True) as db:
            tip = self._tip(db)
            self._require(tip, expected)
            if tip and tick < tip["tick"]:
                raise ValueError("transition precedes current session")
            row = db.execute("SELECT * FROM bodies WHERE id=?", (body.body_id,)).fetchone()
            if row:
                previous = json.loads(row["genesis"])
                if (body.world, body.kind) != (previous["world"], previous["kind"]):
                    raise ValueError("body identity reused for another environment")
                db.execute("UPDATE bodies SET latest=? WHERE id=?", (snapshot, body.body_id))
            else:
                db.execute("INSERT INTO bodies VALUES(?,?,?,?)",
                           (body.body_id, snapshot, snapshot, tick))
            source = tip["target"] if tip else None
            event = "same_body_check" if source == body.body_id else "transition" if source else "first_start"
            return db.execute("""INSERT INTO changes(source,target,tick,event,snapshot)
                                  VALUES(?,?,?,?,?)""",
                              (source, body.body_id, tick, event, snapshot)).lastrowid

    def remember(self, topic, value, *, session, tick, horizon):
        self._tick(tick)
        self._tick(horizon)
        if not horizon or not all(type(v) is str and 0 < len(v) <= 512 for v in (topic, value)):
            raise ValueError("invalid fixture observation")
        with self._db(write=True) as db:
            tip = self._tip(db)
            self._require(tip, session)
            if tip is None or tick < tip["tick"]:
                raise PermissionError("no_session_at_observation")
            db.execute("INSERT INTO notes(body,topic,value,observed,horizon) VALUES(?,?,?,?,?)",
                       (tip["target"], topic, value, tick, horizon))

    def recall(self, topic, *, tick):
        """Rank current-world observations without merging or silently refreshing any."""
        self._tick(tick)
        with self._db() as db:
            tip = self._tip(db)
            if tip is None or tick < tip["tick"]:
                return []
            current = json.loads(tip["snapshot"])
            rows = db.execute("""SELECT notes.*, bodies.genesis FROM notes
                                 JOIN bodies ON body=id WHERE topic=? AND observed<=?""", (topic, tick))
            facts = []
            for row in rows:
                world = json.loads(row["genesis"])["world"]
                facts.append({
                    "source_body": row["body"], "source_world": world,
                    "value": row["value"], "observed_at": row["observed"],
                    "fresh": tick < row["observed"] + row["horizon"],
                    "same_world": world == current["world"],
                    "current_body": row["body"] == current["body_id"],
                    "sequence": row["seq"],
                })
        return sorted(facts, key=lambda x: (x["same_world"] and x["fresh"],
                      x["current_body"], x["same_world"], x["observed_at"], x["sequence"]),
                      reverse=True)

    def latest_fixture_tick(self):
        with self._db() as db:
            tip = self._tip(db)
            latest_note = db.execute("SELECT MAX(observed) FROM notes").fetchone()[0]
            return max(tip["tick"] if tip else 0, latest_note or 0)

    def active_snapshot(self):
        with self._db() as db:
            tip = self._tip(db)
            if tip is None:
                return None
            return {"session": tip["seq"], "since": tip["tick"],
                    "body": json.loads(tip["snapshot"])}

    def history(self):
        with self._db() as db:
            diaries = [
                {"first_tick": r["first_tick"], "genesis": json.loads(r["genesis"]),
                 "latest": json.loads(r["latest"])}
                for r in db.execute("SELECT * FROM bodies ORDER BY first_tick, id")
            ]
            changes = [dict(r) for r in db.execute(
                       "SELECT seq,source,target,tick,event FROM changes ORDER BY seq")]
        return {"diaries": diaries, "transitions": changes}


OLD = Body("vacuum-old", "vacuum", "apartment", "old-fw", ("range",))
AVATAR = Body("avatar", "avatar", "virtual-room", "avatar-fw", ("vision", "voice"))
NEW = Body("vacuum-new", "vacuum", "apartment", "new-fw", ("depth",))


def demo(path):
    d = BodyDiaries(path)
    old = d.enter(OLD, expected=0, tick=1)
    d.remember("cup", "near the sink", session=old, tick=2, horizon=3)
    avatar = d.enter(AVATAR, expected=old, tick=4)
    d.remember("cup", "on the virtual desk", session=avatar, tick=5, horizon=20)
    new = d.enter(NEW, expected=avatar, tick=6)
    d.remember("cup", "by the window", session=new, tick=7, horizon=9)
    before_return = d.recall("cup", tick=7)
    BodyDiaries(path).enter(AVATAR, expected=new, tick=8)
    d = BodyDiaries(path)
    return {"scope": "synthetic_local_only", **d.history(),
            "before_return": before_return, "after_return": d.recall("cup", tick=9),
            "device_commands_sent": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(demo(Path(tmp) / "diaries.sqlite"), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
