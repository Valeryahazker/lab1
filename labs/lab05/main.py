"""Консольна утиліта ЛР №5: дві HTML-сторінки, чисті дані та звіт.

Команда запуску наведена в labs/lab05/README.md.
"""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from labs.lab05 import analysis, parsing
from shared.files import DataFileError, read_text, write_new_text
from shared.student import VARIANT_NUMBER

PAGES = ("page_1.html", "page_2.html")  # саме ці файли і в цьому порядку
VARIANTS = {
    7: {
        "subject": "Доставка вантажів: доставка",
        "x": "Відстань, км",
        "y": "Тривалість, год",
        "threshold": 24,  # T: до відбору потрапляють доставки з y >= 24
    },
}
CSV_OPTIONS = {
    "index": False,
    "date_format": "%Y-%m-%d",
    "lineterminator": "\n",
}


class OutputDirError(Exception):
    """Каталог результатів не новий і не порожній."""


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    """Розібрати обов'язкові аргументи --input-dir і --output-dir."""
    parser = argparse.ArgumentParser(
        prog="python -m labs.lab05.main",
        description="HTML-сторінки варіанта: очищення, зведення, кореляція.",
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        required=True,
        help="каталог із page_1.html і page_2.html",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="новий або порожній каталог для чотирьох файлів результату",
    )
    return parser.parse_args(argv)


def check_output_dir(path: Path) -> None:
    """Дозволити лише новий або порожній каталог результатів."""
    if not path.exists():
        return
    if not path.is_dir():
        raise OutputDirError(f"{path}: це файл, а не каталог")
    if any(path.iterdir()):
        raise OutputDirError(f"{path}: каталог непорожній, оберіть новий")


def read_raw(input_dir: Path) -> pd.DataFrame:
    """Прочитати обидві сторінки та скласти первинну таблицю."""
    records = []
    for name in PAGES:
        records += parsing.parse_page(read_text(input_dir / name), name)
    return pd.DataFrame(records, columns=parsing.COLUMNS)


def render(result: analysis.Result) -> dict[str, str]:
    """Підготувати вміст усіх файлів до того, як записати перший."""
    summary = json.dumps(
        result.summary, ensure_ascii=False, indent=2, allow_nan=False
    )
    return {
        "clean.csv": result.clean.to_csv(**CSV_OPTIONS),
        "rejected.csv": result.rejected.to_csv(**CSV_OPTIONS),
        "group_summary.csv": result.groups.to_csv(**CSV_OPTIONS),
        "summary.json": summary + "\n",
    }


def write_outputs(output_dir: Path, files: dict[str, str]) -> None:
    """Створити каталог і записати файли без перезапису наявних."""
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        write_new_text(output_dir / name, text)


def fail(message: str) -> int:
    """Вивести повідомлення про помилку в stderr і повернути код 1."""
    print(message, file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    """Запустити утиліту та повернути код завершення.

    0 - записано чотири файли, 1 - помилка вхідних даних, аналізу чи
    запису, 2 - неправильні аргументи (argparse) або варіант без
    налаштувань.
    """
    if type(VARIANT_NUMBER) is not int or VARIANT_NUMBER not in VARIANTS:
        print(
            "Помилка: для VARIANT_NUMBER у shared/student.py немає "
            "налаштувань (реалізовано варіант 7)",
            file=sys.stderr,
        )
        return 2
    args = parse_args(argv)
    settings = VARIANTS[VARIANT_NUMBER]
    try:
        check_output_dir(args.output_dir)
        raw = read_raw(args.input_dir)
        result = analysis.analyze(raw, VARIANT_NUMBER, settings["threshold"])
        files = render(result)
    except (OutputDirError, OSError) as error:
        return fail(f"Помилка: {error}. Файли не змінено.")
    except DataFileError as error:
        return fail(f"Помилка читання ({args.input_dir}): {error}")
    except parsing.PageStructureError as error:
        return fail(f"Помилка структури сторінки ({args.input_dir}): {error}")
    except (analysis.AnalysisError, ValueError) as error:
        return fail(f"Помилка обчислення: {error}. Файли не записано.")
    try:
        write_outputs(args.output_dir, files)
    except (DataFileError, OSError) as error:
        message = f"Помилка запису ({args.output_dir}): {error}."
        return fail(f"{message} Результат неповний.")
    quality = result.summary["quality"]
    print(
        f"Варіант {VARIANT_NUMBER}. {settings['subject']}\n"
        f"x: {settings['x']}; y: {settings['y']}; "
        f"поріг T = {settings['threshold']}\n"
        f"Готово: карток {quality['raw_count']}, "
        f"відхилено {quality['rejected_count']}, "
        f"повторів {quality['duplicate_count']}, "
        f"чистих рядків {quality['clean_count']}\n"
        f"Файли записано в {args.output_dir}:\n{', '.join(files)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
