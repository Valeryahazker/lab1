"""Тести HTTP-клієнта NVD: підміна requests.get, справжній клієнт."""

from unittest.mock import Mock

import pytest
import requests

from labs.lab04 import api_client

CVE = "CVE-2099-10001"
EMPTY = {"startIndex": 0, "totalResults": 0, "vulnerabilities": []}


def fake_response(status_code=200, payload=None):
    """Двійник відповіді Requests зі статусом і JSON-тілом."""
    response = Mock(spec=requests.Response)
    response.status_code = status_code
    response.headers = {"Content-Type": "application/json; charset=utf-8"}
    response.json.return_value = payload
    return response


def replace_get(monkeypatch, response=None, error=None):
    """Підмінити requests.get там, де його шукає api_client."""
    fake_get = Mock(return_value=response, side_effect=error)
    monkeypatch.setattr(api_client.requests, "get", fake_get)
    return fake_get


def test_fetch_uses_expected_request(monkeypatch):
    """Один GET з cveId, Accept, таймаутом і без перенаправлень."""
    response = fake_response(payload=EMPTY)
    fake_get = replace_get(monkeypatch, response)

    assert api_client.fetch_response(CVE) == EMPTY
    fake_get.assert_called_once_with(
        "https://services.nvd.nist.gov/rest/json/cves/2.0",
        params={"cveId": CVE},
        headers={"Accept": "application/json"},
        timeout=(3.05, 10),
        allow_redirects=False,
    )
    response.raise_for_status.assert_called_once_with()


def test_api_key_goes_only_to_header(monkeypatch):
    """Вигаданий ключ потрапляє в заголовок apiKey, але не в URL."""
    monkeypatch.setenv("NVD_API_KEY", "  test-key-123  ")
    fake_get = replace_get(monkeypatch, fake_response(payload=EMPTY))

    api_client.fetch_response(CVE)
    url = fake_get.call_args.args[0]
    kwargs = fake_get.call_args.kwargs
    assert kwargs["headers"] == {
        "Accept": "application/json",
        "apiKey": "test-key-123",
    }
    assert kwargs["params"] == {"cveId": CVE}
    assert "test-key-123" not in url


@pytest.mark.parametrize("key", [None, "", "   "])
def test_headers_without_key(monkeypatch, key):
    """Відсутній, порожній чи пробільний ключ: запит без apiKey."""
    if key is not None:
        monkeypatch.setenv("NVD_API_KEY", key)
    assert api_client.build_headers() == {"Accept": "application/json"}


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (requests.exceptions.ConnectTimeout("секрет"), "за відведений час"),
        (requests.exceptions.ReadTimeout("секрет"), "за відведений час"),
        (requests.exceptions.ConnectionError("секрет"), "з'єднатися"),
    ],
)
def test_network_errors(monkeypatch, error, message):
    """Таймаут і збій з'єднання: власне повідомлення без деталей."""
    replace_get(monkeypatch, error=error)
    with pytest.raises(api_client.FetchError) as caught:
        api_client.fetch_response(CVE)
    assert message in str(caught.value)
    assert "секрет" not in str(caught.value)


@pytest.mark.parametrize("status", [404, 429, 500, 503])
def test_http_errors(monkeypatch, status):
    """HTTP-помилка: лише код статусу, тіло відповіді не читається."""
    response = fake_response(status_code=status)
    response.raise_for_status.side_effect = requests.exceptions.HTTPError(
        f"{status} Error", response=response
    )
    replace_get(monkeypatch, response)
    with pytest.raises(api_client.FetchError, match=f"HTTP {status}"):
        api_client.fetch_response(CVE)
    response.json.assert_not_called()


@pytest.mark.parametrize("status", [204, 301])
def test_unexpected_status(monkeypatch, status):
    """Статус без помилки, але не 200, теж непридатний."""
    replace_get(monkeypatch, fake_response(status_code=status))
    with pytest.raises(api_client.FetchError, match=str(status)):
        api_client.fetch_response(CVE)


def test_invalid_json(monkeypatch):
    """Тіло з кодом 200, яке не декодується як JSON."""
    response = fake_response()
    response.json.side_effect = requests.exceptions.JSONDecodeError(
        "Invalid JSON", "{", 1
    )
    replace_get(monkeypatch, response)
    with pytest.raises(api_client.FetchError, match="JSON"):
        api_client.fetch_response(CVE)


def test_real_network_is_blocked():
    """Автоматична фікстура не пускає Requests у справжню мережу."""
    with pytest.raises(AttributeError):
        requests.get("https://example.invalid", timeout=1)
