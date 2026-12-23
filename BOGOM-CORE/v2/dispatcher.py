"""Normalize local neutral requests. Admission here is not execution approval."""
import re
from dataclasses import dataclass
from types import MappingProxyType
from uuid import UUID

from capability_registry import Need

_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
_FIELDS = frozenset({"operation_id", "operation", "target"})


class DispatchError(ValueError):
    """Machine-readable reason without echoing untrusted input."""


@dataclass(frozen=True)
class LocalContext:
    """Provenance set by the trusted local adapter, never deserialized."""
    device: str
    task: str

    def __post_init__(self):
        if any(type(part) is not str or not _ID.fullmatch(part)
               for part in (self.device, self.task)):
            raise ValueError("invalid_local_context")


@dataclass(frozen=True)
class Operation:
    target: str
    need: Need


_OPERATIONS = MappingProxyType({"core.status": Operation("local", Need("core.status"))})


@dataclass(frozen=True)
class AcceptedRequest:
    operation_id: str
    operation: str
    target: str
    origin: LocalContext
    provider: str


def dispatch(request, *, origin, registry):
    """Bind a neutral request to a configured operation and provider snapshot.

    Local mode exposes only status. The binding is not durable and cannot
    confer permission to access SOUL, read files, or invoke an executor.
    """
    if type(origin) is not LocalContext:
        raise DispatchError("untrusted_origin")
    if type(request) is not dict or set(request) != _FIELDS:
        raise DispatchError("invalid_fields")
    if any(type(v) is not str or len(v) > 64 for v in request.values()):
        raise DispatchError("invalid_value")
    request_id = request["operation_id"]
    try:
        uid = UUID(request_id)
    except ValueError:
        raise DispatchError("invalid_operation_id") from None
    if str(uid) != request_id or uid.version != 4:
        raise DispatchError("invalid_operation_id")
    operation = request["operation"]
    spec = _OPERATIONS.get(operation)
    if spec is None:
        raise DispatchError("operation_not_supported")
    if request["target"] != spec.target:
        raise DispatchError("target_not_supported")
    resolved = registry.resolve(spec.need)
    if resolved.binding is None:
        raise DispatchError("capability_unavailable")
    return AcceptedRequest(request_id, operation, spec.target, origin,
                           resolved.binding.provider.label)
