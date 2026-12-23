"""Drive the existing offline CORE room through its private body-pilot interface."""
import argparse
import json
from pathlib import Path
import select
import subprocess
import sys
import tempfile

SERVICE = Path(__file__).resolve().parents[1] / "BOGOM-CORE" / "v2" / "local_service.py"
STEPS = {"right": b"pilot turn right", "left": b"pilot turn left", "change-body": b"pilot new"}
DEFAULT_STEPS = ("right", "left", "change-body", "right")


def request(core, command):
    core.stdin.write(command + b"\n")
    if not select.select([core.stdout], [], [], 5)[0]:
        raise TimeoutError("CORE не ответил за пять секунд.")
    # local_service writes each bounded JSON reply in a single pipe write.
    raw = core.stdout.read(4096)
    if not raw or not raw.endswith(b"\n"):
        raise ValueError("CORE не передал полный ответ.")
    reply = json.loads(raw)
    if not isinstance(reply, dict):
        raise ValueError("Ответ CORE имеет неизвестный формат.")
    return reply


def run_steps(core, steps):
    avatar = request(core, b"pilot avatar")
    if (avatar.get("status") != "ok" or avatar.get("fixture") is not True
            or avatar.get("body") != "avatar" or type(avatar.get("session")) is not int):
        raise ValueError("CORE не открыл тестовую сессию аватара.")
    report = {"session": avatar["session"], "turns": [], "stop": "completed", "remaining": []}
    for index, step in enumerate(steps):
        reply = request(core, STEPS[step])
        if step == "change-body":
            if (reply.get("status") != "ok" or reply.get("fixture") is not True
                    or reply.get("body") != "vacuum-new" or type(reply.get("session")) is not int
                    or reply["session"] <= avatar["session"]):
                raise ValueError("CORE не подтвердил смену тела и сессии.")
            report.update(stop="body_changed", next_body=reply["body"], next_session=reply["session"])
        elif reply.get("status") == "denied":
            report.update(stop="denied", denied_step=step)
        else:
            if (reply.get("status") != "ok" or reply.get("fixture") is not True
                    or reply.get("source") != "virtual_cpu_fixture"):
                raise ValueError("CORE не вернул результат виртуального поворота.")
            report["turns"].append({"direction": step, **reply})
            if reply.get("result") == "confirmed" and reply.get("accepted") is True:
                continue
            report["stop"] = "turn_not_confirmed"
        report["remaining"] = list(steps[index + 1:])
        break
    return report


def demo(steps=DEFAULT_STEPS):
    steps = tuple(steps)
    if any(step not in STEPS for step in steps):
        raise ValueError("Неизвестный шаг виртуальной комнаты.")
    with tempfile.TemporaryDirectory(prefix="bogom-room-") as state:
        command = [sys.executable, "-B", str(SERVICE), "--state-dir", state, "--body-fixture-pilot"]
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              bufsize=0) as core:
            try:
                report = run_steps(core, steps)
            finally:
                core.stdin.close()
                try:
                    core.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    core.kill()
                    core.wait()
            if core.returncode != 0:
                raise RuntimeError(f"CORE завершился с кодом {core.returncode}.")
        return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", nargs="+", choices=tuple(STEPS), default=DEFAULT_STEPS)
    args = parser.parse_args(argv)
    try:
        report = demo(args.steps)
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Виртуальная комната: {error}\n")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["stop"] in {"completed", "body_changed"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
