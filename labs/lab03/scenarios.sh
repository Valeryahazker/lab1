#!/usr/bin/env bash
# Сценарії 2-13 завдання 3 через curl, на щойно заповненій базі:
#   rm -f labs/lab03/data/lab3.sqlite3 && python3 -m labs.lab03.seed
#   uvicorn labs.lab03.main:app --host 127.0.0.1 --port 8000
# Потім в іншому терміналі з кореня репозиторію:
#   bash labs/lab03/scenarios.sh

URL="http://127.0.0.1:8000"

req() {  # req МЕТОД ШЛЯХ [JSON]: запит, відповідь і код HTTP
  echo "> $1 $2 $3"
  if [ -n "$3" ]; then
    curl -s -X "$1" "$URL$2" -H "Content-Type: application/json" \
      -d "$3" -w "\n  HTTP %{http_code}\n"
  else
    curl -s -X "$1" "$URL$2" -w "\n  HTTP %{http_code}\n"
  fi
}

show() {  # show ШЛЯХ [ПАРАМЕТР]: список записів коротко і код HTTP
  echo "> GET $1 $2"
  if [ -n "$2" ]; then set -- "$1" --data-urlencode "$2"; fi
  curl -s -G "$URL$1" "${@:2}" -w "\n%{http_code}" | python3 -c '
import json, sys
body, code = sys.stdin.read().rsplit("\n", 1)
for r in json.loads(body):
    print("  %(id)3d %(code)s %(category_name)-8s %(value)5.1f %(status)s" % r)
print("  HTTP", code)'
}

state() {  # state CODE: скільки записів у базі і чи є запис із CODE
  curl -s "$URL/records?limit=100" | python3 -c '
import json, sys
rows = json.load(sys.stdin)
found = any(row["code"] == sys.argv[1] for row in rows)
print("  записів у базі:", len(rows), "|", sys.argv[1], "є" if found else "немає")
' "$1"
}

echo "== 2. Службові маршрути та категорії"
req GET /ping
req GET /student
req GET /categories

echo "== 3. CRUD одного запису"
req POST /records '{"code":"V07-09","title":"Вимірювання реагування 09","category_id":3,"value":42.5,"status":"new"}'
req GET /records/9
req PUT /records/9 '{"code":"V07-09","title":"Вимірювання реагування 09","category_id":3,"value":40.0,"status":"done"}'
req DELETE /records/9
req GET /records/9

echo "== 4. Фільтри, limit і offset"
show "/records?category_id=1"
show "/records?category_id=2&status=new"
show "/records?min_value=30"
show "/records?limit=3&offset=3"

echo "== 5. Некоректні дані: 422, база не змінюється"
req POST /records '{"code":"V07-20","title":"Негативний час","category_id":1,"value":-5,"status":"new"}'
req POST /records '{"code":"V07-21","title":"   ","category_id":1,"value":5,"status":"new"}'
req POST /records '{"code":"V07-22","title":"Невідомий статус","category_id":1,"value":5,"status":"closed"}'
req GET "/records?limit=0"
state V07-20

echo "== 6. Нескінченність і неправильний тип value: 422"
req POST /records '{"code":"V07-23","title":"Нескінченний час","category_id":1,"value":1e309,"status":"new"}'
req POST /records '{"code":"V07-24","title":"Текст замість числа","category_id":1,"value":"багато","status":"new"}'

echo "== 7. Неіснуючий запис і неіснуюча категорія: 404"
req GET /records/999
req POST /records '{"code":"V07-25","title":"Неіснуюча категорія","category_id":99,"value":10.0,"status":"new"}'

echo "== 8. Повторний code і повторна назва категорії: 409"
req POST /records '{"code":"V07-01","title":"Повторний код","category_id":1,"value":10.0,"status":"new"}'
req POST /categories '{"name":"network"}'
req GET /records/1

echo "== 9. Видалення непорожньої та порожньої категорій"
req DELETE /categories/1
req POST /categories '{"name":"cloud"}'
req DELETE /categories/4
req GET /categories

echo "== 10. Коректний пакет із двох записів: 201"
state V07-10
req POST /records/bulk '[{"code":"V07-10","title":"Вимірювання реагування 10","category_id":1,"value":15.5,"status":"new"},{"code":"V07-11","title":"Вимірювання реагування 11","category_id":2,"value":33.0,"status":"done"}]'
state V07-10

echo "== 11. Пакет: другий запис має code з бази, 409"
state V07-12
req POST /records/bulk '[{"code":"V07-12","title":"Пакет із дублікатом","category_id":1,"value":5.0,"status":"new"},{"code":"V07-01","title":"Дублікат коду","category_id":2,"value":5.0,"status":"new"}]'
state V07-12

echo "== 12. Пакет: другий запис має неіснуючу категорію, 404"
state V07-13
req POST /records/bulk '[{"code":"V07-13","title":"Пакет із помилкою","category_id":1,"value":5.0,"status":"new"},{"code":"V07-14","title":"Неіснуюча категорія","category_id":99,"value":5.0,"status":"new"}]'
state V07-13

echo "== 13. Пошук q=' OR 1=1 -- обробляється як звичайний текст"
show /records "q=' OR 1=1 --"
state V07-01
