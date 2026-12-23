"""Decoded local-client requests. Authentication and framing belong to the transport."""
from dataclasses import dataclass
import re

from memory_access import READ, WRITE


@dataclass(frozen=True)
class ClientBinding:
    mark: object
    world: str
    scopes: frozenset[str]


def valid_text(value, limit):
    if type(value) is not str or len(value) > limit or not value.strip():
        return False
    if not value.isprintable():
        return False
    try:
        return len(value.encode("utf-8")) <= limit
    except UnicodeError:
        return False


def parse(request):
    """No client-supplied identity, world, session or permission fields."""
    if type(request) is not dict or not 2 <= len(request) <= 4:
        raise ValueError("invalid_request")
    if any(type(key) is not str or len(key) > 16 for key in request):
        raise ValueError("invalid_request")
    keys = request.keys()
    operation = request.get("operation")
    obj = request.get("object_id")
    if type(operation) is not str or len(operation) > 12 or not valid_text(obj, 128):
        raise ValueError("invalid_request")
    if operation == READ and keys == {"operation", "object_id"}:
        return operation, obj, None, ()
    required = {"operation", "object_id", "location"}
    if (operation != WRITE or keys not in (required, required | {"parents"})
            or not valid_text(request.get("location"), 512)):
        raise ValueError("invalid_request")
    parents = request.get("parents", [])
    if type(parents) is not list or len(parents) > 16:
        raise ValueError("invalid_request")
    if any(type(item) is not str or len(item) != 32
           or not re.fullmatch(r"[0-9a-f]{32}", item) for item in parents):
        raise ValueError("invalid_request")
    if len(set(parents)) != len(parents):
        raise ValueError("invalid_request")
    return operation, obj, request["location"], tuple(parents)
