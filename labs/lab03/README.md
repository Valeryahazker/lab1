# ЛР №3. Web API на FastAPI і SQLite

Студент: Савченко Андрій, група КБ-208.
Варіант 7 (номер у списку групи 22, варіантів 15: 22 - 15 = 7):
**Облік часу реагування на інциденти**.

## Предметна область

Сервіс зберігає вимірювання часу реагування на інциденти.

| Поле | Зміст |
| --- | --- |
| `categories.name` | тип інциденту: `account`, `network`, `endpoint` |
| `records.code` | унікальний код вимірювання, наприклад `V07-01` |
| `records.title` | назва, наприклад «Вимірювання реагування 01» |
| `records.category_id` | категорія запису (зовнішній ключ) |
| `records.value` | час реагування у хвилинах (`minutes`): число від 0, без нескінченності та NaN |
| `records.status` | стан перевірки запису: `new`, `in_progress`, `done` |

Поріг реагування 30 хвилин: записи, що його досягли, повертає
`GET /records?min_value=30`. Одиниця, поріг і межі значення записані
в `config.py`.

## Встановлення

Потрібен Python 3.10 або новіший. З кореня репозиторію:

```bash
pip install -r requirements.txt
```

## Запуск

```bash
python3 -m labs.lab03.seed
uvicorn labs.lab03.main:app --reload --host 127.0.0.1 --port 8000
```

`seed` створює таблиці за `schema.sql` і додає 3 категорії та 8 записів
з `data/seed.json` однією транзакцією. Повторний запуск нічого не змінює.
Почати з чистої бази: `rm labs/lab03/data/lab3.sqlite3`, потім знову `seed`.

Документація Swagger UI: <http://127.0.0.1:8000/docs>,
схема OpenAPI: <http://127.0.0.1:8000/openapi.json>.

## Маршрути

| Метод і шлях | Призначення | Успіх |
| --- | --- | --- |
| `GET /ping` | перевірка доступності | 200 |
| `GET /student` | ПІБ, група, варіант | 200 |
| `GET /categories` | список категорій | 200 |
| `POST /categories` | нова категорія | 201 |
| `DELETE /categories/{category_id}` | видалити порожню категорію | 204 |
| `GET /records` | список із фільтрами `category_id`, `status`, `min_value`, `q`, `limit`, `offset` | 200 |
| `GET /records/{record_id}` | один запис | 200 |
| `POST /records` | новий запис | 201 |
| `PUT /records/{record_id}` | заміна всіх змінюваних полів | 200 |
| `DELETE /records/{record_id}` | видалити запис | 204 |
| `POST /records/bulk` | пакет 1-100 записів: усі або жодного | 201 |

Помилки: 404 - запису чи категорії немає; 409 - дублікат `code` чи назви
категорії, категорія містить записи; 422 - дані не відповідають моделі;
500 - помилка бази (подробиці лише в журналі сервера).

## Приклади запитів

```bash
curl -i "http://127.0.0.1:8000/records?category_id=1&status=new&limit=5&offset=0"
curl -i -X POST "http://127.0.0.1:8000/records" \
  -H "Content-Type: application/json" \
  -d '{"code":"V07-09","title":"Вимірювання реагування 09","category_id":3,"value":42.5,"status":"new"}'
curl -i -X POST "http://127.0.0.1:8000/records/bulk" \
  -H "Content-Type: application/json" \
  -d '[{"code":"V07-10","title":"Вимірювання реагування 10","category_id":1,"value":15.5,"status":"new"},{"code":"V07-11","title":"Вимірювання реагування 11","category_id":2,"value":33.0,"status":"done"}]'
```

Сценарії 2-13 перевірки з методички одним запуском (на щойно заповненій
базі, коли сервер працює): `bash labs/lab03/scenarios.sh`.

## Структура

```
labs/lab03/
├── main.py           FastAPI-застосунок, обробка помилок
├── database.py       з'єднання, створення таблиць, транзакція
├── schema.sql        готова схема (варіанти 7-9)
├── repository.py     параметризовані SQL-запити
├── schemas.py        Pydantic-моделі
├── config.py         одиниця, поріг, межі value
├── seed.py           початкове заповнення з JSON
├── scenarios.sh      сценарії перевірки через curl
├── routers/
│   ├── categories.py
│   └── records.py
└── data/
    ├── seed.json     навчальні дані варіанта (у git)
    └── lab3.sqlite3  створюється програмою (не в git)
```

Безпечне читання файлів (`read_text`, `read_json`) винесене в
`shared/files.py`, щоб ним користувалися й наступні роботи.
