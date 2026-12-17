"""Очищення первинних записів, групове зведення, NumPy і кореляція."""

import math
from typing import NamedTuple

import numpy as np
import pandas as pd
from scipy import stats

from labs.lab05.parsing import COLUMNS

GROUPS = ("group-1", "group-2", "group-3", "group-4")
MISSING_Y = ("", "\N{EM DASH}")  # дозволений пропуск y: "" або тире
DATE_PATTERN = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"  # точно YYYY-MM-DD
MIN_PAIRS = 3  # навчальне правило: r не рахуємо менш ніж за 3 пари
SUMMARY_COLUMNS = [
    "group",
    "rows",
    "known_y",
    "missing_y",
    "mean_y",
    "median_y",
    "above_count",
]


class AnalysisError(Exception):
    """Дані не дають коректного результату аналізу."""


class Result(NamedTuple):
    """Таблиці та зведення, з яких складаються чотири вихідні файли."""

    clean: pd.DataFrame
    rejected: pd.DataFrame
    groups: pd.DataFrame
    summary: dict


def clean_records(
    raw: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """Застосувати правила очищення 3.3 до первинної таблиці.

    Повертає чисту таблицю, відхилені рядки з колонкою reason і
    кількість видалених повторних появ record_id.
    """
    text = {
        name: raw[name].fillna("").astype(str).str.strip()
        for name in ("record_id", "observed_at", "group", "x", "y")
    }
    exact = text["observed_at"].str.fullmatch(DATE_PATTERN)
    dates = pd.to_datetime(
        text["observed_at"].where(exact), format="%Y-%m-%d", errors="coerce"
    )
    x, y = _number(text["x"]), _number(text["y"])
    # Пропуск визначаємо за текстом: після to_numeric і тире, і "abc"
    # однаково стають NaN.
    y_missing = text["y"].isin(MISSING_Y)
    reason = np.select(  # перша умова, що спрацювала, дає причину
        [
            text["record_id"] == "",
            dates.isna(),
            ~text["group"].isin(GROUPS),
            ~_is_valid(x),
            ~(_is_valid(y) | y_missing),
        ],
        [
            "record_id порожній",
            "observed_at не є реальною датою у форматі YYYY-MM-DD",
            "group не належить до group-1...group-4",
            "x не є скінченним невід'ємним числом",
            "y не є скінченним невід'ємним числом або пропуском",
        ],
        default="",
    )
    fit = reason == ""
    rejected = raw.loc[~fit, list(COLUMNS)].assign(reason=reason[~fit])
    table = raw[["source_file", "card_index"]].assign(
        record_id=text["record_id"],
        observed_at=dates,
        group=text["group"],
        x=x,
        y=y,
    )[fit]
    # Порядок рядків: page_1.html, потім page_2.html, тож лишається
    # перша поява. Походження запису до ключа не входить.
    clean = table.drop_duplicates(subset="record_id", keep="first")
    return (
        clean.reset_index(drop=True),
        rejected.reset_index(drop=True),
        len(table) - len(clean),
    )


def group_summary(clean: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Зведення по групах; groupby сортує групи за зростанням."""
    summary = (
        clean.groupby("group")["y"]
        .agg(
            rows="size",
            known_y="count",
            mean_y="mean",
            median_y="median",
            # NaN >= T дає False, тож невідомі y не рахуються
            above_count=lambda values: int(values.ge(threshold).sum()),
        )
        .reset_index()
    )
    summary["missing_y"] = summary["rows"] - summary["known_y"]
    return summary[SUMMARY_COLUMNS]


def numpy_summary(y: pd.Series) -> dict:
    """Середнє та стандартне відхилення (ddof=0) усіх відомих y."""
    values = y.dropna().to_numpy(dtype=float)
    if values.size == 0:
        return {"mean_y": None, "std_y": None}
    if not np.isfinite(values).all():
        raise AnalysisError("NumPy: масив y містить нескінченні значення")
    with np.errstate(all="ignore"):  # переповнення перевіряємо нижче
        mean, std = np.mean(values), np.std(values, ddof=0)
    if not (np.isfinite(mean) and np.isfinite(std)):
        raise AnalysisError("NumPy: середнє або std не є скінченним числом")
    return {"mean_y": float(mean), "std_y": float(std)}


def correlation(x: pd.Series, y: pd.Series) -> dict:
    """Коефіцієнт Пірсона за повними парами (x, y) з одного рядка."""
    pairs = x.notna() & y.notna()  # одна маска для обох стовпців
    xs = x[pairs].to_numpy(dtype=float)
    ys = y[pairs].to_numpy(dtype=float)
    result = {"pairs": int(pairs.sum()), "r": None}
    if result["pairs"] < MIN_PAIRS:
        return {**result, "status": "insufficient_data"}
    if np.ptp(xs) == 0 or np.ptp(ys) == 0:
        return {**result, "status": "constant_input"}
    r = float(stats.pearsonr(xs, ys).statistic)
    if not math.isfinite(r):
        raise AnalysisError("SciPy: коефіцієнт кореляції не визначений")
    return {**result, "r": r, "status": "ok"}


def analyze(raw: pd.DataFrame, variant: int, threshold: float) -> Result:
    """Очистити первинну таблицю та обчислити всі показники звіту."""
    clean, rejected, duplicates = clean_records(raw)
    if clean.empty:
        raise AnalysisError("після очищення немає придатних рядків")
    quality = {
        "raw_count": len(raw),
        "rejected_count": len(rejected),
        "duplicate_count": duplicates,
        "clean_count": len(clean),
        "missing_y_count": int(clean["y"].isna().sum()),
    }
    if len(raw) != len(rejected) + duplicates + len(clean):
        message = "raw_count не дорівнює rejected + duplicate + clean"
        raise AnalysisError(message)
    summary = {
        "variant": variant,
        "threshold": threshold,
        "quality": quality,
        "numpy_summary": numpy_summary(clean["y"]),
        "correlation": {
            "overall": correlation(clean["x"], clean["y"]),
            "by_group": {
                name: correlation(part["x"], part["y"])
                for name, part in clean.groupby("group")
            },
        },
    }
    return Result(clean, rejected, group_summary(clean, threshold), summary)


def _number(text: pd.Series) -> pd.Series:
    """Текст із десятковою комою або крапкою у float; інакше NaN."""
    return pd.to_numeric(
        text.str.replace(",", ".", regex=False), errors="coerce"
    )


def _is_valid(number: pd.Series) -> pd.Series:
    """Скінченне невід'ємне число: NaN і нескінченність не проходять."""
    return np.isfinite(number) & number.ge(0)
