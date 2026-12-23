"""Render an already authorized location lookup in Russian."""

SOURCES = {
    "observed": "По последнему наблюдению, {item} {place}.",
    "reported": "Мне сказали, что {item} {place}.",
    "map": "На карте указано место — {place}.",
    "inferred": "Думаю, {item} {place}. Это предположение.",
}

FRESHNESS = {
    "recent": "Запись свежая.",
    "last_known": "Эта запись уже устарела.",
    "undated": "Дата записи неизвестна.",
    "clock_unknown": "Сейчас нельзя надёжно определить давность записи.",
}


def describe_location(response, *, item_name="предмет"):
    """Keep distinct accounts, their sources and the age reported by CORE."""
    if response.get("status") == "denied":
        return "Сейчас нет доступа к памяти."
    reports = response.get("reports")
    if response.get("status") != "ok" or not isinstance(reports, list):
        return "Сейчас не удалось прочитать запись."
    if not reports:
        return "В памяти пока нет сведений об этом предмете."

    lines = []
    if response.get("conflicting_locations"):
        lines.append("В записях указаны разные места. Нужно уточнить, какое верно.")
    for report in reports:
        place = report.get("location") if isinstance(report, dict) else None
        if not isinstance(place, str) or not place.strip() or not place.isprintable():
            return "В памяти есть запись, но место прочитать не удалось."
        source = SOURCES.get(report.get("source"), "В записи указано место — {place}.")
        freshness = FRESHNESS.get(report.get("freshness"), "Давность записи неизвестна.")
        if len(reports) == 1 and report.get("freshness") == "last_known":
            freshness = "Свежих сведений у меня нет."
        lines.append(f"{source.format(item=item_name, place=place)} {freshness}")
    return "\n".join(lines)


def describe_change(response, *, item_name):
    """Уточнение записи не доказывает физического перемещения."""
    if response.get("status") == "denied":
        return "Сейчас нет доступа к памяти."
    if response.get("status") != "ok":
        return "Сейчас не удалось проверить историю."
    pair = response.get("change")
    clarify = "Не могу уверенно назвать оба места. Уточните, где предмет был раньше и где он сейчас."
    if not isinstance(pair, list) or len(pair) != 2:
        return clarify
    for row in pair:
        place = row.get("location") if isinstance(row, dict) else None
        if (type(place) is not str or not place.strip() or not place.isprintable()
                or row.get("source") not in ("observed", "reported")
                or row.get("freshness") not in ("recent", "last_known")):
            return clarify
    earlier, latest = pair
    if earlier["location"] == latest["location"]:
        return clarify
    previous = "Предыдущее сообщение" if earlier["source"] == "reported" else "Предыдущее наблюдение"
    current = "Последнее сообщение" if latest["source"] == "reported" else "Последнее наблюдение"
    reply = (f"{previous} — {item_name} {earlier['location']}. "
             f"{current} — {item_name} {latest['location']}.")
    if latest["freshness"] == "last_known":
        reply += " Свежих сведений у меня нет."
    return reply
