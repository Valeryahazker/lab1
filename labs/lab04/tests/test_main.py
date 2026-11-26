"""Тести командного інтерфейсу: коди завершення, stdout і stderr."""

import json
from unittest.mock import Mock

import pytest

from labs.lab04 import api_client, main

CVE = "CVE-2099-10001"


def run(argv, capsys):
    """Викликати main() і повернути код завершення, stdout і stderr."""
    code = main.main(argv)
    out, err = capsys.readouterr()
    return code, out, err


def replace_fetch(monkeypatch, **behaviour):
    """Підмінити функцію отримання даних, яку викликає main."""
    fetch = Mock(**behaviour)
    monkeypatch.setattr(main.api_client, "fetch_response", fetch)
    return fetch


def test_local_run_without_network(
    monkeypatch, capsys, sample_path, sample_report
):
    """--input: JSON-звіт у stdout, мережевий клієнт не викликано."""
    fetch = replace_fetch(monkeypatch, side_effect=AssertionError)
    code, out, err = run(["--cve", CVE, "--input", str(sample_path)], capsys)
    assert code == 0
    assert err == ""
    assert json.loads(out) == sample_report
    fetch.assert_not_called()


def test_online_run_uses_client(monkeypatch, capsys, payload):
    """Без --input дані бере клієнт NVD для запитаного CVE."""
    fetch = replace_fetch(monkeypatch, return_value=payload)
    code, out, err = run(["--cve", CVE], capsys)
    assert (code, err) == (0, "")
    assert json.loads(out)["decision"] == "review"
    fetch.assert_called_once_with(CVE)


def test_not_found_is_success(monkeypatch, capsys):
    """Порожній результат пошуку - звіт not_found і код 0."""
    replace_fetch(monkeypatch, return_value={"vulnerabilities": []})
    code, out, _ = run(["--cve", CVE], capsys)
    assert code == 0
    assert json.loads(out)["decision"] == "not_found"


def test_fetch_error_exit_code_1(monkeypatch, capsys):
    """Помилка отримання: повідомлення в stderr, stdout порожній."""
    error = api_client.FetchError("NVD повернув помилку HTTP 503")
    replace_fetch(monkeypatch, side_effect=error)
    code, out, err = run(["--cve", CVE], capsys)
    assert (code, out) == (1, "")
    assert "HTTP 503" in err


@pytest.mark.parametrize(
    ("content", "message"),
    [("{", "некоректний JSON"), (None, "файл не знайдено")],
)
def test_bad_input_file_exit_code_1(tmp_path, capsys, content, message):
    """Некоректний JSON чи відсутній файл: код 1 без трасування."""
    path = tmp_path / "response.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    code, out, err = run(["--cve", CVE, "--input", str(path)], capsys)
    assert (code, out) == (1, "")
    assert message in err
    assert "Traceback" not in err


def test_invalid_data_exit_code_1(tmp_path, capsys, payload):
    """Рядок "9.8" замість числа в baseScore - помилка даних, код 1."""
    cve = payload["vulnerabilities"][0]["cve"]
    cve["metrics"]["cvssMetricV31"][0]["cvssData"]["baseScore"] = "9.8"
    path = tmp_path / "response.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    code, out, err = run(["--cve", CVE, "--input", str(path)], capsys)
    assert (code, out) == (1, "")
    assert "baseScore" in err


def test_valid_format_but_other_cve_exit_code_1(capsys, sample_path):
    """CVE-0000-0000 проходить шаблон, але відповідь про інший CVE."""
    argv = ["--cve", "CVE-0000-0000", "--input", str(sample_path)]
    code, out, err = run(argv, capsys)
    assert (code, out) == (1, "")
    assert "CVE-0000-0000" in err


@pytest.mark.parametrize(
    "cve",
    [
        "cve-2099-10001",
        "CVE-99-10001",
        "CVE-2099-100",
        "CVE-2099-10001 ",
        "CVE-2099-10001\n",
        "XCVE-2099-10001",
        "CVE-\u0662\u0660\u0669\u0669-10001",  # цифри не з ASCII
    ],
)
def test_bad_cve_exit_code_2(capsys, cve):
    """Неповний збіг із CVE-[0-9]{4}-[0-9]{4,}: argparse дає код 2."""
    with pytest.raises(SystemExit) as caught:
        main.main(["--cve", cve])
    assert caught.value.code == 2
    assert "--cve" in capsys.readouterr().err


def test_missing_cve_exit_code_2(capsys, sample_path):
    """--cve обов'язковий навіть разом з --input."""
    with pytest.raises(SystemExit) as caught:
        main.main(["--input", str(sample_path)])
    assert caught.value.code == 2
    assert "--cve" in capsys.readouterr().err


@pytest.mark.parametrize("variant", [0, 16, True, 7.0, "7"])
def test_bad_variant_exit_code_2(monkeypatch, capsys, sample_path, variant):
    """Номер варіанта поза 1-15 або не int: код 2 до початку роботи."""
    monkeypatch.setattr(main, "VARIANT_NUMBER", variant)
    code, out, err = run(["--cve", CVE, "--input", str(sample_path)], capsys)
    assert (code, out) == (2, "")
    assert "VARIANT_NUMBER" in err


def test_variant_comes_from_student(monkeypatch, capsys, sample_path):
    """Інший номер варіанта змінює правило: для 8 стан other."""
    monkeypatch.setattr(main, "VARIANT_NUMBER", 8)
    code, out, _ = run(["--cve", CVE, "--input", str(sample_path)], capsys)
    report = json.loads(out)
    assert (code, report["variant"], report["decision"]) == (0, 8, "other")
