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
python -m labs.lab02.main analyze --activity-log labs/lab02/data/data_v07/user_activity.csv --after-hours
```

Команди запускаються з кореня репозиторію: так Python бачить пакети
`labs` і `shared` без правки `sys.path`. Подробиці про ЛР №2 у
`labs/lab02/README.md`.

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
labs/lab01/              ЛР №1: паролі, контроль доступу, хешування
labs/lab01/data/         users.csv і log.json (створюються під час
                         запуску, у git не потрапляють)
labs/lab02/              ЛР №2: ООП-модель користувача та утиліта
                         аудиту активності (варіант 7)
labs/lab02/data/         вхідні дані з lab2_data.zip
labs/lab02/reports/      звіти утиліти (у git не потрапляють)
```
