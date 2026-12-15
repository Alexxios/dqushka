# Streamlit UI

![lint](https://img.shields.io/badge/lint-not%20published-lightgrey)
![tests](https://img.shields.io/badge/tests-not%20published-lightgrey)
![coverage](https://img.shields.io/badge/coverage-not%20published-lightgrey)

Форма входа отправляет учётные данные из процесса UI в IAM. После принятого входа
появляется кнопка «Выйти». Для работы нужны запущенный IAM и учётная запись.

## Локальный запуск

Из корня workspace выполните:

```bash
IAM_URL=http://127.0.0.1:8000 uv run --locked --package ui streamlit run services/ui/src/ui/main.py --server.address=127.0.0.1 --server.port=8501
```

Откройте <http://127.0.0.1:8501>. Переменная `IAM_URL` задаёт корень IAM с точки зрения
процесса UI, по умолчанию `http://127.0.0.1:8000`. Путь `/api/v1/auth/…` добавляет
workspace-библиотека `dq_http`. Каждый явно отправленный запрос использует собственный
HTTP-клиент с таймаутом 5 секунд. Транспортные ошибки и ответы IAM отображаются
без содержимого тела ошибки.

Пароль очищается при каждой отправке формы. Токен хранится в серверном
`st.session_state` конкретной сессии. Новая сессия начинает с формы входа.
Нажатие «Выйти» удаляет локальный токен и отправляет его в IAM на отзыв.
Если IAM не подтвердил отзыв, UI предупреждает, что серверная сессия может ещё действовать.
UI работает без БД и миграций. Перерисовка читает состояние текущей сессии.
Модель обработки форм описана в документации Streamlit.
[Отправка формы](https://docs.streamlit.io/develop/api-reference/execution-flow/st.form_submit_button) ·
[Session State](https://docs.streamlit.io/develop/api-reference/caching-and-state/st.session_state).

## Проверки

```bash
just check services/ui
just check
```

AppTest отправляет форму и нажимает кнопку выхода, перехватывая HTTP-запросы
реального `IamClient` на уровне транспорта. Тесты проверяют ответы IAM, сетевые
ошибки, очистку пароля, независимость двух сеансов и количество запросов при rerun.
Smoke-тест запускает отдельный процесс Streamlit и обращается к нему по HTTP.

## Контейнер и Kubernetes

Из корня workspace соберите образ и запустите UI. В примере IAM слушает порт
8000 на машине с Docker Desktop или OrbStack.

```bash
docker build -f services/ui/Dockerfile -t ui:dev .
docker run --rm -p 127.0.0.1:8501:8501 -e IAM_URL=http://host.docker.internal:8000 ui:dev
```

В Kubernetes образ `ui:dev` должен быть доступен узлам кластера. Для удалённого
кластера задайте опубликованный образ через `images` в Kustomize. В
`k8s/kustomization.yaml` установите `IAM_URL` для своей сети. По умолчанию
IAM доступен как Service `iam` на порту 80 в том же namespace.

```bash
kubectl apply -k services/ui/k8s
kubectl rollout status deployment/ui
kubectl port-forward service/ui 8501:80
```

Service передаёт трафик порта 80 на порт 8501 контейнера. Все три пробы обращаются
к `GET /_stcore/health` самого Streamlit. Для доступа через внешний прокси требуется
поддержка WebSocket.
