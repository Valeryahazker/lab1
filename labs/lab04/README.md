# ЛР №4. Клієнт NVD API і автоматизоване тестування

Студент: Савченко Андрій, група КБ-208.
Варіант 7 (номер у списку групи 22, варіантів 15: 22 - 15 = 7):
**високий вплив на доступність**.

Утиліта отримує запис про вразливість з NVD CVE API 2.0 або з локального
JSON-файлу, перевіряє структуру відповіді, вибирає оцінку CVSS v3.1 і
застосовує правило варіанта. Результат: один JSON-звіт у stdout.

## Встановлення

Потрібен Python 3.12 або новіший. З кореня репозиторію:

```bash
python3 -m venv .venv            # якщо середовища ще немає
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt  # requests, pytest, ruff та інші
```

## Запуск

Локальний режим, без мережі (синтетичний запис `CVE-2099-10001`):

```bash
python -m labs.lab04.main --cve CVE-2099-10001 --input labs/lab04/data/nvd_sample.json
```

Один ручний запит до NVD:

```bash
python -m labs.lab04.main --cve CVE-2021-44228
```

Ключ NVD необов'язковий. Якщо змінна середовища `NVD_API_KEY` непорожня,
ключ іде в заголовку `apiKey`, а не в URL. Ключ не зберігають у файлах
проєкту. Пакетні завантаження та циклічне опитування NVD не виконуються.

Коди завершення: `0` - звіт сформовано (зокрема `not_found` чи
`insufficient_data`), `1` - помилка запиту, читання файлу чи даних,
`2` - неправильні аргументи або номер варіанта. Пояснення помилок
виводяться у stderr.

## Правило варіанта 7

Аналізується лише CVSS v3.1 з `metrics.cvssMetricV31`: перший елемент з
`type = "Primary"`, а без нього перший елемент списку.

| Поріг T | Поле `cvssData` | Очікуване значення |
| --- | --- | --- |
| 7.0 | `availabilityImpact` | `HIGH` |

Стани перевіряються по черзі:

| Умова | `decision` |
| --- | --- |
| запис не знайдено | `not_found` |
| `vulnStatus` дорівнює `Rejected` | `rejected` |
| статусу немає, немає оцінки v3.1 або поля `availabilityImpact` | `insufficient_data` |
| `baseScore >= 7.0` і `availabilityImpact == "HIGH"` в одній оцінці | `review` |
| даних досить, але умова не виконується | `other` |

`other` та `insufficient_data` не означають, що вразливість безпечна, а
`review` означає лише відповідність навчальному правилу.

## Формат звіту

```json
{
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
    "expected": "HIGH"
  },
  "observed": "HIGH",
  "decision": "review"
}
```

Відсутні значення подаються як `null`.

## Тести і стиль коду

```bash
python -m pytest labs/lab04/tests -q
ruff check labs/lab04
ruff format --check labs/lab04
```

Тести не звертаються до мережі: автоматична фікстура в
`tests/conftest.py` забороняє справжні запити Requests і прибирає
`NVD_API_KEY`. Окремий тест: `python -m pytest <id тесту з виводу> -v`.

## Структура

```
labs/lab04/
├── main.py               аргументи, виклик функцій, повідомлення
├── api_client.py         заголовки та один GET-запит до NVD
├── analysis.py           перевірка відповіді і правило варіанта
├── data/
│   └── nvd_sample.json   синтетична відповідь для запуску без мережі
└── tests/
    ├── conftest.py       заборона мережі, спільні фікстури
    ├── test_analysis.py  правило, межа порога, помилки даних
    ├── test_api_client.py  запит, ключ, мережеві та HTTP-помилки
    └── test_main.py      CLI: коди завершення, stdout і stderr
```

Читання JSON-файлу використовує спільний `shared/files.py`.
