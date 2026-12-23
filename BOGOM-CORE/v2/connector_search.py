"""Подбор местных коннекторов по метаданным ОС и установленным программам."""
from importlib.util import find_spec
import os
import shutil
import subprocess


def local_candidates(inventory):
    system = inventory["platform"]
    mac = inventory.get("macos_metadata") or {}
    linux = inventory["visible_candidates"] if system == "Linux" else {}
    camera = mac.get("camera_entries") if system == "Darwin" else linux.get("camera_nodes")
    mic = mac.get("audio_input_entries") if system == "Darwin" else linux.get("audio_capture_nodes")
    output = mac.get("audio_output_entries") if system == "Darwin" else linux.get("audio_playback_nodes")
    found = {}
    if mic and find_spec("sounddevice") is not None:
        found["audio.capture"] = "sounddevice"
    if output and system == "Darwin" and os.access("/usr/bin/afplay", os.X_OK):
        found["audio.playback"] = "afplay"
    ffmpeg = shutil.which("ffmpeg") if camera else None
    driver = {"Darwin": "avfoundation", "Linux": "video4linux2"}.get(system)
    if ffmpeg and driver:
        try:
            run = subprocess.run([ffmpeg, "-hide_banner", "-devices"], stdin=subprocess.DEVNULL,
                                 capture_output=True, text=True, timeout=2, check=True)
            for line in run.stdout.splitlines():
                fields = line.split()
                if len(fields) >= 2 and "D" in fields[0] and driver in fields[1].split(","):
                    found["vision.observe"] = driver
                    break
        except (OSError, UnicodeError, subprocess.SubprocessError):
            pass
    return found
