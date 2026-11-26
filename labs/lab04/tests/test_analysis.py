"""Тести перевірки відповіді NVD і правила варіанта 7."""

import copy
import math

import pytest

from labs.lab04.analysis import build_report, extract_record

CVE = "CVE-2099-10001"
DESCRIPTION = "Synthetic vulnerability for offline API testing."
MISSING = object()  # позначка: поле треба видалити
SCORE_KEYS = ("cvss_version", "score", "score_source", "vector", "observed")


def analyze(payload, variant=7):
    """Пройти обидва кроки аналізу для запитаного CVE."""
    return build_report(extract_record(payload, CVE), CVE, variant)


def change(payload, part, key, value):
    """Змінити поле частини відповіді; MISSING видаляє поле."""
    cve = payload["vulnerabilities"][0]["cve"]
    metric = cve["metrics"]["cvssMetricV31"][0]
    parts = {
        "cve": cve,
        "metrics": cve["metrics"],
        "metric": metric,
        "cvss": metric["cvssData"],
    }
    if value is MISSING:
        del parts[part][key]
    else:
        parts[part][key] = value


def metric(kind, score, impact, source):
    """Елемент cvssMetricV31 лише з полями, потрібними правилу."""
    return {
        "source": source,
        "type": kind,
        "cvssData": {"baseScore": score, "availabilityImpact": impact},
    }


def test_sample_report(payload, sample_report):
    """Синтетична відповідь дає повний звіт зі станом review."""
    assert analyze(payload) == sample_report


def test_methodology_example_for_variant_1(payload, sample_report):
    """Звіт варіанта 1 збігається з прикладом із методички."""
    expected = sample_report | {
        "variant": 1,
        "rule": {
            "threshold": 7.0,
            "field": "attackVector",
            "expected": "NETWORK",
        },
        "observed": "NETWORK",
    }
    assert analyze(payload, variant=1) == expected


@pytest.mark.parametrize(
    ("variant", "decision"),
    [(1, "review"), (7, "review"), (8, "other"), (15, "other")],
)
def test_sample_decision_by_variant(payload, variant, decision):
    """Синтетичний файл: review для варіантів 1-7, other для 8-15."""
    assert analyze(payload, variant)["decision"] == decision


@pytest.mark.parametrize(
    ("score", "impact", "decision"),
    [
        (6.9, "HIGH", "other"),  # нижче порога
        (7.0, "HIGH", "review"),  # рівно на порозі
        (7.1, "HIGH", "review"),  # вище порога
        (0, "HIGH", "other"),  # нижня межа шкали, ціле число
        (10, "HIGH", "review"),  # верхня межа шкали
        (9.8, "LOW", "other"),  # висока оцінка, інша ознака
        (9.8, "NONE", "other"),
    ],
)
def test_threshold_and_field(payload, score, impact, decision):
    """Поріг 7.0 включно і availabilityImpact HIGH в одній оцінці."""
    change(payload, "cvss", "baseScore", score)
    change(payload, "cvss", "availabilityImpact", impact)
    report = analyze(payload)
    assert report["decision"] == decision
    assert report["score"] == score
    assert report["observed"] == impact


def test_not_found():
    """Запису немає: заповнені лише cve_id, variant, rule."""
    assert analyze({"vulnerabilities": []}) == {
        "cve_id": CVE,
        "variant": 7,
        "description": None,
        "vuln_status": None,
        "cvss_version": None,
        "score": None,
        "score_source": None,
        "vector": None,
        "rule": {
            "threshold": 7.0,
            "field": "availabilityImpact",
            "expected": "HIGH",
        },
        "observed": None,
        "decision": "not_found",
    }


@pytest.mark.parametrize(
    ("status", "decision", "vuln_status"),
    [
        ("Rejected", "rejected", "Rejected"),
        (MISSING, "insufficient_data", None),
    ],
)
def test_status_stops_score_analysis(payload, status, decision, vuln_status):
    """Rejected чи відсутній статус: висока оцінка не враховується."""
    change(payload, "cve", "vulnStatus", status)
    report = analyze(payload)
    assert report["decision"] == decision
    assert report["vuln_status"] == vuln_status
    assert report["description"] == DESCRIPTION
    assert all(report[key] is None for key in SCORE_KEYS)


@pytest.mark.parametrize(
    ("status", "decision"),
    [("Rejected", "rejected"), (MISSING, "insufficient_data")],
)
def test_status_ignores_broken_metrics(payload, status, decision):
    """Без аналізу оцінок навіть некоректні metrics не дають помилки."""
    change(payload, "cve", "vulnStatus", status)
    change(payload, "cve", "metrics", None)
    assert analyze(payload)["decision"] == decision


@pytest.mark.parametrize(
    ("part", "key", "value"),
    [
        ("cve", "metrics", MISSING),
        ("metrics", "cvssMetricV31", MISSING),
        ("metrics", "cvssMetricV31", []),
        ("cve", "metrics", {"cvssMetricV40": [{"type": "Primary"}]}),
    ],
)
def test_no_cvss_v31_is_insufficient_data(payload, part, key, value):
    """Немає оцінки v3.1 (інші версії не рахуються): брак даних."""
    change(payload, part, key, value)
    report = analyze(payload)
    assert report["decision"] == "insufficient_data"
    assert report["score"] is None


def test_missing_variant_field_is_insufficient_data(payload):
    """Відсутній availabilityImpact: брак даних, оцінка у звіті є."""
    change(payload, "cvss", "availabilityImpact", MISSING)
    report = analyze(payload)
    assert report["decision"] == "insufficient_data"
    assert report["score"] == 9.8
    assert report["observed"] is None


@pytest.mark.parametrize(
    ("part", "key", "value"),
    [
        ("cve", "id", "CVE-2099-10002"),
        ("cve", "vulnStatus", ""),
        ("cve", "descriptions", "опис"),
        ("cve", "descriptions", [{"lang": "en"}]),
        ("cve", "metrics", None),
        ("metrics", "cvssMetricV31", None),
        ("metric", "cvssData", MISSING),
        ("metric", "source", ""),
        ("cvss", "version", "3.0"),
        ("cvss", "vectorString", 42),
        ("cvss", "baseScore", MISSING),
        ("cvss", "baseScore", "9.8"),
        ("cvss", "baseScore", True),
        ("cvss", "baseScore", None),
        ("cvss", "baseScore", -0.1),
        ("cvss", "baseScore", 10.1),
        ("cvss", "baseScore", math.nan),
        ("cvss", "baseScore", math.inf),
        ("cvss", "availabilityImpact", None),
        ("cvss", "availabilityImpact", "high"),
        ("cvss", "availabilityImpact", "CRITICAL"),
        ("cvss", "availabilityImpact", 3),
    ],
)
def test_invalid_field_raises_value_error(payload, part, key, value):
    """Наявне поле неправильного типу чи значення - помилка даних."""
    change(payload, part, key, value)
    with pytest.raises(ValueError):
        analyze(payload)


@pytest.mark.parametrize(
    "bad_payload",
    [
        [],
        {},
        {"vulnerabilities": None},
        {"vulnerabilities": [{}, {}]},
        {"vulnerabilities": ["cve"]},
        {"vulnerabilities": [{"cve": CVE}]},
    ],
)
def test_invalid_structure_raises_value_error(bad_payload):
    """Обгортка відповіді не за контрактом - ValueError."""
    with pytest.raises(ValueError):
        extract_record(bad_payload, CVE)


def test_non_object_score_element_raises_value_error(payload):
    """Усі елементи cvssMetricV31 мають бути об'єктами."""
    cve = payload["vulnerabilities"][0]["cve"]
    cve["metrics"]["cvssMetricV31"].append("оцінка")
    with pytest.raises(ValueError):
        analyze(payload)


def test_primary_has_priority_over_earlier_secondary(payload):
    """Перша Primary важливіша за Secondary, що стоїть раніше."""
    cve = payload["vulnerabilities"][0]["cve"]
    cve["metrics"]["cvssMetricV31"] = [
        metric("Secondary", 9.9, "LOW", "first@example.invalid"),
        metric("Primary", 7.5, "HIGH", "nvd@nist.gov"),
    ]
    report = analyze(payload)
    assert report["score"] == 7.5
    assert report["score_source"] == "nvd@nist.gov"
    assert report["decision"] == "review"


def test_first_score_without_primary(payload):
    """Без Primary береться перший елемент списку."""
    cve = payload["vulnerabilities"][0]["cve"]
    cve["metrics"]["cvssMetricV31"] = [
        metric("Secondary", 6.5, "HIGH", "first@example.invalid"),
        metric("Secondary", 9.0, "HIGH", "second@example.invalid"),
    ]
    report = analyze(payload)
    assert report["score"] == 6.5
    assert report["score_source"] == "first@example.invalid"
    assert report["decision"] == "other"


def test_missing_optional_score_fields_are_null(payload):
    """Відсутні version, vectorString і source дають null у звіті."""
    change(payload, "cvss", "version", MISSING)
    change(payload, "cvss", "vectorString", MISSING)
    change(payload, "metric", "source", MISSING)
    report = analyze(payload)
    assert report["cvss_version"] is None
    assert report["vector"] is None
    assert report["score_source"] is None
    assert report["decision"] == "review"


@pytest.mark.parametrize(
    ("descriptions", "expected"),
    [
        (MISSING, None),
        ([{"lang": "es", "value": "Descripción"}], None),
        (
            [
                {"lang": "es", "value": "Descripción"},
                {"lang": "en", "value": "   "},
                {"lang": "en", "value": "Second English text"},
            ],
            "Second English text",
        ),
    ],
)
def test_english_description(payload, descriptions, expected):
    """Береться перший непорожній опис англійською або None."""
    change(payload, "cve", "descriptions", descriptions)
    assert analyze(payload)["description"] == expected


def test_payload_is_not_modified(payload):
    """Аналіз не змінює отриману відповідь."""
    before = copy.deepcopy(payload)
    analyze(payload)
    assert payload == before


@pytest.mark.parametrize("variant", [0, 16, True, 7.0, "7"])
def test_bad_variant_raises_value_error(variant):
    """Варіант має бути цілим числом від 1 до 15, але не bool."""
    with pytest.raises(ValueError):
        build_report(None, CVE, variant)
