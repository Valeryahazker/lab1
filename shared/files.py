"""Безпечне читання та запис файлів для всіх лабораторних робіт."""

import json
from pathlib import Path


class DataFileError(Exception):
    """Файл не вдалося прочитати або розібрати."""


def read_text(path: Path) -> str:
    """Прочитати текстовий файл UTF-8; помилки дають DataFileError."""
    try:
        with path.open(encoding="utf-8") as file:
            return file.read()
    except FileNotFoundError:
        reason = "файл не знайдено"
    except IsADirectoryError:
        reason = "це папка, а не файл"
    except PermissionError:
        reason = "немає прав на читання"
    except UnicodeDecodeError:
        reason = "файл не в кодуванні UTF-8"
    except OSError as error:
        reason = error.strerror or "помилка читання"
    raise DataFileError(f"{path.name}: {reason}")


def read_json(path: Path) -> object:
    """Прочитати JSON-файл; некоректний JSON - DataFileError."""
    try:
        return json.loads(read_text(path))
    except json.JSONDecodeError as error:
        message = f"{path.name}: некоректний JSON, рядок {error.lineno}"
        raise DataFileError(message) from None


def write_new_text(path: Path, text: str) -> None:
    """Створити новий файл UTF-8 з текстом; наявний файл не змінюється.

    Режим "x" відмовляє, якщо файл уже існує, тож попередні результати
    не перезаписуються. Помилки запису дають DataFileError.
    """
    try:
        with path.open("x", encoding="utf-8", newline="") as file:
            file.write(text)
        return
    except FileExistsError:
        reason = "файл уже існує"
    except PermissionError:
        reason = "немає прав на запис"
    except OSError as error:
        reason = error.strerror or "помилка запису"
    raise DataFileError(f"{path.name}: {reason}")
