# cybersecurity-python-labs

Лабораторні роботи з Python на тематику кібербезпеки.
Студент: Савченко Андрій, група КБ-208, варіант 7.

## Запуск

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1       # Windows PowerShell
source .venv/bin/activate        # Linux / macOS
pip install -r requirements.txt

python -m labs.lab01.main        # усі завдання ЛР №1
python -m labs.lab02.main demo   # ЛР №2, Завдання 1
python -m labs.lab02.main analyze --activity-log labs/lab02/data/data_v07/activity.csv --after-hours
python -m labs.lab03.seed        # ЛР №3: база і початкові дані
uvicorn labs.lab03.main:app --reload --host 127.0.0.1 --port 8000
python -m labs.lab04.main --cve CVE-2099-10001 --input labs/lab04/data/nvd_sample.json
python -m pytest labs/lab04/tests -q   # тести ЛР №4
python -m labs.lab05.main --input-dir labs/lab05/data/variant_07 --output-dir labs/lab05/results/run_07
python -m pytest labs/lab05/tests -q   # тести ЛР №5
```

Команди запускаються з кореня репозиторію: так Python бачить пакети
`labs` і `shared` без правки `sys.path`. Для ЛР №3 потрібен Python 3.10
або новіший, для ЛР №4 і №5 - 3.12 або новіший. Подробиці в README
кожної роботи (`labs/lab02/README.md` ... `labs/lab05/README.md`).

## Перевірка стилю (Ruff)

```bash
ruff check .           # лінтер
ruff check --fix .     # автовиправлення
ruff format .          # форматування
```

Налаштування лінтера в `ruff.toml` (PEP-8: 79 символів у рядку,
72 для docstring і коментарів, складність функцій не більше 10).

## Структура

```
shared/student.py        дані студента (ПІБ, група, варіант 1-15)
shared/files.py          безпечне читання текстових і JSON-файлів,
                         запис без перезапису наявних
labs/lab01/              ЛР №1: паролі, контроль доступу, хешування
labs/lab01/data/         users.csv і log.json (створюються під час
                         запуску, у git не потрапляють)
labs/lab02/              ЛР №2: ООП-модель користувача та утиліта
                         аудиту активності (варіант 7)
labs/lab02/data/         вхідні дані з lab2_data.zip
labs/lab02/reports/      звіти утиліти (у git не потрапляють)
labs/lab03/              ЛР №3: Web API на FastAPI і SQLite
labs/lab03/data/         seed.json (у git) і lab3.sqlite3 (не в git)
labs/lab04/              ЛР №4: клієнт NVD API, аналіз CVSS v3.1
                         і тести pytest
labs/lab04/data/         синтетична відповідь NVD для запуску без мережі
labs/lab05/              ЛР №5: парсинг HTML, pandas, NumPy, SciPy
labs/lab05/data/         HTML-сторінки варіанта 7 з lab5_data.zip
labs/lab05/results/      результати запусків (один комплект у git)
```
