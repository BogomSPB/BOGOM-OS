"""Выбор навыков по проверенным эффектам одного подключения. Только планирование."""
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping, Optional, Union


# Для независимого управления нужны отдельные пробы. Два колеса могут
# поворачивать вместе, а два пальца могут быть связаны одним приводом.
_REQUIRES = {
    "travel": ("travel",),
    "turn": ("turn",),
    "reach_x": ("reach_x",),
    "reach_y": ("reach_y",),
    "reach": ("reach_x", "reach_y", "reach"),
    "finger_motion": ("finger_motion",),
    "independent_fingers": ("finger_motion", "independent_fingers"),
    "aperture": ("open", "close"),
    "grasp": ("open", "close", "contact", "hold", "release"),
    "balance": ("posture", "support", "recover"),
}
_EFFECTS = frozenset(effect for required in _REQUIRES.values() for effect in required)


def _label(value):
    return type(value) is str and 0 < len(value) <= 128 and value.isprintable() and value.strip() == value


@dataclass(frozen=True, eq=False)
class Body:
    """Новое подключение или смена калибровки требует нового экземпляра."""
    mode: str
    body_id: str
    session: Union[str, int]

    def __post_init__(self):
        if type(self.mode) is not str or self.mode not in ("virtual", "physical"):
            raise ValueError("invalid_body_mode")
        if not _label(self.body_id) or not (
                _label(self.session) or type(self.session) is int and self.session >= 0):
            raise ValueError("invalid_body_session")


@dataclass(frozen=True)
class Evidence:
    """Снимок проверок одного тела от локальной среды или доверенного коннектора.

    True означает наблюдавшийся эффект, False — подтверждённую недоступность.
    При нехватке данных или потере обратной связи ключ нужно убрать. Передавать
    прогнозы сети и перечень объявленных команд как подтверждения нельзя.
    """
    body: Body
    effects: Mapping[str, bool]

    def __post_init__(self):
        if type(self.body) is not Body or not isinstance(self.effects, Mapping):
            raise ValueError("invalid_evidence")
        snapshot = dict(self.effects)
        if any(type(k) is not str or k not in _EFFECTS or type(v) is not bool
               for k, v in snapshot.items()):
            raise ValueError("invalid_motion_effect")
        object.__setattr__(self, "effects", MappingProxyType(snapshot))


def assess(current: Optional[Body], evidence: Optional[Evidence] = None) -> dict:
    """Проверить последний снимок целиком. Подтверждение навыка не даёт прав CORE."""
    if current is not None and type(current) is not Body:
        raise ValueError("invalid_body")
    if evidence is not None and type(evidence) is not Evidence:
        raise ValueError("invalid_evidence")
    effects = {}
    if current is None:
        source = "disconnected"
    elif evidence is None:
        source = "unverified"
    elif evidence.body is not current:
        source = "stale"
    else:
        source = "current"
        effects = evidence.effects

    skills, missing, unavailable = {}, {}, {}
    for skill, required in _REQUIRES.items():
        absent = [key for key in required if effects.get(key) is False]
        unknown = [key for key in required if key not in effects]
        if absent:
            unavailable[skill] = absent
        if unknown:
            missing[skill] = unknown
        skills[skill] = "unavailable" if absent else "unknown" if unknown else "confirmed"
    return {
        "mode": current.mode if current else None,
        "body_id": current.body_id if current else None,
        "session": current.session if current else None,
        "source": source, "skills": skills, "missing": missing, "unavailable": unavailable,
        "command_ready": False,
    }
