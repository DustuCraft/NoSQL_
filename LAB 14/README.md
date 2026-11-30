# Лабораторная работа №14 — Мониторинг NoSQL (вариант 13: Посещаемость)

Предметная область: посещаемость, 19 студентов, 3 типа занятий (лекция, практика, лабораторная).
Ключ / операция: `student_id` — просмотр посещений.

## Файлы
| Файл | Что делает | Где запускать |
|---|---|---|
| `monitor.py` | создаёт 342 записи, делает 3 запуска по 200 замеров, пишет CSV | **PyCharm** (Run) |
| `analyze.py` | считает P50/P95/P99, error rate, throughput, строит 3 графика | **PyCharm** (Run) |
| `mongosh_diagnostics.js` | serverStatus и explain до/после индекса | **mongosh** (не PyCharm) |
| `.env.example` | пример `MONGO_URI` | — |
| `charts/` | сюда сохраняются графики | — |

## Подготовка в PyCharm
1. File -> Open -> выберите папку `lab14`.
2. Создайте виртуальное окружение (Python 3.10+): Settings -> Project -> Python Interpreter -> Add Interpreter -> Virtualenv.
3. Откройте терминал PyCharm и выполните: `pip install -r requirements.txt`
4. Запустите MongoDB локально (должен отвечать на `mongodb://localhost:27017`).
5. Если URI другой: Run -> Edit Configurations -> Environment variables -> `MONGO_URI=...` (в GitHub секреты не публиковать).

## Порядок запуска
1. `monitor.py`, Parameters: `--out metrics_noindex.csv` (без индекса).
2. `monitor.py`, Parameters: `--index --out metrics_index.csv` (с индексом).
3. `analyze.py`, Parameters: `metrics_noindex.csv metrics_index.csv`.
4. Команды из `mongosh_diagnostics.js` — в консоли mongosh; сравнить `totalDocsExamined`, `totalKeysExamined`.

Для каждого шага создайте отдельную Run Configuration (кнопка «Edit Configurations» -> «+» -> Python).
