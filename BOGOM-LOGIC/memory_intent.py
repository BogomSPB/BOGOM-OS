"""Явное решение собеседника о сроке хранения и именованные события."""
import hashlib
import re

_TIERS = {"навсегда": "permanent", "надолго": "long", "на год": "long",
          "на месяц": "medium", "ненадолго": "short", "на час": "short"}
PERIOD_WORDS = {"permanent": "без срока", "long": "на год", "medium": "на 30 дней",
                "short": "на час", "auto": "на 30 дней"}
_COMMAND = re.compile(r"(?:запомни|помни)\s+(" + "|".join(_TIERS) + r")\b[\s,:—-]*", re.I)
_SKIP = re.compile(r"(?:не запоминай|не сохраняй|не записывай)(?:\b|$)", re.I)
_TITLE = r"[\w -]{1,48}?"
_EVENT = re.compile(r"событие\s+(" + _TITLE + r")(?:\s*[:,—]\s*|\s+подробности\s+)(.+)", re.I)
_RECALL = re.compile(r"(?:вспомни событие|что ты помнишь про событие)\s+(" + _TITLE + r")[.!?]?", re.I)


def memory_intent(text):
    phrase = " ".join(text.split())
    if _SKIP.match(phrase):
        return "skip", None
    recall = _RECALL.fullmatch(phrase)
    if recall:
        return "recall_event", _key(recall[1])
    match = _COMMAND.match(phrase)
    tier = _TIERS[match[1].casefold()] if match else "auto"
    content = phrase[match.end():] if match else phrase
    event = _EVENT.fullmatch(re.sub(r"^запомни[, :]?\s+", "", content, flags=re.I))
    if event and event[1].strip() and event[2].strip():
        return "event", (_key(event[1]), event[2].strip(), tier)
    return "content", (content, tier)


def _key(title):
    return "event." + hashlib.sha256(title.strip().casefold().encode("utf-8")).hexdigest()
