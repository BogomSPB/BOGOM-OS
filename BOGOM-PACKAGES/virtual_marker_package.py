"""Fixed package descriptor for the local VISION fixture. No plugin discovery."""
from dataclasses import dataclass
from functools import partial
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
from typing import Callable, Optional

from capability_registry import Need, Provider

MODEL_DIR = Path(__file__).resolve().parents[1] / "BOGOM-VISION" / "virtual_marker"
PACKAGE = "virtual-room"
COMPONENT = "virtual-marker-mlp"
CAPABILITY = "vision.virtual-marker.position"
MAJOR = 1
RESOURCE_SIZE = 5228
MANIFEST = {
    "package": PACKAGE, "component": COMPONENT, "version": "1.0.0",
    "capability": CAPABILITY, "contract_major": MAJOR,
    "purpose": "Locate one red or blue marker in a synthetic VirtualRoom RGB frame",
    "input": {"encoding": "rgb8", "width": 64, "height": 32, "bytes": 6144},
    "output": ["left", "center", "right", "absent"],
    "origin": "BOGOM-VISION/virtual_marker/marker_experiment.py, synthetic data, seed 4139",
    "weights_sha256": "38220a29ce80f4abe4ca405db17eba5bb9a85cf5ca67aaed380b1bd9cdb46176",
}


@dataclass(frozen=True)
class MarkerPackage:
    resource_state: str
    predict_fixture: Optional[Callable[[bytes], str]] = None

    def provider(self):
        return Provider(COMPONENT, Need(CAPABILITY, MAJOR), package=PACKAGE,
                        probe_ok=self.predict_fixture is not None)


def inspect_package(weights_path=None):
    """Keep the exact checked bytes in this process for a fixed, already-local predictor."""
    path = MODEL_DIR / "weights.json" if weights_path is None else weights_path
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size != RESOURCE_SIZE:
                return MarkerPackage("invalid_weights")
            data = stream.read(RESOURCE_SIZE + 1)
    except FileNotFoundError:
        return MarkerPackage("weights_missing")
    except OSError:
        return MarkerPackage("weights_unavailable")
    if hashlib.sha256(data).hexdigest() != MANIFEST["weights_sha256"]:
        return MarkerPackage("invalid_weights")
    # This particular Python file belongs to the trusted source tree. No manifest
    # value or CLI argument selects executable code. Only weights are package data.
    spec = importlib.util.spec_from_file_location("bogom_virtual_marker", MODEL_DIR / "marker_model.py")
    model = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(model)
    except (ImportError, OSError, SyntaxError):
        return MarkerPackage("predictor_unavailable")
    try:
        predictor = partial(model.predict, weights=json.loads(data))
        observed = predictor(bytes(MANIFEST["input"]["bytes"]))
    except (AttributeError, KeyError, TypeError, ValueError):
        return MarkerPackage("predictor_check_failed")
    if observed != "absent":
        return MarkerPackage("predictor_check_failed")
    return MarkerPackage("verified", predictor)
