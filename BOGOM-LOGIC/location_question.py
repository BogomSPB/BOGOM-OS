"""Select one catalogued object for a local location lookup."""
import re
from types import MappingProxyType


ITEMS = MappingProxyType({
    "кассета": "cassette",
    "ключи": "keys",
    "книга": "book",
    "стакан": "glass",
})
ITEM_NAMES = MappingProxyType({item_id: name for name, item_id in ITEMS.items()})

_QUESTION = re.compile(
    r"где(?: сейчас)?(?: (?:лежит|лежат|находится|находятся|стоит|стоят))?"
    r"(?: (?:мой|моя|моё|мои))? ([а-яё]+)[.?!]?"
)


def select_location_item(question):
    """Return a known object ID or None when the question needs clarification."""
    if type(question) is not str or len(question) > 160 or not question.isprintable():
        return None
    phrase = " ".join(question.casefold().split())
    match = _QUESTION.fullmatch(phrase)
    return ITEMS.get(match.group(1)) if match else None


_ACCUSATIVE = {"кассету": "cassette", "ключи": "keys", "книгу": "book", "стакан": "glass"}
_CHANGE = re.compile(
    r"(?:откуда и )?куда (?:в последний раз )?(?:(?:я|мы|вы) )?"
    r"(?:(?:переложил|переставил|переместил)[аи]?|перенёс|перенес(?:ла|ли)?) "
    r"(?:в последний раз )?(?:(?:мои|мою|мой) )?([а-яё]+)[.?!]?"
)
_PREVIOUS = re.compile(
    r"где (?:раньше )?(?:был[аи]?|лежал[аи]?|стоял[аи]?) "
    r"(?:(?:мои|моя|мой) )?([а-яё]+)(?: раньше| до этого)?"
    r"(?:,? и где (?:они |она |он )?сейчас)?[.?!]?"
)


def select_change_item(question):
    """Вопрос о прежнем и последнем месте одного явно названного предмета."""
    if type(question) is not str or len(question) > 160 or not question.isprintable():
        return None
    phrase = " ".join(question.casefold().split())
    match = _CHANGE.fullmatch(phrase)
    if match:
        return _ACCUSATIVE.get(match[1])
    match = _PREVIOUS.fullmatch(phrase)
    return ITEMS.get(match[1]) if match else None
