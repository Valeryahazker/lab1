"""Тести ЛР №5: розбір HTML, очищення, зведення, кореляція і запуск."""

import json
from pathlib import Path

import pandas as pd
import pytest

from labs.lab05 import main
from labs.lab05.analysis import (
    AnalysisError,
    analyze,
    clean_records,
    correlation,
    group_summary,
)
from labs.lab05.parsing import COLUMNS, PageStructureError, parse_page
from shared import files

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "variant_07"
EM_DASH = "\N{EM DASH}"
DAY = "2026-10-19"


def card(record_id="A-1", date=DAY, group="group-1", x="1", y="10"):
    """HTML однієї картки article.measurement."""
    return (
        f'<article class="measurement featured" data-id="{record_id}">'
        "<h2>Спостереження <span>1</span></h2>"
        f'<time datetime="{date}">Дата: {date}</time>'
        f'<span class="group"> {group} </span>'
        f'<span class="x"> {x} </span><span class="y"> {y} </span>'
        "</article>"
    )


def page(*cards: str) -> str:
    """Сторінка: службовий текст поза контейнером, картки в ньому."""
    return (
        '<p>Службовий текст</p><aside><span class="y">999999</span></aside>'
        f'<main id="measurements">{"".join(cards)}</main>'
    )


def raw_table(*rows: tuple) -> pd.DataFrame:
    """Первинна таблиця: рядки (record_id, observed_at, group, x, y)."""
    records = [
        dict(zip(COLUMNS, ("page_1.html", index, *row)))
        for index, row in enumerate(rows, start=1)
    ]
    return pd.DataFrame(records, columns=COLUMNS)


def make_pages(tmp_path: Path, page_1, page_2) -> Path:
    """Каталог сторінок: str - UTF-8, bytes - як є, None - без файлу."""
    folder = tmp_path / "input"
    folder.mkdir()
    for name, content in zip(main.PAGES, (page_1, page_2)):
        if isinstance(content, str):
            content = content.encode("utf-8")
        if content is not None:
            (folder / name).write_bytes(content)
    return folder


def run(input_dir: Path, output_dir: Path, capsys) -> tuple[int, str, str]:
    """Викликати main() і повернути код завершення, stdout і stderr."""
    argv = ["--input-dir", str(input_dir), "--output-dir", str(output_dir)]
    code = main.main(argv)
    out, err = capsys.readouterr()
    return code, out, err


@pytest.fixture(scope="module")
def run_07(tmp_path_factory):
    """Каталог результатів одного повного запуску на variant_07."""
    output = tmp_path_factory.mktemp("results") / "run_07"
    argv = ["--input-dir", str(DATA_DIR), "--output-dir", str(output)]
    assert main.main(argv) == 0
    return output


def test_parse_takes_cards_only_from_container():
    """Картки з main#measurements - записи, решта сторінки - ні."""
    outside = '<article class="measurement" data-id="OUT"></article>'
    without_fields = (
        '<article class="measurement"><b class="x">3</b></article>'
    )
    html = outside + page(card("V07-001", x="12,5", y="1,20"), without_fields)
    assert parse_page(html, "page_1.html") == [
        {
            "source_file": "page_1.html",
            "card_index": 1,
            "record_id": "V07-001",
            "observed_at": DAY,
            "group": "group-1",
            "x": "12,5",
            "y": "1,20",
        },
        {
            "source_file": "page_1.html",
            "card_index": 2,
            "record_id": "",
            "observed_at": "",
            "group": "",
            "x": "3",
            "y": "",
        },
    ]


@pytest.mark.parametrize(
    "html",
    [
        "",
        f'<div id="measurements">{card()}</div>',
        f'<main id="other">{card()}</main>',
        '<main id="measurements"><article class="note"></article></main>',
    ],
)
def test_page_without_container_or_cards_fails(html):
    """Немає main#measurements або карток - помилка структури."""
    with pytest.raises(PageStructureError, match="page_2.html"):
        parse_page(html, "page_2.html")


def test_clean_converts_numbers_and_keeps_missing_y():
    """Кома і крапка дають числа, "" і тире - пропуск, 0 - відоме y."""
    raw = raw_table(
        ("A-1", DAY, "group-1", "12,5", "1,20"),
        ("A-2", DAY, "group-2", "3.5", ""),
        ("A-3", DAY, "group-3", "0", EM_DASH),
        ("A-4", DAY, "group-4", "4", "0"),
    )
    clean, rejected, duplicates = clean_records(raw)
    assert (len(clean), len(rejected), duplicates) == (4, 0, 0)
    assert clean["x"].tolist() == pytest.approx([12.5, 3.5, 0.0, 4.0])
    assert clean["y"].isna().tolist() == [False, True, True, False]
    assert clean.loc[[0, 3], "y"].tolist() == pytest.approx([1.2, 0.0])
    assert clean["observed_at"].dt.strftime("%Y-%m-%d").tolist() == [DAY] * 4


@pytest.mark.parametrize(
    ("row", "field"),
    [
        (("  ", DAY, "group-1", "1", "1"), "record_id"),
        (("A-1", "2026-02-30", "group-1", "1", "1"), "observed_at"),
        (("A-1", "2026-1-05", "group-1", "1", "1"), "observed_at"),
        (("A-1", "19.10.2026", "group-1", "1", "1"), "observed_at"),
        (("A-1", "", "group-1", "1", "1"), "observed_at"),
        (("A-1", DAY, "group-5", "1", "1"), "group"),
        (("A-1", DAY, "group-1", "-1", "1"), "x"),
        (("A-1", DAY, "group-1", "", "1"), "x"),
        (("A-1", DAY, "group-1", "inf", "1"), "x"),
        (("A-1", DAY, "group-1", "1", "abc"), "y"),
        (("A-1", DAY, "group-1", "1", "NaN"), "y"),
        (("A-1", DAY, "group-1", "1", "-0,5"), "y"),
        (("", "2026-02-30", "group-9", "-1", "abc"), "record_id"),
    ],
)
def test_unfit_row_is_rejected_with_reason(row, field):
    """Непридатний рядок: первинні поля і перша за порядком причина."""
    raw = raw_table(row)
    clean, rejected, _ = clean_records(raw)
    assert clean.empty
    assert rejected.drop(columns="reason").equals(raw)
    assert rejected.loc[0, "reason"].split()[0] == field


def test_duplicate_keeps_first_fit_appearance():
    """Лишається перша придатна поява record_id, повтор рахується."""
    raw = raw_table(
        ("A-1", DAY, "group-1", "1", "10"),
        ("A-2", "2026-02-30", "group-1", "2", "20"),  # непридатна поява
        ("A-1", DAY, "group-2", "9", "90"),  # повтор A-1
        ("A-2", DAY, "group-1", "2", "20"),  # перша придатна поява A-2
    )
    clean, rejected, duplicates = clean_records(raw)
    assert clean[["record_id", "card_index", "group"]].values.tolist() == [
        ["A-1", 1, "group-1"],
        ["A-2", 4, "group-1"],
    ]
    assert (len(rejected), duplicates) == (1, 1)


def test_group_summary_sorted_and_threshold_inclusive():
    """Групи за зростанням; y = T входить у відбір, пропуск - ні."""
    clean = pd.DataFrame(
        {
            "group": ["group-3", "group-1", "group-1"],
            "x": [1.0, 2.0, 3.0],
            "y": [24.0, None, 23.9],
        }
    )
    summary = group_summary(clean, threshold=24)
    assert summary["group"].tolist() == ["group-1", "group-3"]
    assert summary["above_count"].tolist() == [0, 1]
    assert summary["missing_y"].tolist() == [1, 0]


def test_control_example_from_section_6_2():
    """Приклад 6.2: x = [1, 2, 3], y = [10, None, 30], T = 30."""
    raw = raw_table(
        ("C-1", DAY, "group-1", "1", "10"),
        ("C-2", DAY, "group-1", "2", ""),
        ("C-3", DAY, "group-1", "3", "30"),
    )
    result = analyze(raw, variant=1, threshold=30)
    expected_group = {
        "group": "group-1",
        "rows": 3,
        "known_y": 2,
        "missing_y": 1,
        "mean_y": 20.0,
        "median_y": 20.0,
        "above_count": 1,  # y = 30 дорівнює порогу і входить у відбір
    }
    assert result.groups.to_dict("records") == [pytest.approx(expected_group)]
    summary = dict(result.summary)
    numpy_part = summary.pop("numpy_summary")
    assert numpy_part == pytest.approx({"mean_y": 20.0, "std_y": 10.0})
    insufficient = {"pairs": 2, "r": None, "status": "insufficient_data"}
    assert summary == {
        "variant": 1,
        "threshold": 30,
        "quality": {
            "raw_count": 3,
            "rejected_count": 0,
            "duplicate_count": 0,
            "clean_count": 3,
            "missing_y_count": 1,
        },
        "correlation": {
            "overall": insufficient,
            "by_group": {"group-1": insufficient},
        },
    }


def test_reversed_pairs_give_minus_one():
    """Пари x = [1, 2, 3] і y = [3, 2, 1]: r приблизно -1."""
    result = correlation(pd.Series([1, 2, 3]), pd.Series([3, 2, 1]))
    assert result == {"pairs": 3, "r": pytest.approx(-1.0), "status": "ok"}


def test_pairs_are_selected_by_one_mask():
    """Пара з одного рядка; окремий dropna зсунув би значення."""
    x = pd.Series([None, 1.0, 2.0, 3.0, 4.0])
    y = pd.Series([10.0, 1.0, 2.0, 3.0, None])
    result = correlation(x, y)
    assert result == {"pairs": 3, "r": pytest.approx(1.0), "status": "ok"}


@pytest.mark.parametrize(
    ("x", "y", "status"),
    [
        ([100, 100, 100], [4.8, 9.6, 14.4], "constant_input"),  # сталий x
        ([1, 2, 3], [7, 7, 7], "constant_input"),  # сталий y
        ([5, 5], [1, 2], "insufficient_data"),  # спершу кількість пар
        ([1, 2, 3], [1, None, None], "insufficient_data"),
    ],
)
def test_undefined_correlation_returns_status(x, y, status):
    """Невизначений коефіцієнт: статус і r = None замість нуля."""
    result = correlation(pd.Series(x, dtype=float), pd.Series(y, dtype=float))
    assert (result["r"], result["status"]) == (None, status)


def test_all_y_missing_gives_null_statistics():
    """Усі y пропущені: статистики null, insufficient_data."""
    raw = raw_table(
        ("A-1", DAY, "group-1", "1", ""),
        ("A-2", DAY, "group-1", "2", EM_DASH),
        ("A-3", DAY, "group-1", "3", ""),
    )
    result = analyze(raw, variant=7, threshold=24)
    assert result.summary["numpy_summary"] == {"mean_y": None, "std_y": None}
    overall = result.summary["correlation"]["overall"]
    assert overall == {"pairs": 0, "r": None, "status": "insufficient_data"}
    row = result.groups.iloc[0]
    assert (row["known_y"], row["missing_y"], row["above_count"]) == (0, 3, 0)
    assert row[["mean_y", "median_y"]].isna().all()


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([("", DAY, "group-1", "1", "1")], "придатних"),
        (
            [  # сума двох 1e308 переповнюється, середнє стає inf
                ("A-1", DAY, "group-1", "1", "1e308"),
                ("A-2", DAY, "group-1", "2", "1e308"),
            ],
            "NumPy",
        ),
    ],
)
def test_analysis_errors(rows, message):
    """Немає придатних рядків або середнє нескінченне: помилка."""
    with pytest.raises(AnalysisError, match=message):
        analyze(raw_table(*rows), variant=7, threshold=24)


def test_full_run_matches_control_values(run_07):
    """Повний запуск на variant_07: файли і контрольні значення 6.1."""
    names = sorted(path.name for path in run_07.iterdir())
    assert names == [
        "clean.csv",
        "group_summary.csv",
        "rejected.csv",
        "summary.json",
    ]
    summary = json.loads((run_07 / "summary.json").read_text(encoding="utf-8"))
    assert summary["quality"] == {
        "raw_count": 40,
        "rejected_count": 4,
        "duplicate_count": 2,
        "clean_count": 34,
        "missing_y_count": 2,
    }
    assert summary["numpy_summary"] == pytest.approx(
        {"mean_y": 19.8, "std_y": 11.0797}, abs=1e-4
    )
    by_group = summary["correlation"]["by_group"]
    assert summary["correlation"]["overall"]["pairs"] == 32
    assert by_group["group-4"] == {
        "pairs": 8,
        "r": None,
        "status": "constant_input",
    }
    groups = pd.read_csv(run_07 / "group_summary.csv")
    assert groups["group"].tolist() == [f"group-{n}" for n in range(1, 5)]
    assert groups["rows"].tolist() == [9, 9, 8, 8]
    assert groups["known_y"].tolist() == [8, 8, 8, 8]
    assert groups["mean_y"].tolist() == pytest.approx([18.0, 19.2, 20.4, 21.6])
    assert groups["above_count"].tolist() == [3, 3, 3, 4]  # 24 год входить


def test_output_csv_format(run_07):
    """CSV без індексу, дати YYYY-MM-DD, пропуск y - порожня комірка."""
    clean = pd.read_csv(run_07 / "clean.csv", dtype=str, keep_default_na=False)
    assert clean.columns.tolist() == list(COLUMNS)
    assert (
        clean["observed_at"].str.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}").all()
    )
    by_id = clean.set_index("record_id")
    first = by_id.loc["V07-001", ["source_file", "card_index"]].tolist()
    assert first == ["page_1.html", "1"]  # перша поява, а не повтор
    assert by_id.loc[["V07-033", "V07-034"], "y"].tolist() == ["", ""]
    rejected = pd.read_csv(
        run_07 / "rejected.csv", dtype=str, keep_default_na=False
    )
    fields = rejected["reason"].str.split().str[0].tolist()
    assert fields == ["record_id", "observed_at", "x", "y"]
    assert rejected["y"].tolist() == ["44,40", "45,60", "46,80", "помилка"]


def test_empty_rejected_has_header_and_empty_dir_is_used(tmp_path, capsys):
    """Порожній наявний каталог підходить, rejected.csv з заголовком."""
    pages = make_pages(tmp_path, page(card("A-1")), page(card("A-2")))
    output = tmp_path / "empty"
    output.mkdir()
    code, out, err = run(pages, output, capsys)
    assert (code, err) == (0, "")
    assert "Готово" in out
    header = ",".join([*COLUMNS, "reason"]) + "\n"
    assert (output / "rejected.csv").read_text(encoding="utf-8") == header


@pytest.mark.parametrize(
    ("page_1", "page_2", "message"),
    [
        (None, page(card()), "page_1.html: файл не знайдено"),
        (page(card()), None, "page_2.html: файл не знайдено"),
        (b"\xff\xfe<main>", page(card()), "UTF-8"),
        ("<p>Без даних</p>", page(card()), "main#measurements"),
        (page(card("")), page(card(" ")), "придатних"),
        (page(card(y="1e308")), page(card("A-2", y="1e308")), "NumPy"),
    ],
)
def test_input_error_exit_code_1_without_files(
    tmp_path, capsys, page_1, page_2, message
):
    """Помилка читання, структури чи обчислення: код 1, файлів немає."""
    output = tmp_path / "out"
    code, out, err = run(make_pages(tmp_path, page_1, page_2), output, capsys)
    assert (code, out) == (1, "")
    assert message in err
    assert "Traceback" not in err
    assert not output.exists()


def test_non_empty_output_dir_is_not_overwritten(tmp_path, capsys):
    """Непорожній каталог результатів: код 1, файл не змінено."""
    output = tmp_path / "run_07"
    output.mkdir()
    old = output / "summary.json"
    old.write_text("попередній результат", encoding="utf-8")
    code, out, err = run(DATA_DIR, output, capsys)
    assert (code, out) == (1, "")
    assert "непорожній" in err
    assert [path.name for path in output.iterdir()] == ["summary.json"]
    assert old.read_text(encoding="utf-8") == "попередній результат"


def test_write_error_reports_incomplete_result(tmp_path, capsys, monkeypatch):
    """Збій запису summary.json: код 1 і "результат неповний"."""

    def write_or_fail(path, text):
        if path.name == "summary.json":
            raise files.DataFileError(f"{path.name}: немає прав на запис")
        files.write_new_text(path, text)

    monkeypatch.setattr(main, "write_new_text", write_or_fail)
    output = tmp_path / "out"
    code, out, err = run(DATA_DIR, output, capsys)
    assert (code, out) == (1, "")
    assert "summary.json: немає прав на запис" in err
    assert "неповний" in err
    assert not (output / "summary.json").exists()


def test_nan_in_summary_is_not_written(tmp_path, capsys, monkeypatch):
    """allow_nan=False: NaN у summary - код 1 і жодного файлу."""
    real_analyze = main.analysis.analyze

    def analyze_with_nan(*args):
        result = real_analyze(*args)
        result.summary["numpy_summary"]["std_y"] = float("nan")
        return result

    monkeypatch.setattr(main.analysis, "analyze", analyze_with_nan)
    output = tmp_path / "out"
    code, out, err = run(DATA_DIR, output, capsys)
    assert (code, out) == (1, "")
    assert "JSON" in err
    assert not output.exists()


def test_write_new_text_never_overwrites(tmp_path):
    """Режим "x": наявний файл не перезаписується."""
    path = tmp_path / "summary.json"
    path.write_text("старе", encoding="utf-8")
    with pytest.raises(files.DataFileError, match="уже існує"):
        files.write_new_text(path, "нове")
    assert path.read_text(encoding="utf-8") == "старе"


@pytest.mark.parametrize("variant", [8, True, 7.0, "7"])
def test_variant_without_settings_exit_code_2(
    monkeypatch, capsys, tmp_path, variant
):
    """Номер без налаштувань або не int: код 2 до читання файлів."""
    monkeypatch.setattr(main, "VARIANT_NUMBER", variant)
    code, out, err = run(DATA_DIR, tmp_path / "out", capsys)
    assert (code, out) == (2, "")
    assert "VARIANT_NUMBER" in err


def test_missing_argument_exit_code_2(capsys):
    """--output-dir обов'язковий: argparse завершує з кодом 2."""
    with pytest.raises(SystemExit) as caught:
        main.main(["--input-dir", str(DATA_DIR)])
    assert caught.value.code == 2
    assert "--output-dir" in capsys.readouterr().err
