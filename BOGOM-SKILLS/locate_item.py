"""Look up a named item using the caller's existing local memory connection."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / module) for module in ("BOGOM-LOGIC", "BOGOM-TEXT")]
from location_question import ITEMS, ITEM_NAMES, select_change_item, select_location_item
from memory_reply import describe_change, describe_location


def answer_location(core, client, question):
    """Return a Russian reply for this client, or ask which item to look up."""
    item = select_location_item(question)
    if item is None:
        return "Уточните один предмет. Доступные названия — " + ", ".join(ITEMS) + "."

    response = core.client_memory(client, {"operation": "memory.read", "object_id": item})
    reply = describe_location(response, item_name=ITEM_NAMES[item])
    if response["status"] != "ok":
        return reply
    try:
        return core.deliver_client_memory_reply(client, reply)
    except PermissionError:
        return describe_location({"status": "denied"})


def answer_location_change(core, client, question):
    """Сверить последнюю смену места и передать ответ исходному читателю."""
    item = select_change_item(question)
    if item is None:
        return "Уточните один предмет. Доступные названия — " + ", ".join(ITEMS) + "."
    result = core.client_location_change(client, item)
    reply = describe_change(result, item_name=ITEM_NAMES[item])
    if result["status"] != "ok":
        return reply
    try:
        # Во время подготовки ответа запись могла истечь или измениться.
        if result["change"]:
            current = core.client_location_change(client, item)
            if current["status"] == "denied":
                return "Сейчас нет доступа к памяти."
            if current != result:
                return "История сейчас недоступна или изменилась. Повторите вопрос."
        return core.deliver_client_memory_reply(client, reply)
    except PermissionError:
        return "Сейчас нет доступа к памяти."
