# dq_http

Синхронный клиент IAM для серверного кода Streamlit. Вызывающая сторона задаёт адрес IAM, время ожидания и время жизни HTTP-клиента. Создавайте клиент в контексте одной пользовательской сессии. Для связи вне локального изолированного стенда используйте HTTPS.

```python
import httpx
from dq_http import IamClient

with httpx.Client(base_url=iam_url, timeout=5.0) as http:
    iam = IamClient(http)
    token = iam.login(username, password)
    # При явном выходе пользователя
    iam.logout(token)
```

`login` возвращает непрозрачный токен, `logout` передаёт его в заголовке Bearer. Клиент выполняет по одному POST на вызов. При отказе IAM исключение `IamError` содержит HTTP-статус и код из ответа. Повреждённому успешному ответу соответствует `502/invalid_iam_response`, транспортному сбою — `503/iam_unavailable`.

Проверка из корня проекта — `just check libs/dq_http`.
