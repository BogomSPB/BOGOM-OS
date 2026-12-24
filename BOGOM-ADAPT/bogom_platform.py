# SPDX-License-Identifier: AGPL-3.0-only
"""Профиль текущего процесса. Доступ к устройствам не запрашивается."""
import os
import platform
import struct
import sys
import sysconfig
from pathlib import Path


def machine(name, bits, order):
    name = name.lower()
    if name in ('amd64', 'x86_64', 'x64', 'i386', 'i486', 'i586', 'i686', 'x86'):
        return 'x86_64' if bits == 64 else 'x86'
    if name in ('arm64', 'aarch64'):
        return 'arm64' if bits == 64 else 'arm'
    if name.startswith('armv'):
        return name.rstrip('lb')
    if name in ('powerpc64', 'ppc64', 'powerpc64le', 'ppc64le'):
        return 'ppc64le' if order == 'little' else 'ppc64'
    return name or 'unknown'


def limit(name):
    try:
        n = int((Path('/sys/fs/cgroup') / name).read_text().strip())
        return n if n > 0 else None
    except (OSError, ValueError):
        return None


def profile():
    bits = struct.calcsize('P') * 8
    arch = machine(platform.machine(), bits, sys.byteorder)
    system = platform.system()
    abi = sysconfig.get_config_var('SOABI') or sys.implementation.cache_tag
    try:
        physical = os.sysconf('SC_PHYS_PAGES') * os.sysconf('SC_PAGE_SIZE')
    except (OSError, ValueError, AttributeError):
        physical = None
    cap = limit('memory.max') if system == 'Linux' else None
    memory = min((v for v in (cap, physical) if v and v > 0), default=None)
    return dict(schema='bogom.adapt.process/1', system=system, machine=arch,
                bits=bits, byteorder=sys.byteorder, abi=abi, memory_limit=cap,
                memory_budget=memory, compact=bool(memory and memory <= 256*1024**2),
                backend='cpu', cache_key=f'{system}-{arch}-{bits}-{sys.byteorder}-{abi}')
