"""Часы сроков CORE. На Mac и Linux отсчёт продолжается во время сна."""
import ctypes
from pathlib import Path
import sys
import time
from uuid import UUID


def canonical_boot_id(value):
    if type(value) is not str or len(value) != 36:
        return None
    try:
        # Keep a canonical form. A nil value is not a usable generation marker.
        parsed = UUID(value)
    except ValueError:
        return None
    return str(parsed) if parsed.int else None


def linux_boot_id():
    if not sys.platform.startswith("linux") or not hasattr(time, "CLOCK_BOOTTIME"):
        return None
    try:
        with Path("/proc/sys/kernel/random/boot_id").open(encoding="ascii") as source:
            return canonical_boot_id(source.read(38).strip())
    except (OSError, UnicodeError):
        return None


def system_boot_id():
    """Метка загрузки ОС общая для процессов и меняется при перезагрузке."""
    if sys.platform != "darwin":
        return linux_boot_id()
    if not hasattr(time, "CLOCK_MONOTONIC_RAW"):
        return None
    try:
        sysctl = ctypes.CDLL(None).sysctlbyname
        sysctl.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t),
                           ctypes.c_void_p, ctypes.c_size_t]
        data = ctypes.create_string_buffer(37)
        length = ctypes.c_size_t(len(data))
        if sysctl(b"kern.bootsessionuuid", data, ctypes.byref(length), None, 0) != 0:
            return None
        if length.value != 37 or data.raw[-1] != 0:
            return None
        return canonical_boot_id(data.value.decode("ascii"))
    except (AttributeError, OSError, UnicodeError):
        return None


def elapsed_seconds():
    """Общая шкала времени для выдачи допуска, проверки срока и сигнала готовности."""
    if sys.platform == "darwin" and hasattr(time, "CLOCK_MONOTONIC_RAW"):
        return time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW) / 1_000_000_000
    if sys.platform.startswith("linux") and hasattr(time, "CLOCK_BOOTTIME"):
        return time.clock_gettime_ns(time.CLOCK_BOOTTIME) / 1_000_000_000
    # Без проверяемой пары часов и метки исполнитель не принимает задания.
    return time.monotonic()


def default_worker_clock():
    return int(elapsed_seconds())
