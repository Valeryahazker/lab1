"""З'єднання з SQLite і створення таблиць за готовим SQL-скриптом."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from shared.files import DataFileError, read_text

BASE_DIR = Path(__file__).resolve().parent
DATABASE_PATH = BASE_DIR / "data" / "lab3.sqlite3"
SCHEMA_PATH = BASE_DIR / "schema.sql"


def get_connection() -> sqlite3.Connection:
    """Відкрити з'єднання з перевіркою зовнішніх ключів."""
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        return connection
    except sqlite3.Error:
        connection.close()
        raise


def initialize_database() -> None:
    """Створити таблиці за готовим SQL-скриптом."""
    script = read_text(SCHEMA_PATH)
    with closing(get_connection()) as connection:
        try:
            connection.executescript(script)
        except sqlite3.Error:
            connection.rollback()
            raise


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    """Одна операція: з'єднання, commit або rollback, закриття."""
    with closing(get_connection()) as connection:
        connection.row_factory = sqlite3.Row
        with connection:
            yield connection


if __name__ == "__main__":
    try:
        initialize_database()
    except (DataFileError, sqlite3.Error) as error:
        raise SystemExit(f"Базу не створено: {error}") from None
    print(f"Таблиці готові: data/{DATABASE_PATH.name}")
