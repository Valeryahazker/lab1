"""Початкове заповнення бази з data/seed.json.

Запуск із кореня репозиторію: python -m labs.lab03.seed
"""

import sqlite3

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from labs.lab03.database import BASE_DIR, initialize_database, transaction
from labs.lab03.repository import COUNT_ROWS, INSERT_CATEGORY, INSERT_RECORD
from labs.lab03.schemas import CategoryCreate, RecordCreate
from shared.files import DataFileError, read_json

SEED_PATH = BASE_DIR / "data" / "seed.json"


class CategorySeed(CategoryCreate):
    """Категорія з id, заданим у JSON."""

    id: int = Field(gt=0)


class SeedData(BaseModel):
    """Структура seed.json: масиви categories і records."""

    model_config = ConfigDict(extra="forbid")

    categories: list[CategorySeed]
    records: list[RecordCreate]


def seed(data: SeedData) -> str:
    """Заповнити порожню базу однією транзакцією; непорожню - ні."""
    with transaction() as conn:
        categories, records = conn.execute(COUNT_ROWS).fetchone()
        if categories or records:
            return (
                f"База вже містить дані (категорій: {categories}, "
                f"записів: {records}), заповнення пропущено"
            )
        conn.executemany(
            INSERT_CATEGORY,
            [category.model_dump() for category in data.categories],
        )
        conn.executemany(
            INSERT_RECORD, [record.model_dump() for record in data.records]
        )
    return (
        f"Додано категорій: {len(data.categories)}, "
        f"записів: {len(data.records)}"
    )


def main() -> None:
    """Створити таблиці, перевірити seed.json і заповнити базу."""
    try:
        initialize_database()
        print(seed(SeedData.model_validate(read_json(SEED_PATH))))
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(map(str, item['loc']))}: {item['msg']}"
            for item in error.errors()
        )
        raise SystemExit(f"Некоректний {SEED_PATH.name}: {problems}") from None
    except (DataFileError, sqlite3.Error) as error:
        raise SystemExit(f"Заповнення скасовано: {error}") from None


if __name__ == "__main__":
    main()
