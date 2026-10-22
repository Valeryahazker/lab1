# ЛР №2. Консольні утиліти для задач кібербезпеки

Студент: Савченко Андрій, група КБ-208.
Варіант 7 (номер у списку групи 22, варіантів 15: 22 - 15 = 7):
**Аналізатор журналів активності користувачів (User Activity Audit)**.

## Встановлення

Потрібен Python 3.9 або новіший. Утиліта використовує лише стандартну
бібліотеку, з `requirements.txt` ставиться тільки Ruff.

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1        # Windows PowerShell
source .venv/bin/activate         # Linux / macOS
pip install -r requirements.txt
```

Усі команди виконуються з кореня репозиторію.

## Структура

```
labs/lab02/
├── __init__.py
├── main.py                 команди demo та analyze
├── task1.py                класи User, Admin, Session, AuditLog,
│                           UserAccount і демонстрація ООП
├── task2.py                утиліта аналізу журналу активності
├── README.md
├── data/
│   └── data_v07/
│       └── user_activity.csv   вхідний журнал варіанта 7
└── reports/                звіти й журнали утиліти (створюється
                            під час запуску, у git не потрапляє)
```

## Вхідні дані

CSV із заголовком `Timestamp,UserID,Action,Resource,IP`:

```
Timestamp,UserID,Action,Resource,IP
2026-09-23 02:14:03,j_smith,READ,Confidential_HR_DB,10.0.0.42
2026-09-24 14:05:10,j_smith,GET,/api/v1/export,192.168.1.105
2026-09-27 03:45:12,m_taylor,READ,Finance_Server_NAS,192.168.1.110
```

- Роздільник визначається за першим рядком: `,`, `;`, табуляція або `|`.
- Назви колонок не залежать від регістру; підходять і поширені варіанти
  (`user_id`, `ip_address`, `url` тощо).
- Час: ISO 8601 (`2026-09-23 02:14:03`, `2026-09-23T02:14:03Z`) або
  `23.09.2026 02:14:03`. Час із журналу вважається місцевим часом
  компанії.

## Запуск

Демонстрація класів Завдання 1:

```bash
python -m labs.lab02.main demo
```

Аналіз журналу (Завдання 2):

```bash
python -m labs.lab02.main analyze --activity-log labs/lab02/data/data_v07/user_activity.csv --after-hours --out-report labs/lab02/reports/off_hours_audit.json --log-file labs/lab02/reports/activity_audit.log
```

Утиліту можна запускати й окремо: `python -m labs.lab02.task2 ...` з
тими самими параметрами. Довідка: `python -m labs.lab02.main analyze -h`.

## Параметри CLI

| Параметр | Обов'язковий | Опис |
| --- | --- | --- |
| `--activity-log PATH` | так | CSV-журнал дій користувачів |
| `--after-hours` | ні, прапорець | шукати дії вночі (22:00-06:00) і у вихідні |
| `--out-report PATH` | ні | JSON-звіт, типово `labs/lab02/reports/off_hours_audit.json` |
| `--log-file PATH` | ні | дублювати журнал у файл, разом із повідомленнями DEBUG |
| `--rate-limit N` | ні | поріг масових запитів за хвилину, типово 50 |
| `--critical-pattern REGEX` | ні | регулярний вираз для назв критичних ресурсів |

## Що шукає утиліта

1. **Позаробочий час**: дії з 22:00 до 06:00 або в суботу й неділю.
   Події групуються за користувачем, ресурсом і добою, що починається
   о 06:00 (ніч не розривається північчю). Критичний ресурс дає тривогу
   рівня ALERT, звичайний - WARNING.
2. **Масові запити**: понад N запитів одного користувача до одного
   критичного ресурсу за будь-які 60 секунд (ковзне вікно).
3. **Критичні ресурси**: назва містить `confidential`, `secret`,
   `finance`, `payroll`, `salary`, `export`, `backup`, `admin`,
   `database` або `credential` (без урахування регістру).

Дії групуються за користувачами через `collections.defaultdict`,
найактивніших показує `collections.Counter`.

## Результати

- Консоль: повідомлення `[INFO]`, `[WARNING]`, `[ALERT]` і розділи звіту.
- JSON-звіт: `parameters`, `summary`, `off_hours_alerts`,
  `mass_request_alerts`, `users` (статистика по кожному) і
  `suspicious_events` (усі підозрілі події з позначками).
- Файл журналу (`--log-file`): ті самі повідомлення з часом і DEBUG.

## Поведінка при помилках

| Ситуація | Реакція | Код виходу |
| --- | --- | --- |
| файлу немає або це папка | `error: argument --activity-log: file not found` | 2 |
| `--rate-limit` не число або не більше 0 | помилка argparse | 2 |
| некоректний `--critical-pattern` | `error: ... invalid regex` | 2 |
| немає потрібної колонки, порожній файл, не UTF-8 | `[ERROR] Invalid activity log ...` | 1 |
| немає прав на читання файлу | `[ERROR] Cannot read ...` | 1 |
| у файлі немає жодного коректного рядка | `[ERROR] No valid records ...` | 1 |
| звіт не вдалося записати | `[ERROR] Cannot write report ...` | 1 |
| рядок із неправильним часом або без UserID | `[WARNING] Line N skipped`, рядок пропускається | 0 |
| некоректна IP-адреса | `[WARNING] Line N: invalid IP address`, подія лишається | 0 |

Код 0 означає, що аналіз виконано (тривоги можуть бути).
