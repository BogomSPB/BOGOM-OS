"""Проверка подписанного описания нейтрального CORE v2 до распаковки кода."""
import json
import re

from stage_source import HEX

FORMAT = "bogom.core.signed/v1"
LIMIT = 4096


def _positive(value):
    return type(value) is int and 1 <= value < 2**63


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate_release_field")
        result[key] = value
    return result


def decode(raw):
    if len(raw) > LIMIT:
        raise ValueError("release_record_too_large")
    try:
        record = json.loads(raw.decode("ascii"), object_pairs_hook=_unique)
    except RecursionError:
        raise ValueError("malformed_release_record") from None
    if type(record) is not dict:
        raise ValueError("malformed_release_record")
    return record


def payload(pin, sequence, minimum):
    if not (isinstance(pin, str) and HEX.fullmatch(pin) and _positive(sequence)
            and _positive(minimum) and minimum <= sequence):
        raise ValueError("bad_release_metadata")
    # Имя протокола исключает повторное использование подписей из других сценариев.
    return f"{FORMAT}\n{pin}\n{sequence}\n{minimum}\n".encode("ascii")


def _verified(record, key, pin):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    if (type(record) is not dict or set(record) != {"format", "pin", "sequence", "minimum", "signature"}
            or record["format"] != FORMAT or record["pin"] != pin
            or not isinstance(key, str) or not HEX.fullmatch(key)
            or not isinstance(record["signature"], str)
            or not re.fullmatch("[0-9a-f]{128}", record["signature"])):
        raise ValueError("bad_signed_release")
    message = payload(pin, record["sequence"], record["minimum"])
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(
            bytes.fromhex(record["signature"]), message)
    except InvalidSignature:
        raise ValueError("invalid_release_signature") from None
    return record["sequence"]


def validate(current):
    # Обе квитанции проверяются заново при каждом старте, даже после отката.
    policy = current["signed"]
    if (type(policy) is not dict or set(policy) != {"key", "floor", "active", "previous"}
            or not _positive(policy["floor"])):
        raise ValueError("invalid_release_policy")
    orders = []
    for role in ("active", "previous"):
        rec = policy[role]
        pin = current[role]
        if role == "previous" and pin is None and rec is None:
            continue
        seq = _verified(rec, policy["key"], pin)
        if seq < policy["floor"] or rec["minimum"] > policy["floor"]:
            raise ValueError("invalid_version_floor")
        orders.append(seq)
    if len(set(orders)) != len(orders) or current["active"] == current["previous"]:
        raise ValueError("conflicting_versions")


def approve(current, record, pin, bootstrap_key=None, bootstrap_floor=None):
    """Фиксируем ключ и нижнюю границу при первой установке подписанного комплекта."""
    previous = current.get("signed") if current else None
    if previous is None:
        if not bootstrap_key or not _positive(bootstrap_floor):
            raise ValueError("trusted_key_and_floor_required")
        key, floor = bootstrap_key, bootstrap_floor
        old = None  # Неподписанный комплект не становится доверенной точкой отката.
    else:
        validate(current)
        if bootstrap_key is not None or bootstrap_floor is not None:
            raise ValueError("trust_already_configured")
        key, floor = previous["key"], previous["floor"]
        old = previous["active"]
    seq = _verified(record, key, pin)
    if seq < floor:
        raise ValueError("release_too_old")
    if previous:
        if record == old:
            return current
        highest = max(r["sequence"] for r in [old, previous["previous"]] if r)
        if seq <= highest and record != previous["previous"]:
            raise ValueError("stale_or_conflicting_release")
        if seq < highest:
            raise ValueError("use_explicit_rollback")
    floor = max(floor, record["minimum"])
    if old and (old["sequence"] < floor or old["pin"] == pin):
        old = None
    return {"active": pin, "previous": old["pin"] if old else None,
            "signed": {"key": key, "floor": floor, "active": record, "previous": old}}


def rollback(current):
    validate(current)
    policy = current["signed"]
    if policy["previous"] is None:
        raise ValueError("no_previous_release")
    return {"active": current["previous"], "previous": current["active"],
            "signed": {**policy, "active": policy["previous"], "previous": policy["active"]}}


def external_policy(path, current, args):
    """Доверенные настройки пусковой программы хранятся отдельно от выбора версии."""
    with path.open("rb") as stream:
        policy = decode(stream.read(LIMIT + 1))
    if (set(policy) != {"key", "minimum"} or not isinstance(policy["key"], str)
            or not HEX.fullmatch(policy["key"]) or not _positive(policy["minimum"])):
        raise ValueError("invalid_external_policy")
    if args.command == "install":
        raise ValueError("signed_release_required")
    if args.command == "install-signed":
        if args.trust_key is not None or args.trust_floor is not None:
            raise ValueError("conflicting_trust_settings")
        # Обновляться допустимо и после повышения минимума за пределы активной версии.
        if not current or "signed" not in current:
            args.trust_key = policy["key"]
            args.trust_floor = policy["minimum"]
            return policy["minimum"]
    if not current or "signed" not in current or current["signed"]["key"] != policy["key"]:
        raise ValueError("untrusted_selection")
    if args.command != "install-signed":
        target = current["signed"]["previous" if args.command == "rollback" else "active"]
        if target is None or target["sequence"] < policy["minimum"]:
            raise ValueError("release_too_old")
    return policy["minimum"]
