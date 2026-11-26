"""Клієнт NVD CVE API 2.0: заголовки та один GET-запит."""

import os

import requests

API_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
TIMEOUT = (3.05, 10)  # секунди: встановлення з'єднання, очікування даних


class FetchError(Exception):
    """Відповідь NVD не отримано або її не вдалося декодувати."""


def build_headers() -> dict[str, str]:
    """Заголовок Accept і apiKey, якщо NVD_API_KEY не порожній."""
    headers = {"Accept": "application/json"}
    key = os.getenv("NVD_API_KEY", "").strip()
    if key:
        headers["apiKey"] = key
    return headers


def fetch_response(cve_id: str) -> object:
    """Виконати один GET-запит до NVD і повернути декодований JSON.

    Ключ, заголовки, текст винятку Requests і тіло помилкової
    відповіді в повідомлення FetchError не потрапляють.
    """
    try:
        response = requests.get(
            API_URL,
            params={"cveId": cve_id},
            headers=build_headers(),
            timeout=TIMEOUT,
            allow_redirects=False,
        )
    except requests.exceptions.Timeout:
        raise FetchError("NVD не відповів за відведений час") from None
    except requests.exceptions.RequestException:
        raise FetchError("не вдалося з'єднатися з NVD") from None
    try:
        response.raise_for_status()
    except requests.exceptions.HTTPError:
        message = f"NVD повернув помилку HTTP {response.status_code}"
        raise FetchError(message) from None
    if response.status_code != 200:
        message = f"неочікуваний статус відповіді NVD: {response.status_code}"
        raise FetchError(message)
    try:
        return response.json()
    except requests.exceptions.JSONDecodeError:
        raise FetchError("відповідь NVD не є коректним JSON") from None
