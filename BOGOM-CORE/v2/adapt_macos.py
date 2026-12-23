"""Static macOS hardware metadata for ADAPT; never opens an audio/video stream."""
import json
import subprocess

CAMERA = "SPCameraDataType"
AUDIO = "SPAudioDataType"

def _query(section):
    if section not in (CAMERA,AUDIO):
        raise ValueError("unexpected profiler section")
    try:
        p = subprocess.run(["/usr/sbin/system_profiler","-json","-detailLevel","mini",section],
                           capture_output=True,timeout=12,check=True)
        if len(p.stdout)>1048576:
            return None
        return json.loads(p.stdout).get(section)
    except (OSError,ValueError,TypeError,AttributeError,subprocess.SubprocessError):
        return None

def _audio_rows(x,depth=0):
    if depth>8:
        return
    if isinstance(x,list):
        for v in x:
            yield from _audio_rows(v,depth+1)
    elif isinstance(x,dict):
        if any(k.startswith("coreaudio_device_") for k in x):
            yield x
        yield from _audio_rows(x.get("_items",[]),depth+1)

def _count(rows,key):
    fields = [str(x[key]).strip() for x in rows if key in x]
    if not fields or any(not v.isascii() or not v.isdecimal() or len(v)>8 for v in fields):
        return None
    return sum(int(v)>0 for v in fields)

def metadata():
    cameras = _query(CAMERA)
    audio = _query(AUDIO)
    rows = list(_audio_rows(audio))
    return {"camera_entries":len(cameras) if isinstance(cameras,list) else None,
            "audio_input_entries":_count(rows,"coreaudio_device_input"),
            "audio_output_entries":_count(rows,"coreaudio_device_output")}
