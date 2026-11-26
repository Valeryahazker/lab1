"""Консольна утиліта ЛР №4: звіт про CVE з NVD за правилом варіанта.

Команди запуску наведено в labs/lab04/README.md.
"""

import argparse
import json
import re
import sys
from pathlib import Path

from labs.lab04 import analysis, api_client
from shared.files import DataFileError, read_json
from shared.student import VARIANT_NUMBER

CVE_PATTERN = re.compile(r"CVE-[0-9]{4}-[0-9]{4,}")


def cve_argument(value: str) -> str:
    """Перевірити --cve: повний збіг із шаблоном, регістр важливий."""
    if not CVE_PATTERN.fullmatch(value):
        message = "очікується формат CVE-РРРР-NNNN, наприклад CVE-2021-44228"
        raise argparse.ArgumentTypeError(message)
    return value


def load_response(path: Path) -> object:
    """Прочитати локальну відповідь NVD із JSON-файлу в UTF-8."""
    return read_json(path)


def main(argv: list[str] | None = None) -> int:
    """Запустити утиліту і повернути код завершення.

    0 - звіт сформовано, 1 - помилка отримання, читання чи даних,
    2 - неправильний номер варіанта або аргументи (для аргументів
    argparse сам завершує програму через SystemExit(2)).
    """
    if not analysis.is_valid_variant(VARIANT_NUMBER):
        print(
            "Помилка: VARIANT_NUMBER у shared/student.py має бути "
            "цілим числом від 1 до 15",
            file=sys.stderr,
        )
        return 2
    parser = argparse.ArgumentParser(
        prog="python -m labs.lab04.main",
        description="Звіт про CVE з NVD за правилом варіанта.",
    )
    parser.add_argument(
        "--cve",
        required=True,
        type=cve_argument,
        help="ідентифікатор, наприклад CVE-2021-44228",
    )
    parser.add_argument(
        "--input",
        type=Path,
        help="локальна відповідь NVD у JSON: без запиту до мережі",
    )
    args = parser.parse_args(argv)
    try:
        if args.input is None:
            payload = api_client.fetch_response(args.cve)
        else:
            payload = load_response(args.input)
        record = analysis.extract_record(payload, args.cve)
        report = analysis.build_report(record, args.cve, VARIANT_NUMBER)
    except api_client.FetchError as error:
        message = f"Помилка запиту до NVD: {error}"
    except DataFileError as error:
        message = f"Помилка читання файлу: {error}"
    except ValueError as error:
        message = f"Некоректні дані відповіді: {error}"
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    print(message, file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
