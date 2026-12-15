# dq_profile

![lint](https://img.shields.io/badge/lint-not%20published-lightgrey)
![tests](https://img.shields.io/badge/tests-not%20published-lightgrey)
![coverage](https://img.shields.io/badge/coverage-not%20published-lightgrey)

S3 считает профиль одной таблицы по FR-PRO-01 (§3.3 ТЗ). Расчёт выполняется
локальной CLI на всех строках выбранной таблицы. Для запуска достаточно uv,
Python 3.14 и двух JSON-файлов. Команды ниже выполняются из корня репозитория.

## Рассчитать профиль

```bash
uv run --locked --package dq_profile dq-profile --schema services/dq_profile/examples/tc12/schema.json --table scores services/dq_profile/examples/tc12/data.json
```

В эталоне TC-12 пять строк со значениями `1, 2, 3, 4, null`. CLI выводит
следующий JSON (переносы строк сокращены):

```json
{
  "table": "scores", "row_count": 5, "column_count": 1,
  "columns": {
    "x": {
      "logical_type": "integer", "missing_count": 1, "missing_fraction": 0.2,
      "distinct_count": 4,
      "numeric": {"min": 1, "max": 4, "mean": 2.5, "median": 2.5, "q1": 1.75, "q3": 3.25}
    }
  }
}
```

Для таблицы с несколькими типами используйте имеющуюся в репозитории фикстуру `tiny`:

```bash
uv run --locked --package dq_profile dq-profile --schema tests/datasets/tiny/schema.json --table orders tests/datasets/tiny/baseline.json
```

Схема содержит `{"tables":{"scores":{"columns":{"x":"integer"}}}}`, файл данных —
`{"scores":[{"x":1},{"x":null}]}`. Файлы в UTF-8. Каждая строка содержит ровно
объявленные поля, имена полей уникальны. Остальные таблицы и метаданные профиля
можно оставить в файлах. Ошибка чтения, структуры или типа завершает команду
с кодом 2 и диагностикой в stderr. Для несовместимого значения в выбранной таблице
указываются номер строки (с 1) и столбец. Успешный результат идёт в stdout.

Типы `integer`, `decimal`, `text`, `boolean`, `timestamp`, правила учёта пропусков,
частот и форматы чисел описаны в [модели данных](../../docs/data-model.md#dq_profile).
Для проверок используйте `just check services/dq_profile`. Набор тестов включает TC-12,
точные decimal, пустую таблицу, дубликаты, полностью пропущенный столбец, частоты
и отклонение значений чужого типа.

## Запустить FastAPI

```bash
uv run --locked --package dq_profile uvicorn dq_profile.main:app --host 127.0.0.1 --port 8000
```

| Запрос | Результат |
| --- | --- |
| `GET /health/live` | `200 {"status":"ok"}` |
| `GET /health/ready` | `200 {"status":"ready"}` после запуска, 503 вне состояния готовности |
| `GET /openapi.json`, `GET /docs` | Схема и интерактивная документация проб |

CLI работает независимо от HTTP-процесса. Переменные окружения, учётные данные
и внешние сервисы для этих двух команд не требуются. Профиль создаётся в памяти.
При необходимости сохраните stdout в файл.

## Контейнер и Kubernetes

Из корня репозитория соберите образ командой
`docker build -f services/dq_profile/Dockerfile -t dq-profile:dev .`.
В контейнере Uvicorn слушает порт 80. Для Kubernetes укажите имя образа и тег
в `services/dq_profile/k8s/kustomization.yaml`. Команда
`kubectl kustomize services/dq_profile/k8s` выводит Deployment с одной репликой,
HTTP-пробами и внутренним ClusterIP Service.

## Следующие этапы

FR-PRO-02 охватывает закреплённые срезы S1, внутреннюю команду S4,
StageJob/outbox и обработку отсутствующей базы. FR-PRO-03–05 описывают schema drift,
несовместимые значения и сравнение распределений A/B с решениями и причинами
пропуска. FR-PRO-06 требует сохраняемого отчёта, доступного после очистки срезов.
Эти этапы потребуют собственных интеграционных испытаний.
