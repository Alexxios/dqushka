# dq_contracts

Общие модели ответов HTTP API dqushka. Пакет подключается как зависимость участника uv workspace.

`ApiError` описывает тело ошибки с полями `code`, `message`, `details` и `request_id`. Поле `details` принимает JSON-объект. Клиент может обращаться к значениям по машинному коду ошибки.

`LoginResponse` описывает успешный ответ IAM на вход. Значение `access_token` скрыто в строковом представлении модели. JSON-сериализация передаёт действительный токен клиенту, поэтому тело ответа исключают из журналов и кэшей.

```python
from dq_contracts import ApiError

error = ApiError(code="invalid_session", message="Session expired", details={}, request_id="req-1")
```

Проверка из корня проекта — `just check libs/dq_contracts`.
