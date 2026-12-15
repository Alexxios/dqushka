# Модель данных

## База dq_iam

Владелец данных — IAM. Схема создаётся [миграциями IAM](migrations.md). Время хранится в PostgreSQL как `timestamptz`.

```text
iam_accounts.subject_id (1) ← (N) iam_sessions.subject_id
```

| Таблица | Поля и ограничения | Хранение |
| --- | --- | --- |
| `iam_accounts` | `subject_id uuid` PK, уникальный `username varchar(128)`, `password_hash text`, `role text` | Первая учётная запись имеет роль `administrator`. Хеш Argon2id включает параметры и случайную соль. |
| `iam_sessions` | `token_hash bytea` PK из 32 байт, `subject_id` FK, `expires_at`, nullable `revoked_at` | SHA-256 от случайного токена. Поиск по хешу. После истечения срока или отзыва сессия непригодна. Строки сохраняются. |
| `iam_login_failures` | `failure_id bigint` identity PK, `username varchar(128)`, `address inet`, `failed_at` | Индексы по (логин, время), (IP, время) и по времени. Старая история исключается из окна немедленно, следующая неудача удаляет до 100 устаревших записей. |
| `iam_schema_versions` | `version integer` PK | Номера применённых SQL-ревизий. |

## Внешний источник для тестов

Отдельный стенд содержит схемы `tiny_baseline` и `tiny_defects`, в каждой —
`customers(customer_id text, name text, postal_code text)` и
`orders(order_id text, customer_id text, amount numeric, item_count bigint,
created_at timestamp without time zone, paid boolean)`.

Ожидаемые ключи `customer_id`/`order_id` и ссылка заказов на покупателей хранятся
в `tests/datasets/tiny/schema.json`; они не являются ограничениями таблиц источника.
Поля допускают NULL, чтобы можно было исследовать пропущенный ключ. В дефектном
варианте намеренно сохраняются полный дубликат, отсутствующий ключ, неизвестная
ссылка и отрицательная сумма. Эти правила не задают модель внутренних метаданных S1.

Источник воспроизводится из файлов и очищается заменой собственных схем в транзакции.
Политика TTL будущих срезов приложения к нему не относится. Подробности:
[стенд датасетов](datasets.md).
