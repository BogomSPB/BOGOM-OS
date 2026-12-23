"""Грамматический род личного ответа и сведения доверенного коннектора о теле."""
from dataclasses import dataclass
from typing import Optional

CHECKED_CAPABILITIES = ("text.dialog", "vision.observe", "audio.capture", "audio.playback", "motion.actuate")


@dataclass(frozen=True)
class BodyDeclaration:
    kind: str = "unknown"
    declared_gender: str = "unspecified"
    body_id: Optional[str] = None
    capabilities: Optional[tuple[str, ...]] = None
    local_channels: tuple[str, ...] = ()

    def __post_init__(self):
        if self.kind not in ("unknown", "avatar", "device"):
            raise ValueError("invalid_body_kind")
        if self.declared_gender not in ("unspecified", "masculine", "feminine", "neutral"):
            raise ValueError("invalid_body_gender")
        if self.kind != "avatar" and self.declared_gender != "unspecified":
            raise ValueError("only_an_avatar_can_declare_a_gender")
        if self.body_id is not None and (
                type(self.body_id) is not str or not self.body_id.strip()
                or not self.body_id.isprintable() or len(self.body_id) > 128):
            raise ValueError("invalid_body_id")
        if self.capabilities is not None and (
                type(self.capabilities) is not tuple or len(self.capabilities) > len(CHECKED_CAPABILITIES)
                or not all(type(name) is str and name in CHECKED_CAPABILITIES for name in self.capabilities)
                or len(set(self.capabilities)) != len(self.capabilities)):
            raise ValueError("invalid_body_capabilities")
        if self.kind == "unknown" and (self.capabilities is not None or self.body_id is not None):
            raise ValueError("unknown_body_cannot_declare_interfaces")
        if (type(self.local_channels) is not tuple or
                any(c not in ("text.dialog", "audio.capture", "audio.playback") for c in self.local_channels)
                or len(set(self.local_channels)) != len(self.local_channels)):
            raise ValueError("invalid_local_channels")


@dataclass(frozen=True)
class EmbodimentContext:
    body_kind: str
    body_gender: str
    body_id: Optional[str]
    speech_mode: str
    self_gender: str

    def describe_ru(self):
        if self.body_kind == "device":
            body = "Сейчас я на устройстве. У него нет роли аватара."
        elif self.body_kind == "unknown":
            body = "Сейчас у меня нет сведений о текущем теле."
        else:
            body = {
                "masculine": "Сейчас я в мужском аватаре.",
                "feminine": "Сейчас я в женском аватаре.",
                "neutral": "Сейчас я в аватаре с нейтральной ролью.",
                "unspecified": "Сейчас я в аватаре. Его роль не указана.",
            }[self.body_gender]
        speech = {"masculine": "О себе говорю в мужском роде.",
                  "feminine": "О себе говорю в женском роде.",
                  "neutral": "О себе говорю без указания рода."}
        return f"{body} {speech[self.self_gender]}"


def resolve_embodiment(profile, body):
    preference = profile.get("embodiment", {})
    mode = preference.get("speech_mode", "follow_body")
    gender = preference.get("self_gender", "unspecified")
    if mode == "follow_body" and body.kind == "avatar" and body.declared_gender != "unspecified":
        gender = body.declared_gender
    return EmbodimentContext(
        body.kind, "not_applicable" if body.kind == "device" else body.declared_gender,
        body.body_id, mode, "neutral" if gender == "unspecified" else gender)


def describe_body_check(profile, body, probes, memory):
    current = resolve_embodiment(profile, body)
    rows = {}
    for name in CHECKED_CAPABILITIES:
        if body.capabilities is None:
            declaration = "unknown"
        else:
            declaration = "declared" if name in body.capabilities else "not_declared"
        rows[name] = {
            "declaration": declaration,
            "verification": probes.get(name, "unchecked"),
            "permission": "local_dialog" if name == "text.dialog" and (
                declaration == "declared" or name in body.local_channels) else "not_granted",
        }
    return {
        "soul": {"name": profile["display_name"], "purpose": profile["purpose"]},
        "body_kind": current.body_kind, "body_gender": current.body_gender, "body_id": current.body_id,
        "self_gender": current.self_gender, "speech_mode": current.speech_mode,
        "capabilities": rows, "local_channels": list(body.local_channels), "memory": memory,
    }
