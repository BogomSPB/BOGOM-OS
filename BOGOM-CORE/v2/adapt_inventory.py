"""Passive startup inventory. Evidence only; no provider activation or device IO."""
from dataclasses import dataclass
import platform
from pathlib import Path
import re
import shutil
import stat

MAX_ROWS = 8192
MAX_LINE = 1024
KINDS = frozenset({"vision","audio_input","audio_output","motion"})
READ_KINDS = frozenset({"vision","audio_input"})
NAME = re.compile(r"[A-Za-z0-9._:-]{1,64}")

@dataclass(frozen=True)
class ChannelHint:
    """Supplied by the trusted local launcher, not by the model or profile."""
    name: str
    kind: str
    attachment_confirmed: bool = False

@dataclass(frozen=True)
class ExistingReadGrant:
    """Snapshot of an existing local policy decision. This is not a token."""
    channel: str
    valid_until: int

def classify(hints=(), reads=(), *, now=0):
    """Report; never create or return an authorization object."""
    if type(now) is not int or now < 0:
        raise ValueError("invalid inventory time")
    if len(hints)>64 or len(reads)>64:
        raise ValueError("too many channels")
    active = set()
    for entry in reads:
        if (type(entry) is not ExistingReadGrant
                or type(entry.channel) is not str or not NAME.fullmatch(entry.channel)
                or type(entry.valid_until) is not int or entry.valid_until < 0):
            raise ValueError("invalid trusted read snapshot")
        if now < entry.valid_until:
            active.add(entry.channel)
    out={}
    for hint in hints:
        if (type(hint) is not ChannelHint or type(hint.name) is not str
                or not NAME.fullmatch(hint.name) or hint.kind not in KINDS
                or type(hint.attachment_confirmed) is not bool or hint.name in out):
            raise ValueError("invalid channel hint")
        read = hint.kind in READ_KINDS and hint.attachment_confirmed and hint.name in active
        out[hint.name] = {"channel":hint.name,"kind":hint.kind,
                          "attachment_confirmed":hint.attachment_confirmed,
                          "existing_read":read,"command_ready":False}
    return [out[key] for key in sorted(out)]

def _device_count(folder, pattern):
    try:
        # Distinguish an unavailable root from devices removed mid-read.
        folder.lstat()
    except FileNotFoundError:
        return 0
    except OSError:
        return None
    try:
        count=0
        for i,path in enumerate(folder.iterdir()):
            if i>=MAX_ROWS:
                return None
            if re.fullmatch(pattern,path.name) and stat.S_ISCHR(path.lstat().st_mode):
                count+=1
        return count
    except OSError:
        return None


def _tcp_listener_count(path):
    # This is the kernel's already-visible table, not a scan or connection test.
    try:
        with path.open("rb") as stream:
            header=stream.readline(MAX_LINE+1)
            if not header or len(header)>MAX_LINE:
                return None
            count=0
            for i in range(MAX_ROWS+1):
                line=stream.readline(MAX_LINE+1)
                if not line:
                    return count
                fields=line.split()
                if i>=MAX_ROWS or len(line)>MAX_LINE or len(fields)<4:
                    return None
                if fields[3] == b"0A":
                    count+=1
    except OSError:
        return None

def snapshot(*, hints=(), reads=(), now=0):
    """No scan, DDS participant, opening device nodes, or access requests."""
    import sys
    adapt = str(Path(__file__).resolve().parents[2] / "BOGOM-ADAPT")
    if adapt not in sys.path:
        sys.path.insert(0, adapt)
    try:
        from bogom_platform import profile
    except ModuleNotFoundError as err:
        if err.name != 'bogom_platform':
            raise
        profile = None
    platform_name=platform.system()
    linux=platform_name=="Linux"
    dev=Path("/dev")
    tables=Path("/proc/net")
    macos_metadata = None
    if platform_name == "Darwin":
        from adapt_macos import metadata
        macos_metadata = metadata()
    return {"schema":"bogom.adapt.inventory/v1","mode":"passive_local_metadata",
        "process":profile() if profile else None,
        "platform_linux":linux,"platform":platform_name,"macos_metadata":macos_metadata,
        "visible_candidates":{
            "camera_nodes": _device_count(dev,r"video[0-9]+") if linux else None,
            "audio_capture_nodes": _device_count(dev/"snd",r"pcmC[0-9]+D[0-9]+c") if linux else None,
            "audio_playback_nodes": _device_count(dev/"snd",r"pcmC[0-9]+D[0-9]+p") if linux else None,
            "ros2_cli_on_path":shutil.which("ros2") is not None,
            "tcp4_listeners":_tcp_listener_count(tables/"tcp") if linux else None,
            "tcp6_listeners":_tcp_listener_count(tables/"tcp6") if linux else None,
        },
        "ros2_graph":"not_queried","device_streams":"not_opened",
        "launcher_channels":classify(hints,reads,now=now),
        "capabilities_granted":False}
