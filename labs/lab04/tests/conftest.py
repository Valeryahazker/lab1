"""Спільні фікстури тестів ЛР №4: ізоляція від мережі і дані."""

from pathlib import Path

import pytest

from shared.files import read_json

SAMPLE_PATH = Path(__file__).resolve().parents[1] / "data" / "nvd_sample.json"


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch):
    """Заборонити справжні запити Requests і прибрати ключ NVD."""
    monkeypatch.delenv("NVD_API_KEY", raising=False)
    monkeypatch.delattr("requests.sessions.Session.request")


@pytest.fixture
def sample_path() -> Path:
    """Шлях до синтетичної відповіді nvd_sample.json."""
    return SAMPLE_PATH


@pytest.fixture
def payload() -> dict:
    """Нова копія синтетичної відповіді для кожного тесту."""
    return read_json(SAMPLE_PATH)


@pytest.fixture
def sample_report() -> dict:
    """Очікуваний звіт варіанта 7 для синтетичної відповіді."""
    return {
        "cve_id": "CVE-2099-10001",
        "variant": 7,
        "description": "Synthetic vulnerability for offline API testing.",
        "vuln_status": "Analyzed",
        "cvss_version": "3.1",
        "score": 9.8,
        "score_source": "nvd@nist.gov",
        "vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
        "rule": {
            "threshold": 7.0,
            "field": "availabilityImpact",
            "expected": "HIGH",
        },
        "observed": "HIGH",
        "decision": "review",
    }
