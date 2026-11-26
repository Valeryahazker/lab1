"""Маршрути /categories."""

from typing import Annotated

from fastapi import APIRouter, Path

from labs.lab03 import repository
from labs.lab03.schemas import CategoryCreate, CategoryRead, errors

router = APIRouter(prefix="/categories", tags=["Категорії"])
CategoryId = Annotated[int, Path(gt=0, description="Ідентифікатор категорії")]


@router.get("", response_model=list[CategoryRead], summary="Список категорій")
def list_categories() -> list[dict]:
    """Усі категорії за зростанням id."""
    return repository.list_categories()


@router.post(
    "",
    response_model=CategoryRead,
    status_code=201,
    summary="Створити категорію",
    responses=errors(409),
)
def create_category(category: CategoryCreate) -> dict:
    """Назва категорії має бути унікальною."""
    return repository.create_category(category.name)


@router.delete(
    "/{category_id}",
    status_code=204,
    summary="Видалити порожню категорію",
    responses=errors(404, 409),
)
def delete_category(category_id: CategoryId) -> None:
    """Категорію із записами видалити не можна (ON DELETE RESTRICT)."""
    repository.delete_category(category_id)
