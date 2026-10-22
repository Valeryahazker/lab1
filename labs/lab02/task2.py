"""Завдання 2, варіант 7: аналізатор журналів активності користувачів.

Утиліта читає CSV (Timestamp, UserID, Action, Resource, IP), шукає дії
в позаробочий час і масові запити до критичних ресурсів, пише тривоги
в журнал (logging) і зберігає підозрілі події в JSON-звіт.
"""

import argparse
import csv
import ipaddress
import json
import logging
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, fields
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Optional

from shared.student import VARIANT_NUMBER

DESCRIPTION = (
    "User Activity Audit (lab 2, variant 7): off-hours actions and mass "
    "requests to critical resources in a CSV activity log."
)
LAB_DIR = Path(__file__).resolve().parent
DEFAULT_REPORT = LAB_DIR / "reports" / "off_hours_audit.json"

NIGHT_START = time(22, 0)
NIGHT_END = time(6, 0)
WEEKEND = frozenset({5, 6})  # субота і неділя (понеділок = 0)
DAY_NAMES = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)
RATE_WINDOW = timedelta(seconds=60)
DEFAULT_RATE_LIMIT = 50  # запитів за хвилину до одного ресурсу
DEFAULT_CRITICAL_PATTERN = (
    r"confidential|secret|finance|payroll|salary|export|backup|admin"
    r"|database|credential"
)
TOP_USERS = 5

# Власний рівень журналу для тривог: між WARNING (30) і ERROR (40).
ALERT = 35
logging.addLevelName(ALERT, "ALERT")
logger = logging.getLogger("activity_audit")

# Можливі назви колонок (без регістру, пробілів і _) для кожного поля.
COLUMN_ALIASES = {
    "timestamp": ("timestamp", "time", "datetime", "date", "eventtime"),
    "user": ("userid", "user", "username", "login", "employeeid"),
    "action": ("action", "event", "method", "operation"),
    "resource": ("resource", "object", "target", "uri", "url", "path"),
    "ip": ("ip", "ipaddress", "sourceip", "srcip", "clientip"),
}
# Формати часу, які не розпізнає datetime.fromisoformat().
TIMESTAMP_FORMATS = (
    "%d.%m.%Y %H:%M:%S",
    "%d/%m/%Y %H:%M:%S",
    "%Y/%m/%d %H:%M:%S",
)


@dataclass(frozen=True)
class ActivityEvent:
    """Одна дія користувача з CSV-журналу."""

    timestamp: datetime
    user: str
    action: str
    resource: str
    ip: str
    line: int  # номер рядка у файлі, щоб знайти подію вручну


@dataclass
class OffHoursAlert:
    """Дії користувача з одним ресурсом у позаробочий час."""

    user: str
    resource: str
    count: int
    first_seen: datetime
    last_seen: datetime
    reasons: list[str]
    ips: list[str]
    critical: bool
    events: list[ActivityEvent] = field(default_factory=list, repr=False)


@dataclass
class MassRequestAlert:
    """Пік запитів користувача до критичного ресурсу за хвилину."""

    user: str
    resource: str
    requests: int
    window_start: datetime
    window_end: datetime
    actions: dict[str, int]
    ips: list[str]
    events: list[ActivityEvent] = field(default_factory=list, repr=False)


@dataclass
class ParseStats:
    """Лічильники розбору CSV."""

    rows: int = 0
    skipped: int = 0
    invalid_ips: int = 0


@dataclass
class AuditResult:
    """Результат аналізу журналу."""

    stats: ParseStats
    by_user: dict[str, list[ActivityEvent]]
    off_hours: list[OffHoursAlert]
    mass_requests: list[MassRequestAlert]

    @property
    def events(self) -> list[ActivityEvent]:
        """Усі коректні події, впорядковані за часом."""
        merged = [e for events in self.by_user.values() for e in events]
        return sorted(merged, key=lambda event: event.timestamp)


# ---------------------------------------------------------------------
# Читання та розбір CSV


def parse_timestamp(value: str) -> datetime:
    """Розібрати час події: ISO 8601 або кілька поширених форматів."""
    text = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        parsed = _parse_with_formats(text)
    # Час у журналі вважаємо місцевим часом компанії.
    return parsed.replace(tzinfo=None)


def _parse_with_formats(text: str) -> datetime:
    """Спробувати запасні формати часу з TIMESTAMP_FORMATS."""
    for pattern in TIMESTAMP_FORMATS:
        try:
            return datetime.strptime(text, pattern)
        except ValueError:
            continue
    raise ValueError(f"unsupported timestamp {text!r}")


def _normalize(name: str) -> str:
    """Звести назву колонки до малих літер без розділювачів."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


def resolve_columns(fieldnames: list[str]) -> dict[str, str]:
    """Знайти в заголовку CSV колонки для кожного поля події."""
    by_key = {_normalize(name): name for name in fieldnames}
    columns = {}
    for name, aliases in COLUMN_ALIASES.items():
        found = next((by_key[a] for a in aliases if a in by_key), None)
        if found is None:
            header = ", ".join(fieldnames)
            raise ValueError(f"no column for {name!r} (header: {header})")
        columns[name] = found
    return columns


def _is_valid_ip(value: str) -> bool:
    """Перевірити IPv4/IPv6-адресу модулем ipaddress."""
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True


def _skip(line: int, reason: str, stats: ParseStats) -> None:
    """Пропустити некоректний рядок і записати попередження."""
    stats.skipped += 1
    logger.warning("Line %d skipped: %s", line, reason)


def _parse_row(
    row: dict[str, Optional[str]],
    columns: dict[str, str],
    line: int,
    stats: ParseStats,
) -> Optional[ActivityEvent]:
    """Перетворити рядок CSV на подію; некоректний рядок пропустити."""
    values = {
        name: (row.get(column) or "").strip()
        for name, column in columns.items()
    }
    try:
        moment = parse_timestamp(values["timestamp"])
    except ValueError:
        _skip(line, f"bad timestamp {values['timestamp']!r}", stats)
        return None
    if not values["user"]:
        _skip(line, "empty UserID", stats)
        return None
    if not _is_valid_ip(values["ip"]):
        stats.invalid_ips += 1
        logger.warning("Line %d: invalid IP address %r", line, values["ip"])
    return ActivityEvent(
        timestamp=moment,
        user=values["user"],
        action=values["action"],
        resource=values["resource"],
        ip=values["ip"],
        line=line,
    )


def read_events(path: Path, stats: ParseStats) -> Iterator[ActivityEvent]:
    """Читати CSV рядок за рядком і віддавати події (генератор)."""
    with path.open(newline="", encoding="utf-8-sig") as file:
        header_line = file.readline()
        file.seek(0)
        delimiter = max(",;\t|", key=header_line.count)
        reader = csv.DictReader(file, delimiter=delimiter)
        if not reader.fieldnames:
            raise ValueError("file is empty or has no header row")
        columns = resolve_columns(list(reader.fieldnames))
        for row in reader:
            stats.rows += 1
            event = _parse_row(row, columns, reader.line_num, stats)
            if event is not None:
                yield event


# ---------------------------------------------------------------------
# Аналіз


def off_hours_reasons(moment: datetime) -> list[str]:
    """Причини, чому момент позаробочий: night, weekend або обидві."""
    reasons = []
    if moment.weekday() in WEEKEND:
        reasons.append("weekend")
    clock = moment.time()
    if clock >= NIGHT_START or clock < NIGHT_END:
        reasons.append("night")
    return reasons


def _work_day(moment: datetime) -> date:
    """Доба, що починається о 06:00: ніч не розривається північчю."""
    return (moment - timedelta(hours=NIGHT_END.hour)).date()


def group_by_user(
    events: Iterable[ActivityEvent],
) -> dict[str, list[ActivityEvent]]:
    """Згрупувати події за користувачами через defaultdict."""
    by_user: defaultdict[str, list[ActivityEvent]] = defaultdict(list)
    for event in events:
        by_user[event.user].append(event)
    for user_events in by_user.values():
        user_events.sort(key=lambda event: event.timestamp)
    return dict(by_user)


def find_off_hours(
    by_user: dict[str, list[ActivityEvent]], critical: re.Pattern[str]
) -> list[OffHoursAlert]:
    """Тривоги про дії вночі та у вихідні: користувач, ресурс, доба."""
    alerts = []
    for user, events in by_user.items():
        groups = defaultdict(list)  # (ресурс, доба) -> події
        for event in events:
            if off_hours_reasons(event.timestamp):
                key = (event.resource, _work_day(event.timestamp))
                groups[key].append(event)
        for (resource, _day), group in groups.items():
            reasons = {
                r for e in group for r in off_hours_reasons(e.timestamp)
            }
            alerts.append(
                OffHoursAlert(
                    user=user,
                    resource=resource,
                    count=len(group),
                    first_seen=group[0].timestamp,
                    last_seen=group[-1].timestamp,
                    reasons=sorted(reasons),
                    ips=sorted({e.ip for e in group}),
                    critical=bool(critical.search(resource)),
                    events=group,
                )
            )
    alerts.sort(key=lambda a: (not a.critical, -a.count, a.first_seen))
    return alerts


def peak_window(series: list[ActivityEvent]) -> list[ActivityEvent]:
    """Найбільше подій у будь-якому вікні 60 с (два вказівники)."""
    best_start, best_end = 0, 0
    start = 0
    for end, event in enumerate(series, 1):
        while event.timestamp - series[start].timestamp >= RATE_WINDOW:
            start += 1
        if end - start > best_end - best_start:
            best_start, best_end = start, end
    return series[best_start:best_end]


def find_mass_requests(
    by_user: dict[str, list[ActivityEvent]],
    critical: re.Pattern[str],
    rate_limit: int,
) -> list[MassRequestAlert]:
    """Тривоги: понад rate_limit запитів за хвилину до ресурсу."""
    alerts = []
    for user, events in by_user.items():
        by_resource = defaultdict(list)  # ресурс -> події
        for event in events:
            if critical.search(event.resource):
                by_resource[event.resource].append(event)
        for resource, series in by_resource.items():
            peak = peak_window(series)
            if len(peak) <= rate_limit:
                continue
            actions = Counter(e.action for e in peak)
            alerts.append(
                MassRequestAlert(
                    user=user,
                    resource=resource,
                    requests=len(peak),
                    window_start=peak[0].timestamp,
                    window_end=peak[-1].timestamp,
                    actions=dict(actions.most_common()),
                    ips=sorted({e.ip for e in peak}),
                    events=peak,
                )
            )
    alerts.sort(key=lambda alert: -alert.requests)
    return alerts


def analyze(
    path: Path,
    *,
    after_hours: bool,
    critical: re.Pattern[str],
    rate_limit: int,
) -> AuditResult:
    """Прочитати журнал і знайти аномалії."""
    stats = ParseStats()
    by_user = group_by_user(read_events(path, stats))
    off_hours = find_off_hours(by_user, critical) if after_hours else []
    mass = find_mass_requests(by_user, critical, rate_limit)
    return AuditResult(stats, by_user, off_hours, mass)


# ---------------------------------------------------------------------
# Вивід і звіт


def _display(path: Path) -> str:
    """Шлях відносно поточної папки, якщо це можливо."""
    try:
        return path.resolve().relative_to(Path.cwd()).as_posix()
    except ValueError:
        return str(path)


def _day_and_time(moment: datetime) -> str:
    """Наприклад: Sunday 2026-09-27 03:45:12."""
    return f"{DAY_NAMES[moment.weekday()]} {moment:%Y-%m-%d %H:%M:%S}"


def format_off_hours(alert: OffHoursAlert) -> str:
    """Текст тривоги про позаробочу активність."""
    ips = ", ".join(alert.ips)
    if alert.count == 1:
        return (
            f"User '{alert.user}' accessed '{alert.resource}' on "
            f"{_day_and_time(alert.first_seen)} from IP {ips}"
        )
    return (
        f"User '{alert.user}' performed {alert.count} actions on "
        f"{_day_and_time(alert.first_seen)}-{alert.last_seen:%H:%M:%S} "
        f"(Resource: {alert.resource}, IP: {ips})"
    )


def format_mass_requests(alert: MassRequestAlert) -> str:
    """Текст тривоги про масові запити."""
    if len(alert.actions) == 1:
        kind = f"{next(iter(alert.actions))} requests"
    else:
        parts = ", ".join(f"{a}: {n}" for a, n in alert.actions.items())
        kind = f"requests ({parts})"
    return (
        f"User '{alert.user}' executed {alert.requests} {kind} to "
        f"{alert.resource} within {RATE_WINDOW.seconds} seconds "
        f"({_day_and_time(alert.window_start)}-{alert.window_end:%H:%M:%S}, "
        f"IP: {', '.join(alert.ips)})"
    )


def print_report(result: AuditResult, args: argparse.Namespace) -> None:
    """Вивести розділи звіту в консоль; тривоги йдуть через logging."""
    print("\n=== Off-Hours Activity Alerts (22:00 - 06:00 / Weekends) ===")
    if not args.after_hours:
        print("Off-hours check is off (use --after-hours to enable).")
    elif not result.off_hours:
        print("No off-hours activity found.")
    for alert in result.off_hours:
        level = ALERT if alert.critical else logging.WARNING
        logger.log(level, format_off_hours(alert))

    limit = args.rate_limit
    print(f"\n=== Mass Download Anomalies (>{limit} requests/min) ===")
    if not result.mass_requests:
        print("No mass requests to critical resources found.")
    for alert in result.mass_requests:
        logger.log(ALERT, format_mass_requests(alert))

    print(f"\n=== Top-{TOP_USERS} Users by Activity ===")
    per_user = summarize_users(result, args.critical_pattern)
    ranking = Counter(
        {user: info["events"] for user, info in per_user.items()}
    )
    print(f"{'User':<16}{'Events':>8}{'Off-hours':>11}{'Critical':>10}")
    for user, total in ranking.most_common(TOP_USERS):
        night = per_user[user]["off_hours"]
        critical = per_user[user]["critical_resources"]
        print(f"{user:<16}{total:>8}{night:>11}{critical:>10}")
    print()


def _jsonable(value: object) -> object:
    """Перетворити datetime/date для json.dump."""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    raise TypeError(f"{type(value).__name__} is not JSON serializable")


def _as_dict(item: object) -> dict[str, object]:
    """Поля dataclass для JSON без службового списку подій."""
    return {
        f.name: getattr(item, f.name)
        for f in fields(item)
        if f.name != "events"
    }


def collect_suspicious(result: AuditResult) -> list[dict[str, object]]:
    """Підозрілі події з позначками, за що саме їх відібрано."""
    flags: defaultdict[ActivityEvent, set[str]] = defaultdict(set)
    for alert in result.off_hours:
        for event in alert.events:
            flags[event].add("off_hours")
    for alert in result.mass_requests:
        for event in alert.events:
            flags[event].add("mass_requests")
    ordered = sorted(flags.items(), key=lambda item: item[0].timestamp)
    return [
        {**_as_dict(event), "flags": sorted(marks)} for event, marks in ordered
    ]


def summarize_users(
    result: AuditResult, critical: re.Pattern[str]
) -> dict[str, dict[str, object]]:
    """Статистика по кожному користувачу (групування з defaultdict)."""
    summary = {}
    for user, events in sorted(result.by_user.items()):
        summary[user] = {
            "events": len(events),
            "off_hours": sum(
                bool(off_hours_reasons(e.timestamp)) for e in events
            ),
            "critical_resources": sum(
                bool(critical.search(e.resource)) for e in events
            ),
            "ips": sorted({e.ip for e in events}),
        }
    return summary


def build_report(
    result: AuditResult, source: Path, args: argparse.Namespace
) -> dict[str, object]:
    """Скласти JSON-звіт: параметри, підсумок, тривоги, події."""
    events = result.events
    suspicious = collect_suspicious(result)
    return {
        "tool": "user_activity_audit",
        "variant": VARIANT_NUMBER,
        "generated_at": datetime.now(timezone.utc).isoformat(
            timespec="seconds"
        ),
        "source": _display(source),
        "parameters": {
            "after_hours": args.after_hours,
            "night_hours": f"{NIGHT_START:%H:%M}-{NIGHT_END:%H:%M}",
            "weekend_days": [DAY_NAMES[d] for d in sorted(WEEKEND)],
            "rate_limit_per_minute": args.rate_limit,
            "critical_pattern": args.critical_pattern.pattern,
        },
        "summary": {
            "rows_read": result.stats.rows,
            "records_processed": len(events),
            "rows_skipped": result.stats.skipped,
            "invalid_ips": result.stats.invalid_ips,
            "users": len(result.by_user),
            "period": {
                "from": events[0].timestamp,
                "to": events[-1].timestamp,
            },
            "off_hours_alerts": len(result.off_hours),
            "mass_request_alerts": len(result.mass_requests),
            "suspicious_events": len(suspicious),
        },
        "off_hours_alerts": [_as_dict(a) for a in result.off_hours],
        "mass_request_alerts": [_as_dict(a) for a in result.mass_requests],
        "users": summarize_users(result, args.critical_pattern),
        "suspicious_events": suspicious,
    }


def write_report(path: Path, report: dict[str, object]) -> None:
    """Зберегти звіт у JSON (UTF-8, з відступами)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        json.dump(
            report, file, ensure_ascii=False, indent=2, default=_jsonable
        )


# ---------------------------------------------------------------------
# CLI та логування


def configure_logging(log_file: Optional[Path]) -> None:
    """Консоль: INFO і вище; файл (якщо задано): усе від DEBUG."""
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    for handler in list(logger.handlers):
        handler.close()
        logger.removeHandler(handler)
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.INFO)
    console.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
    logger.addHandler(console)
    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        to_file = logging.FileHandler(log_file, encoding="utf-8")
        to_file.setLevel(logging.DEBUG)
        to_file.setFormatter(
            logging.Formatter(
                "%(asctime)s [%(levelname)s] %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )
        logger.addHandler(to_file)


def existing_file(value: str) -> Path:
    """Тип argparse: шлях до наявного файлу."""
    path = Path(value)
    if not path.is_file():
        raise argparse.ArgumentTypeError(f"file not found: {value}")
    return path


def positive_int(value: str) -> int:
    """Тип argparse: ціле число, більше за нуль."""
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"not an integer: {value!r}"
        ) from None
    if number <= 0:
        raise argparse.ArgumentTypeError(f"must be positive: {number}")
    return number


def regex(value: str) -> re.Pattern[str]:
    """Тип argparse: регулярний вираз без урахування регістру."""
    try:
        return re.compile(value, re.IGNORECASE)
    except re.error as error:
        raise argparse.ArgumentTypeError(f"invalid regex: {error}") from None


def add_arguments(parser: argparse.ArgumentParser) -> None:
    """Описати аргументи утиліти (спільні для main.py і task2.py)."""
    parser.add_argument(
        "--activity-log",
        required=True,
        type=existing_file,
        metavar="PATH",
        help="CSV log with Timestamp, UserID, Action, Resource, IP columns",
    )
    parser.add_argument(
        "--after-hours",
        action="store_true",
        help="report activity at night (22:00-06:00) and on weekends",
    )
    parser.add_argument(
        "--out-report",
        type=Path,
        metavar="PATH",
        help="JSON report (default: labs/lab02/reports/off_hours_audit.json)",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        metavar="PATH",
        help="also write the log, with DEBUG details, to this file",
    )
    parser.add_argument(
        "--rate-limit",
        type=positive_int,
        default=DEFAULT_RATE_LIMIT,
        metavar="N",
        help="max requests per minute to one critical resource "
        "(default: %(default)s)",
    )
    parser.add_argument(
        "--critical-pattern",
        type=regex,
        default=DEFAULT_CRITICAL_PATTERN,
        metavar="REGEX",
        help="case-insensitive regex for critical resource names",
    )


def run(args: argparse.Namespace) -> int:
    """Виконати аналіз за аргументами CLI; повернути код виходу."""
    configure_logging(args.log_file)
    source = args.activity_log
    logger.info("Reading user activity log %s...", _display(source))
    logger.debug(
        "after_hours=%s, rate_limit=%d, critical=%r",
        args.after_hours,
        args.rate_limit,
        args.critical_pattern.pattern,
    )
    try:
        result = analyze(
            source,
            after_hours=args.after_hours,
            critical=args.critical_pattern,
            rate_limit=args.rate_limit,
        )
    except OSError as error:
        logger.error("Cannot read %s: %s", _display(source), error)
        return 1
    except (ValueError, csv.Error) as error:
        logger.error("Invalid activity log %s: %s", _display(source), error)
        return 1
    events = result.events
    if not events:
        logger.error("No valid records in %s", _display(source))
        return 1
    logger.info("Total records processed: %d.", len(events))
    logger.info(
        "Users: %d, period: %s - %s, skipped rows: %d.",
        len(result.by_user),
        f"{events[0].timestamp:%Y-%m-%d %H:%M:%S}",
        f"{events[-1].timestamp:%Y-%m-%d %H:%M:%S}",
        result.stats.skipped,
    )
    print_report(result, args)

    out = args.out_report or DEFAULT_REPORT
    try:
        write_report(out, build_report(result, source, args))
    except OSError as error:
        logger.error("Cannot write report %s: %s", _display(out), error)
        return 1
    logger.info("Anomalous activity report written to %s", _display(out))
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    """Окремий запуск: python -m labs.lab02.task2 --activity-log ..."""
    parser = argparse.ArgumentParser(
        prog="python -m labs.lab02.task2", description=DESCRIPTION
    )
    add_arguments(parser)
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
