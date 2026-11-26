"""Параметризовані SQL-запити до таблиць categories і records.

Модуль не залежить від FastAPI: про відсутній запис чи порушене
обмеження він повідомляє власними винятками, а коди HTTP для них
вибирає main.py.
"""

import sqlite3

from labs.lab03.database import transaction

RECORD_SELECT = (
    "SELECT r.id, r.code, r.title, r.category_id, r.value, r.status, "
    "c.name AS category_name "
    "FROM records AS r JOIN categories AS c ON c.id = r.category_id"
)
INSERT_RECORD = (
    "INSERT INTO records (code, title, category_id, value, status) "
    "VALUES (:code, :title, :category_id, :value, :status)"
)
UPDATE_RECORD = (
    "UPDATE records SET code = :code, title = :title, "
    "category_id = :category_id, value = :value, status = :status "
    "WHERE id = :id"
)
# Для seed.py: категорії з id із JSON і кількість рядків у таблицях.
INSERT_CATEGORY = "INSERT INTO categories (id, name) VALUES (:id, :name)"
COUNT_ROWS = (
    "SELECT (SELECT COUNT(*) FROM categories), (SELECT COUNT(*) FROM records)"
)
# Умови фільтрів GET /records. SQL складається лише з цих рядків,
# а значення від клієнта завжди йдуть окремими параметрами "?".
FILTERS = {
    "category_id": "r.category_id = ?",
    "status": "r.status = ?",
    "min_value": "r.value >= ?",
    "q": "instr(r.title, ?) > 0",
}


class NotFoundError(Exception):
    """Запису або категорії з таким id немає."""


class ConflictError(Exception):
    """Дублікат унікального значення або категорія містить записи."""


def list_categories() -> list[dict]:
    """Усі категорії за зростанням id."""
    with transaction() as conn:
        rows = conn.execute("SELECT id, name FROM categories ORDER BY id")
        return [dict(row) for row in rows]


def create_category(name: str) -> dict:
    """Додати категорію з унікальною назвою."""
    with transaction() as conn:
        try:
            cursor = conn.execute(
                "INSERT INTO categories (name) VALUES (?)", (name,)
            )
        except sqlite3.IntegrityError:
            raise ConflictError("Категорія з такою назвою вже є") from None
        return {"id": cursor.lastrowid, "name": name}


def delete_category(category_id: int) -> None:
    """Видалити категорію, якщо в ній немає записів."""
    with transaction() as conn:
        try:
            cursor = conn.execute(
                "DELETE FROM categories WHERE id = ?", (category_id,)
            )
        except sqlite3.IntegrityError:
            raise ConflictError("Категорія містить записи") from None
        if cursor.rowcount == 0:
            raise NotFoundError("Категорію не знайдено")


def list_records(filters: dict, limit: int, offset: int) -> list[dict]:
    """Записи за фільтрами (через AND) за зростанням id, сторінкою."""
    conditions, params = [], []
    for name, value in filters.items():
        if value is not None:
            conditions.append(FILTERS[name])
            params.append(value)
    sql = RECORD_SELECT
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY r.id LIMIT ? OFFSET ?"
    with transaction() as conn:
        rows = conn.execute(sql, [*params, limit, offset])
        return [dict(row) for row in rows]


def get_record(record_id: int) -> dict:
    """Один запис разом із назвою категорії."""
    with transaction() as conn:
        return _fetch_record(conn, record_id)


def create_record(data: dict) -> dict:
    """Додати запис і повернути його з id та назвою категорії."""
    with transaction() as conn:
        cursor = _write_record(conn, INSERT_RECORD, data)
        return _fetch_record(conn, cursor.lastrowid)


def replace_record(record_id: int, data: dict) -> dict:
    """Замінити всі змінювані поля запису; id лишається тим самим."""
    with transaction() as conn:
        cursor = _write_record(conn, UPDATE_RECORD, {**data, "id": record_id})
        if cursor.rowcount == 0:
            raise NotFoundError("Запис не знайдено")
        return _fetch_record(conn, record_id)


def delete_record(record_id: int) -> None:
    """Видалити запис за id."""
    with transaction() as conn:
        cursor = conn.execute("DELETE FROM records WHERE id = ?", (record_id,))
        if cursor.rowcount == 0:
            raise NotFoundError("Запис не знайдено")


def create_records(items: list[dict]) -> list[dict]:
    """Додати пакет в одній транзакції: усі записи або жодного."""
    with transaction() as conn:
        ids = [
            _write_record(conn, INSERT_RECORD, item).lastrowid
            for item in items
        ]
        return [_fetch_record(conn, record_id) for record_id in ids]


def _fetch_record(conn: sqlite3.Connection, record_id: int) -> dict:
    """Прочитати запис через JOIN з categories."""
    row = conn.execute(
        RECORD_SELECT + " WHERE r.id = ?", (record_id,)
    ).fetchone()
    if row is None:
        raise NotFoundError("Запис не знайдено")
    return dict(row)


def _write_record(
    conn: sqlite3.Connection, sql: str, params: dict
) -> sqlite3.Cursor:
    """Виконати INSERT або UPDATE; порушення обмежень - у винятки."""
    try:
        return conn.execute(sql, params)
    except sqlite3.IntegrityError as error:
        if "FOREIGN KEY" in str(error):
            raise NotFoundError("Категорію не знайдено") from None
        if "UNIQUE" in str(error):
            raise ConflictError("Запис з таким code уже є") from None
        raise
