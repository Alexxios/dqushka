# API

## Публичный IAM, INT-11

Локальный сервер обслуживает порт 8000. Откройте [OpenAPI](http://127.0.0.1:8000/openapi.json) или [Swagger UI](http://127.0.0.1:8000/docs).

| Метод и путь | Запрос | Результат |
| --- | --- | --- |
| `POST /api/v1/auth/login` | `Content-Type: application/json`, объект `{"username":"admin","password":"<пароль>"}` | 200 и `{"access_token":"<непрозрачный токен>","token_type":"bearer"}`, `Cache-Control: no-store` |
| `POST /api/v1/auth/logout` | `Authorization: Bearer <токен>` | 204, пустое тело |
| `GET /health/live` | Без параметров | 200, `{"status":"ok"}` |
| `GET /health/ready` | Без параметров | 200, `{"status":"ready"}` при доступной актуальной схеме, иначе 503 |

Неверные учётные данные дают 401 `invalid_credentials`. После пяти неудач за скользящие 60 секунд по логину или IP следующий вход, в том числе с правильным паролем, даёт 429 `login_limited`. Попытку можно повторить, когда для обоих ключей в окне осталось меньше пяти неудач. Срок сессии — восемь часов от входа. Пропущенный, неизвестный, просроченный или уже отозванный токен при выходе даёт 401 `invalid_session`. Другие сессии пользователя продолжают действовать.

Ошибки тела запроса дают 422 `invalid_request`. При недоступной БД сервис возвращает 503 `iam_unavailable`. Пример тела ошибки и одноимённый идентификатор в заголовке `X-Request-ID` позволяют сопоставить ответ с обращением клиента.

```json
{"code":"invalid_session","message":"Invalid or expired session.","details":{},"request_id":"b7ccb397-e36e-4482-b833-f9d2a3844304"}
```

## Общие контракты IAM

`dq_contracts.LoginResponse` задаёт ответ на успешный вход — JSON с `access_token` и
`token_type="bearer"`. `dq_contracts.ApiError` задаёт тело ошибки —
`code`, `message`, JSON-объект `details` и `request_id`. Код HTTP передаётся отдельно.

Клиент `dq_http` вызывает
`POST /api/v1/auth/login` с `username` и `password` и ожидает 200.
Для выхода он вызывает `POST /api/v1/auth/logout` с заголовком
`Authorization: Bearer <token>` и ожидает 204. Серверную сторону реализует сервис IAM.
