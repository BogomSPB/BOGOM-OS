# SPDX-License-Identifier: AGPL-3.0-only
"""Отдельный процесс для явно запрошенной проверки числового ряда NOAA."""
import os
import sys
from pathlib import Path
import feed
import learner

if __name__=="__main__":
    os.umask(0o077)
    binary=Path(__file__).resolve().parents[4]/"Helpers"/"cell-worker"
    state,mode,reason=learner.cycle(binary,Path.home()/".bogom/cell-v1",feed.TASK,online=True)
    sys.exit(0 if mode in ("trained","unchanged","incremental") else 1)
