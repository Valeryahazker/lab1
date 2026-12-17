"""Розбір HTML-сторінки ЛР №5 на первинні записи, без аналізу чисел."""

from bs4 import BeautifulSoup, Tag

CONTAINER = "main#measurements"
CARD = "article.measurement"
COLUMNS = (
    "source_file",
    "card_index",
    "record_id",
    "observed_at",
    "group",
    "x",
    "y",
)


class PageStructureError(Exception):
    """На сторінці немає контейнера або карток у ньому."""


def parse_page(html: str, source_file: str) -> list[dict]:
    """Повернути первинні записи карток із контейнера main#measurements.

    Поля шукаються лише всередині своєї картки, тож пропущений елемент
    не зсуває значення інших карток. Відсутнє поле дає порожній рядок,
    x і y лишаються текстом (з десятковою комою, тире тощо).
    """
    container = BeautifulSoup(html, "html.parser").select_one(CONTAINER)
    if container is None:
        message = f"{source_file}: немає контейнера {CONTAINER}"
        raise PageStructureError(message)
    cards = container.select(CARD)
    if not cards:
        message = f"{source_file}: у {CONTAINER} немає карток {CARD}"
        raise PageStructureError(message)
    return [
        {
            "source_file": source_file,
            "card_index": index,
            "record_id": card.get("data-id", ""),
            "observed_at": _datetime(card),
            "group": _text(card, ".group"),
            "x": _text(card, ".x"),
            "y": _text(card, ".y"),
        }
        for index, card in enumerate(cards, start=1)
    ]


def _datetime(card: Tag) -> str:
    """Атрибут datetime елемента time картки або порожній рядок."""
    time = card.select_one("time")
    return "" if time is None else time.get("datetime", "")


def _text(card: Tag, selector: str) -> str:
    """Текст елемента картки без крайніх пробілів або порожній рядок."""
    element = card.select_one(selector)
    return "" if element is None else element.get_text(" ", strip=True)
