"""FastAPI-застосунок: маршрути, обробка помилок і створення таблиць.

Запуск із кореня репозиторію:
    uvicorn labs.lab03.main:app --reload --host 127.0.0.1 --port 8000
"""

import logging
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from labs.lab03 import config
from labs.lab03.database import initialize_database
from labs.lab03.repository import ConflictError, NotFoundError
from labs.lab03.routers import categories, records
from labs.lab03.schemas import StudentRead
from shared import student

logger = logging.getLogger(__name__)
HTTP_CODES = {NotFoundError: 404, ConflictError: 409}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Під час запуску створити відсутні таблиці, дані не змінювати."""
    initialize_database()
    yield


app = FastAPI(
    title=config.TITLE, description=config.DESCRIPTION, lifespan=lifespan
)
app.include_router(categories.router)
app.include_router(records.router)


@app.exception_handler(NotFoundError)
@app.exception_handler(ConflictError)
def data_error(request: Request, error: Exception) -> JSONResponse:
    """404 або 409 для винятків шару даних."""
    return JSONResponse(
        status_code=HTTP_CODES[type(error)], content={"detail": str(error)}
    )


@app.exception_handler(sqlite3.Error)
def database_error(request: Request, error: sqlite3.Error) -> JSONResponse:
    """500: деталі в журнал сервера, клієнту - без SQL і шляхів."""
    logger.error("Помилка SQLite: %s", error, exc_info=error)
    return JSONResponse(
        status_code=500, content={"detail": "Внутрішня помилка бази даних"}
    )


@app.exception_handler(RequestValidationError)
def invalid_request(
    request: Request, error: RequestValidationError
) -> JSONResponse:
    """422 без поля input: inf і NaN з нього не запишуться в JSON."""
    detail = [
        {key: item[key] for key in ("type", "loc", "msg")}
        for item in error.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": detail})


@app.get("/ping", tags=["Службові"], summary="Перевірка доступності API")
def ping() -> dict:
    """Відповідь {"status": "ok"}, якщо сервер працює."""
    return {"status": "ok"}


@app.get(
    "/student",
    response_model=StudentRead,
    tags=["Службові"],
    summary="Дані студента",
)
def get_student() -> dict:
    """ПІБ, група та варіант з shared/student.py."""
    return {
        "student_name": student.STUDENT_NAME,
        "group_name": student.GROUP_NAME,
        "variant_number": student.VARIANT_NUMBER,
    }
