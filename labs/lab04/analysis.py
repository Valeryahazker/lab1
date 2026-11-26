"""Перевірка відповіді NVD і правило варіанта.

Функції працюють лише з аргументами: не читають файлів і змінних
середовища, не звертаються до мережі, нічого не друкують і не
змінюють отриману відповідь. Порушення контракту дає ValueError.
"""

from typing import Any

# Допустимі значення полів cvssData (таблиця розділу 2.2).
ALLOWED = {
    "attackVector": ("NETWORK", "ADJACENT_NETWORK", "LOCAL", "PHYSICAL"),
    "attackComplexity": ("LOW", "HIGH"),
    "privilegesRequired": ("NONE", "LOW", "HIGH"),
    "userInteraction": ("NONE", "REQUIRED"),
    "scope": ("UNCHANGED", "CHANGED"),
    "confidentialityImpact": ("NONE", "LOW", "HIGH"),
    "integrityImpact": ("NONE", "LOW", "HIGH"),
    "availabilityImpact": ("NONE", "LOW", "HIGH"),
}

# Варіант: поріг T, поле cvssData і очікуване значення (розділ 4).
RULES = {
    1: (7.0, "attackVector", "NETWORK"),
    2: (8.0, "attackComplexity", "LOW"),
    3: (7.0, "privilegesRequired", "NONE"),
    4: (8.0, "userInteraction", "NONE"),
    5: (7.0, "confidentialityImpact", "HIGH"),
    6: (7.0, "integrityImpact", "HIGH"),
    7: (7.0, "availabilityImpact", "HIGH"),
    8: (9.0, "scope", "CHANGED"),
    9: (5.0, "attackVector", "LOCAL"),
    10: (6.0, "privilegesRequired", "LOW"),
    11: (6.0, "userInteraction", "REQUIRED"),
    12: (6.0, "confidentialityImpact", "LOW"),
    13: (6.0, "integrityImpact", "LOW"),
    14: (6.0, "availabilityImpact", "LOW"),
    15: (8.0, "attackComplexity", "HIGH"),
}

TYPE_NAMES = {str: "непорожнім рядком", list: "списком", dict: "об'єктом"}


def is_valid_variant(value: object) -> bool:
    """Номер варіанта: ціле число від 1 до 15, але не bool."""
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and value in RULES
    )


def extract_record(payload: object, cve_id: str) -> dict | None:
    """Перевірити відповідь NVD і повернути внутрішній запис.

    None означає, що запису немає. Інакше словник:
    vuln_status, description - рядок або None;
    cvss - None (оцінки v3.1 немає або статус Rejected чи відсутній)
    або словник score, version, source, vector і metrics, де
    metrics - наявні поля cvssData з таблиці ALLOWED.
    """
    _require(isinstance(payload, dict), "відповідь має бути об'єктом")
    items = payload.get("vulnerabilities")
    _require(
        isinstance(items, list) and len(items) <= 1,
        "vulnerabilities має бути списком з 0 або 1 елемента",
    )
    if not items:
        return None
    cve = items[0].get("cve") if isinstance(items[0], dict) else None
    _require(isinstance(cve, dict), "елемент vulnerabilities без об'єкта cve")
    _require(cve.get("id") == cve_id, f"відповідь не стосується {cve_id}")
    status = _optional(cve, "vulnStatus", str)
    analyzed = status not in (None, "Rejected")
    return {
        "vuln_status": status,
        "description": _english_description(cve),
        "cvss": _chosen_cvss(cve) if analyzed else None,
    }


def build_report(record: dict | None, cve_id: str, variant: int) -> dict:
    """Застосувати правило варіанта і повернути словник звіту.

    Стани в порядку перевірки: not_found, rejected,
    insufficient_data, review, other. Відсутнє поле варіанта
    означає брак даних, null чи недопустиме значення - помилку.
    """
    _require(is_valid_variant(variant), "варіант має бути від 1 до 15")
    threshold, field, expected = RULES[variant]
    report = {
        "cve_id": cve_id,
        "variant": variant,
        "description": None,
        "vuln_status": None,
        "cvss_version": None,
        "score": None,
        "score_source": None,
        "vector": None,
        "rule": {"threshold": threshold, "field": field, "expected": expected},
        "observed": None,
        "decision": "not_found",
    }
    if record is None:
        return report
    status, cvss = record["vuln_status"], record["cvss"]
    report["description"] = record["description"]
    report["vuln_status"] = status
    if status == "Rejected":
        report["decision"] = "rejected"
        return report
    if cvss is not None:
        report["cvss_version"] = cvss["version"]
        report["score"] = cvss["score"]
        report["score_source"] = cvss["source"]
        report["vector"] = cvss["vector"]
    if status is None or cvss is None or field not in cvss["metrics"]:
        report["decision"] = "insufficient_data"
        return report
    observed = cvss["metrics"][field]
    allowed = ALLOWED[field]
    _require(observed in allowed, f"{field} має бути: {', '.join(allowed)}")
    report["observed"] = observed
    matches = cvss["score"] >= threshold and observed == expected
    report["decision"] = "review" if matches else "other"
    return report


def _require(condition: bool, message: str) -> None:
    """Підняти ValueError, якщо умову контракту порушено."""
    if not condition:
        raise ValueError(message)


def _optional(data: dict, key: str, kind: type) -> Any:
    """Необов'язкове поле: None, якщо його немає.

    Наявне поле має бути типу kind, а рядок ще й непорожнім.
    """
    if key not in data:
        return None
    value = data[key]
    valid = isinstance(value, kind) and (kind is not str or value.strip())
    _require(bool(valid), f"{key} має бути {TYPE_NAMES[kind]}")
    return value


def _english_description(cve: dict) -> str | None:
    """Перший непорожній опис англійською або None."""
    descriptions = _optional(cve, "descriptions", list) or []
    for item in descriptions:
        _require(
            isinstance(item, dict)
            and isinstance(item.get("lang"), str)
            and isinstance(item.get("value"), str),
            "descriptions має містити об'єкти з рядками lang і value",
        )
    for item in descriptions:
        if item["lang"] == "en" and item["value"].strip():
            return item["value"]
    return None


def _chosen_cvss(cve: dict) -> dict | None:
    """Вибрана оцінка CVSS v3.1 або None, якщо оцінки немає.

    Береться перший елемент з type="Primary", а без нього перший
    елемент списку. Інші оцінки не аналізуються.
    """
    metrics = _optional(cve, "metrics", dict) or {}
    scores = _optional(metrics, "cvssMetricV31", list)
    if not scores:
        return None
    _require(
        all(isinstance(item, dict) for item in scores),
        "елементи cvssMetricV31 мають бути об'єктами",
    )
    chosen = next(
        (item for item in scores if item.get("type") == "Primary"),
        scores[0],
    )
    data = chosen.get("cvssData")
    _require(isinstance(data, dict), "cvssData має бути об'єктом")
    version = _optional(data, "version", str)
    _require(version in (None, "3.1"), "version має дорівнювати 3.1")
    return {
        "score": _base_score(data.get("baseScore")),
        "version": version,
        "source": _optional(chosen, "source", str),
        "vector": _optional(data, "vectorString", str),
        "metrics": {key: data[key] for key in ALLOWED if key in data},
    }


def _base_score(value: object) -> float:
    """Перевірити baseScore: скінченне число від 0 до 10, не bool."""
    number = isinstance(value, (int, float)) and not isinstance(value, bool)
    # NaN не проходить жодного порівняння, inf виходить за межі.
    _require(number and 0 <= value <= 10, "baseScore має бути від 0 до 10")
    return value
