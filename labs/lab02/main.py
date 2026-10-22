"""Точка входу ЛР №2: команди demo (Завдання 1) та analyze (Завдання 2).

Запуск з кореня репозиторію:
    python -m labs.lab02.main demo
    python -m labs.lab02.main analyze --activity-log PATH --after-hours
"""

import argparse
import sys
from typing import Optional

from labs.lab02 import task1, task2


def build_parser() -> argparse.ArgumentParser:
    """Створити парсер із двома підкомандами: demo та analyze."""
    parser = argparse.ArgumentParser(
        prog="python -m labs.lab02.main",
        description="Lab 2: OOP demo (task 1) and user activity audit "
        "(task 2, variant 7).",
    )
    commands = parser.add_subparsers(
        dest="command", required=True, metavar="{demo,analyze}"
    )
    commands.add_parser("demo", help="run the OOP demonstration (task 1)")
    analyze = commands.add_parser(
        "analyze",
        help="audit a CSV user activity log (task 2)",
        description=task2.DESCRIPTION,
    )
    task2.add_arguments(analyze)
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    """Розібрати аргументи, запустити команду, повернути код виходу."""
    args = build_parser().parse_args(argv)
    if args.command == "demo":
        task1.run_demo()
        return 0
    return task2.run(args)


if __name__ == "__main__":
    sys.exit(main())
