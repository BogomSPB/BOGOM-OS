"""Parse one explicitly reported place in the Russian tabletop demo."""
from dataclasses import dataclass
import re

from location_question import ITEMS


@dataclass(frozen=True)
class LocationStatement:
    item: str
    place: str
    correction: bool
    previous_place: str | None = None


_WORD = r"[а-яё]+(?:-[а-яё]+)?"
_PLACE = r"(?:на|во?|под|за|около|у|рядом с) " + _WORD + r"(?: " + _WORD + r"){0,4}"
_CURRENT = rf"(?P<place>{_PLACE})"
_PREVIOUS = rf"(?P<previous>{_PLACE})"
_CONTRASTS = (
    re.compile(rf"(?P<item>[а-яё]+) теперь {_CURRENT},? а не {_PREVIOUS}[.!]?"),
    re.compile(rf"(?P<item>[а-яё]+) не {_PREVIOUS},? а {_CURRENT}[.!]?"),
)
_STATEMENT = re.compile(
    r"(?:(?P<prefix>запомни|исправь|поправка|теперь)[, :]? )?"
    r"(?P<item>[а-яё]+) (?:(?P<now>теперь) )?(?:(?:лежит|лежат|стоит|стоят) )?"
    + _CURRENT + r"[.!]?"
)
_FOLLOWUP = re.compile(r"(?:нет|исправь|теперь)[, :]? " + _CURRENT + r"[.!]?")

# Без запятых распознаватель может присоединить «наверное» к названию места.
# Сомнение в любом из двух мест делает всё исправление ненадёжным.
_UNCERTAIN = {
    "наверное", "наверно", "вроде", "кажется", "возможно", "похоже",
    "вероятно", "по-моему", "скорее", "может", "ли",
}


def _single_place(phrase):
    return all(word not in {"и", "или", "а", "но", "не", "они", "он", "она", "оно"}
               and word not in _UNCERTAIN and word not in ITEMS for word in phrase.split())


def parse_location_statement(text, last_item=None):
    if type(text) is not str or len(text) > 160 or not text.isprintable():
        return None
    phrase = " ".join(text.casefold().split())
    for form in _CONTRASTS:
        contrast = form.fullmatch(phrase)
        if contrast:
            item, place, previous = contrast["item"], contrast["place"], contrast["previous"]
            if item not in ITEMS or place == previous or not all(map(_single_place, (place, previous))):
                return None
            return LocationStatement(item, place, True, previous)
    match = _STATEMENT.fullmatch(phrase)
    if match and match["item"] in ITEMS:
        item = match["item"]
        correction = match["prefix"] in {"исправь", "поправка", "теперь"} or bool(match["now"])
    else:
        match = _FOLLOWUP.fullmatch(phrase)
        if match is None or last_item not in ITEMS:
            return None
        item, correction = last_item, True
    if not _single_place(match["place"]):
        return None
    return LocationStatement(item, match["place"], correction)
