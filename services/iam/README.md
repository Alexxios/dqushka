# IAM

![lint](https://img.shields.io/badge/lint-not%20published-lightgrey)
![tests](https://img.shields.io/badge/tests-not%20published-lightgrey)
![coverage](https://img.shields.io/badge/coverage-not%20published-lightgrey)

Оператор создаёт первого администратора командой `dq-iam bootstrap-admin`. Клиент вызывает публичные методы входа и выхода INT-11. Состояние хранится в PostgreSQL, в собственной базе `dq_iam`.

## Локальный запуск

Из корня workspace выполните `just bootstrap`. Для стандартного локального Compose создайте отдельную роль и БД один раз. В примере `app` — настроенный в Compose администратор PostgreSQL. `createuser` запросит пароль новой **роли БД** с отключённым эхом.

```bash
docker compose --env-file .env -f infra/docker-compose.yml up -d --wait postgres
docker compose --env-file .env -f infra/docker-compose.yml exec postgres createuser -U app --pwprompt --no-superuser --no-createdb --no-createrole dq_iam
docker compose --env-file .env -f infra/docker-compose.yml exec postgres createdb -U app --owner=dq_iam dq_iam
docker compose --env-file .env -f infra/docker-compose.yml exec postgres psql -U app -d dq_iam -c 'REVOKE ALL ON DATABASE dq_iam FROM PUBLIC'
```

Задайте `IAM_DATABASE_URL` в окружении. Для локального запуска можно использовать URL без пароля и указать пароль роли БД в личном `~/.pgpass` с правами 0600. Подставьте порт из `POSTGRES_PORT`, если он отличается от 5432. Сервис, миграции и CLI проверяют имя БД.

```bash
export IAM_DATABASE_URL=postgresql://dq_iam@127.0.0.1:5432/dq_iam
uv run --locked --package iam dq-iam migrate
uv run --locked --package iam dq-iam version
uv run --locked --package iam dq-iam bootstrap-admin admin
uv run --locked --package iam uvicorn iam.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

Текущая версия схемы — 2. Bootstrap запрашивает и подтверждает отдельный **пароль пользователя IAM** (12–1024 символа) через терминал со скрытым вводом. Логин чувствителен к регистру, допускает от 1 до 128 символов из `A–Z a–z 0–9 . _ -`. Если в БД уже есть учётная запись, команда завершится с кодом 1. Повторный запуск миграций сохраняет данные.

## Проверка сценария

При запущенном сервере следующий пример спрашивает пароль и печатает только результаты выхода. Выполните из корня workspace.

```bash
uv run --locked --package dq-http python - <<'PY'
from getpass import getpass
import httpx
from dq_http import IamClient, IamError

with httpx.Client(base_url="http://127.0.0.1:8000", timeout=10) as http:
    iam = IamClient(http)
    token = iam.login("admin", getpass("IAM password: "))
    iam.logout(token)
    print("Сессия отозвана.")
    try:
        iam.logout(token)
    except IamError as exc:
        print(exc.status_code, exc.code)  # 401 invalid_session
PY
```

Полный контракт и коды ошибок описаны в [API проекта](../../docs/api.md). Локальная схема доступна по адресу <http://127.0.0.1:8000/openapi.json>. `GET /health/live` проверяет процесс. `GET /health/ready` проверяет соединение и актуальность миграций. Для автоматической проверки нужна работающая Docker Engine. `just check services/iam` запускает тесты со своим одноразовым PostgreSQL. `just check monorepo` также проверяет совместимость с `dq_http`.

## Развёртывание и границы

Соберите контейнер командой `docker build -f services/iam/Dockerfile -t iam:dev .` из корня workspace. Deployment читает `IAM_DATABASE_URL` из Secret `iam-database`, ключ `url`. До запуска примените миграции от имени владельца БД. Ограничьте доступ к CLI и реквизитам БД кругом операторов. Вне loopback клиентские запросы должны идти по HTTPS до доверенной точки завершения TLS. Для соединения с удалённым PostgreSQL укажите TLS-параметры окружения, например `sslmode=verify-full` и доверенный корневой сертификат.

Лимит использует адрес TCP-клиента, переданный ASGI-сервером. При запуске указанной командой Uvicorn игнорирует заголовки пересылки адресов. За обратным прокси клиенты делят лимит адреса этого прокси. Настройка доверенных прокси относится к развёртыванию. Исключайте тела HTTP, заголовок Authorization и параметры SQL из журналов и трассировок.

Этап покрывает создание первого администратора, вход и отзыв предъявленной сессии. Управление пользователями и ролями, смена и сброс паролей, служебные ключи, внутренний introspection и полный аудит FR-IAM относятся к последующим этапам.
