"""Маршрути /records: CRUD, фільтри та пакетне створення."""

from typing import Annotated

from fastapi import APIRouter, Body, Path, Query

from labs.lab03 import repository
from labs.lab03.schemas import (
    RecordCreate,
    RecordFilter,
    RecordRead,
    RecordReplace,
    errors,
)

router = APIRouter(prefix="/records", tags=["Записи"])
RecordId = Annotated[int, Path(gt=0, description="Ідентифікатор запису")]
Batch = Annotated[
    list[RecordCreate],
    Body(min_length=1, max_length=100, description="Від 1 до 100 записів"),
]


@router.get(
    "", response_model=list[RecordRead], summary="Список записів з фільтрами"
)
def list_records(filters: Annotated[RecordFilter, Query()]) -> list[dict]:
    """Фільтри поєднуються через AND, сортування за зростанням id."""
    conditions = filters.model_dump(exclude={"limit", "offset"})
    return repository.list_records(conditions, filters.limit, filters.offset)


@router.post(
    "",
    response_model=RecordRead,
    status_code=201,
    summary="Створити запис",
    responses=errors(404, 409),
)
def create_record(record: RecordCreate) -> dict:
    """Категорія має існувати, code має бути унікальним."""
    return repository.create_record(record.model_dump())


@router.post(
    "/bulk",
    response_model=list[RecordRead],
    status_code=201,
    summary="Пакетне створення: усі записи або жодного",
    responses=errors(404, 409),
)
def create_records(records: Batch) -> list[dict]:
    """Pydantic перевіряє весь пакет, база зберігає його разом."""
    return repository.create_records([item.model_dump() for item in records])


@router.get(
    "/{record_id}",
    response_model=RecordRead,
    summary="Запис за id",
    responses=errors(404),
)
def get_record(record_id: RecordId) -> dict:
    """Запис разом із назвою категорії."""
    return repository.get_record(record_id)


@router.put(
    "/{record_id}",
    response_model=RecordRead,
    summary="Повна заміна змінюваних полів",
    responses=errors(404, 409),
)
def replace_record(record_id: RecordId, record: RecordReplace) -> dict:
    """Потрібні всі п'ять змінюваних полів, id не змінюється."""
    return repository.replace_record(record_id, record.model_dump())


@router.delete(
    "/{record_id}",
    status_code=204,
    summary="Видалити запис",
    responses=errors(404),
)
def delete_record(record_id: RecordId) -> None:
    """Видалити запис за id."""
    repository.delete_record(record_id)
