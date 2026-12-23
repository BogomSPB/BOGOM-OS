"""Локальный договор рабочего стола. Один замысел, отдельный бюджет для каждого экрана."""
import argparse
import json
import platform
import re
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"BOGOM-MOTION"))
from desktop_motor import DesktopMotor
from particle_body import ParticleBody

from appearance import Appearance
from desktop_dialogue import Dialogue
from core_version import CORE_RELEASE
from presence_budget import PresenceBudget, RETRY_SECONDS


def desktop_title(system, release, *, system_desktop=False):
    if system_desktop and (system == "BOGOM" or (system == "Linux" and release.get("ID") == "bogom")):
        version = release.get("VERSION_ID", "")
        if isinstance(version, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,31}", version):
            return "BOGOM OS " + version
        return "BOGOM OS"
    return "BOGOM CORE" if system == "Darwin" else f"BOGOM CORE v{CORE_RELEASE}"


def installed_title(*, system_desktop):
    system = platform.system()
    release = {}
    if system == "Linux":
        try:
            release = platform.freedesktop_os_release()
        except (AttributeError, OSError):
            pass
    return desktop_title(system, release, system_desktop=system_desktop)


def _integer(value, high):
    return type(value) is int and 0 <= value <= high


class DesktopBudget:
    def __init__(self):
        self.volume = PresenceBudget()
        self.retry_flat = 0.0

    def choose(self, sample, scene, *, now):
        sample = sample if isinstance(sample, dict) else {}
        visible = (sample.get("screen_visible") is True
                   and all(_integer(sample.get(key), 2**24) and sample[key] > 0
                           for key in ("width_px", "height_px")) and isinstance(scene, dict) and bool(scene))
        reduced = sample.get("reduce_motion") is True
        cloud = self.volume.particles(sample if visible and not reduced else None, scene, now=now)
        plan = {"mode": "off", "particles": cloud, "points": 0, "fps": 0, "glint": False}
        if not visible:
            return plan
        if cloud["level"]:
            load = sample.get("frame_load")
            glint = (cloud["level"] >= 2 and sample.get("active") == cloud["level"]
                     and type(load) in (float, int) and 0 <= load <= .55
                     and sample.get("color_motion") is True and not sample["economy"]
                     and sample["pressure"] == 0 and sample["heat"] == 0)
            return {**plan, "mode": "3d", "glint": glint}

        idle = sample.get("idle_pct")
        if not (_integer(sample.get("ram_mib"), 2**40) and type(idle) in (float, int) and 0 <= idle <= 100
                and _integer(sample.get("pressure"), 2) and _integer(sample.get("heat"), 3)):
            return plan
        # Один неподвижный растр остаётся видимым даже при остановленной анимации.
        area = sample["width_px"] * sample["height_px"]
        geometry = scene.get("geometry")
        geometry = geometry if isinstance(geometry, dict) else {}
        detail = geometry.get("filament", .5)
        if type(detail) not in (int, float) or not 0 <= detail <= 1:
            detail = .5
        points = max(1, min(3200, round(area ** .5 * (.6 + .8 * detail))))
        flat_load = sample.get("flat_load")
        if type(flat_load) in (float, int) and flat_load >= .9:
            self.retry_flat = now + RETRY_SECONDS
        if (not reduced and sample["ram_mib"] >= 96 and idle >= 4 and sample["heat"] < 2
                and sample["pressure"] < 2 and now >= self.retry_flat):
            return {**plan, "mode": "2d", "points": points, "fps": 8 if idle >= 16 else 4}
        return {**plan, "mode": "static", "points": min(points, 1200)}


class DesktopSession:
    def __init__(self, *, system_desktop=False, memory=None, intelligence=None):
        self.appearance = Appearance()
        self.motor = DesktopMotor(memory)
        self.particles=ParticleBody()
        self.dialogue = Dialogue(self.motor,self.particles)
        self.intelligence=self.dialogue.intelligence=intelligence
        if intelligence and not intelligence.core:self.dialogue.storage=intelligence.folder/"Text3D"
        self.title = installed_title(system_desktop=system_desktop)
        self.outputs = {}

    def present(self, request, *, now):
        screens = request["screens"]
        sequence = request["sequence"]
        if not _integer(sequence, 2**53) or not isinstance(screens, dict) or len(screens) > 64:
            raise ValueError("invalid_desktop_observation")
        if any(not isinstance(key, str) or not re.fullmatch(r"[0-9]{1,10}", key) for key in screens):
            raise ValueError("invalid_screen")
        self.particles.observe(screens,now,self.dialogue.paused)
        self.dialogue.now=now
        before=self.motor.frames
        self.motor.read(request.get("motor"))
        if self.intelligence:
            packet=request.get("motor") if self.motor.frames>before else None
            self.intelligence.observe(sequence,now,self.dialogue.form,self.motor,self.particles,
                                      packet,self.dialogue.paused)
        turn=request.get("turn")
        old=(self.dialogue.form,self.dialogue.cloud)
        reply = self.dialogue.handle(turn)
        d=self.dialogue
        if self.intelligence and (old!=(d.form,d.cloud) or self.motor.enabled!=self.intelligence.enabled or d.paused):
            self.intelligence.clear()
            self.intelligence.flush()
        if old!=(d.form,d.cloud):
            self.particles.morph()
            joints=None
            if d.form in ("wolf","bird","spider","octopus"):
                presets=request.get("presets")
                if isinstance(presets,dict):
                    joints=presets.get(d.form)
                    if joints:d.cloud={"wolf":-1,"bird":-2,"spider":-3,"octopus":-4}[d.form]
            elif d.form=="generated" and turn:
                joints=turn.get("joints")
            self.motor.attach(d.cloud,d.behavior,joints)
            if self.motor.body:
                d.roles=[row[1] for row in joints]
                if reply and reply.get("answer") and self.motor.enabled:
                    reply["answer"]+=" Уточняю движения по опыту." if self.motor.reused else " Осваиваю движения тела."
        if d.paused or not screens:self.motor.flush()
        scene = self.dialogue.scene(self.appearance.update(now))
        if d.form in ("spider","octopus"):scene["form"]="generated"
        scene["motor"]=self.motor.plan()
        scene["body"]=self.particles.state(now)
        scene["revision"]=self.particles.revision
        scene["offset"]=self.particles.shift[:]
        if reply:reply={**reply,"body":self.particles.describe(now)}
        self.outputs = {key: self.outputs[key] if key in self.outputs else DesktopBudget() for key in screens}
        plans = {key: self.outputs[key].choose(sample, scene, now=now) for key, sample in screens.items()}
        return {"sequence": sequence, "title": self.title, "scene": scene, "screens": plans, "reply": reply}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--system-desktop", action="store_true", help="рабочий стол запустила собственная ОС BOGOM")
    parser.add_argument("--test-memory",type=Path,help=argparse.SUPPRESS)
    args=parser.parse_args()
    memory=args.test_memory or Path.home()/"Library/Application Support/BOGOM/CORE-v2/desktop/motion/own-v1.sqlite3"
    from intelligence import Intelligence
    home=memory.parents[2] if not args.test_memory else None
    directory=home/"desktop/intelligence" if home else memory.parent/(memory.name+".intelligence")
    native=Path(__file__).resolve().parents[4]/"Frameworks"/"intelligence.dylib"
    brain=Intelligence(directory,native,core=home)
    session = DesktopSession(system_desktop=args.system_desktop,memory=memory,intelligence=brain)
    while True:
        line = sys.stdin.buffer.readline(65537)
        if not line or len(line) > 65536:
            session.motor.flush()
            brain.flush()
            return
        try:
            result = session.present(json.loads(line), now=time.monotonic())
        except (KeyError, TypeError, ValueError, RecursionError):
            result = {}
        print(json.dumps(result, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
