"""Pydantic-моделі запитів і відповідей."""

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from labs.lab03.config import VALUE_MIN

Status = Literal["new", "in_progress", "done"]


class InputModel(BaseModel):
    """Тіло запиту: суворі типи, без зайвих полів і крайніх пробілів."""

    model_config = ConfigDict(
        strict=True, extra="forbid", str_strip_whitespace=True
    )


class CategoryCreate(InputModel):
    """Нова категорія: тип інциденту."""

    name: str = Field(min_length=2, max_length=40, examples=["cloud"])


class CategoryRead(CategoryCreate):
    """Категорія з бази."""

    id: int


class RecordCreate(InputModel):
    """Змінювані поля запису; id створює база."""

    code: str = Field(min_length=3, max_length=40, examples=["V07-09"])
    title: str = Field(
        min_length=3, max_length=120, examples=["Вимірювання реагування 09"]
    )
    category_id: int = Field(gt=0, examples=[1])
    value: float = Field(
        ge=VALUE_MIN,
        allow_inf_nan=False,
        description="Час реагування, хвилин",
        examples=[42.5],
    )
    status: Status


class RecordReplace(RecordCreate):
    """Тіло PUT: усі змінювані поля обов'язкові."""


class RecordRead(RecordCreate):
    """Запис разом з id і назвою категорії."""

    id: int
    category_name: str


class RecordFilter(BaseModel):
    """Параметри запиту GET /records."""

    category_id: Optional[int] = Field(
        None, gt=0, description="Лише записи цієї категорії"
    )
    status: Optional[Status] = Field(
        None, description="Лише записи з цим статусом"
    )
    min_value: Optional[float] = Field(
        None,
        ge=VALUE_MIN,
        allow_inf_nan=False,
        description="Записи з value >= min_value, хвилин",
    )
    q: Optional[str] = Field(
        None,
        min_length=1,
        max_length=120,
        description="Підрядок у title з урахуванням регістру",
    )
    limit: int = Field(20, ge=1, le=100, description="Скільки повернути")
    offset: int = Field(0, ge=0, description="Скільки пропустити")


class StudentRead(BaseModel):
    """Дані студента з shared/student.py."""

    student_name: str
    group_name: str
    variant_number: int


class ErrorMessage(BaseModel):
    """Тіло відповіді з помилкою."""

    detail: str


ERRORS = {
    404: {
        "model": ErrorMessage,
        "description": "Запис або категорію не знайдено",
    },
    409: {
        "model": ErrorMessage,
        "description": "Дублікат значення або категорія із записами",
    },
}


def errors(*codes: int) -> dict:
    """Можливі помилки маршруту для Swagger UI."""
    return {code: ERRORS[code] for code in codes}
