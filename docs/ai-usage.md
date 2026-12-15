# Декларация использования ИИ и внешних источников

Заполняйте журнал вместе с PR и включайте его в материалы сдачи. Не записывайте
предполагаемое использование: укажите фактические инструмент/модель (если известна),
задачу, принятый результат и фактические результаты проверок. Для проведённой
человеком проверки добавляйте результат или ссылку, отделяя её от автоматических
проверок. Статус ожидания ревью и слияния отслеживается в GitHub и в журнале не
дублируется. Если ИИ не использовался, явно зафиксируйте это при сдаче.
Каждый участник должен уметь объяснить представленный код.

| Участник | Issue / PR | Инструмент ИИ | Для чего использован и какие файлы затронуты | Проверка результата |
| --- | --- | --- | --- | --- |
| @Alexxios | [Issue #8](https://github.com/Alexxios/dqushka/issues/8) | OpenAI Codex | Перегенерация web-workspace, адаптация документации, аудит требований и настройка GitHub; файлы шаблона, CI, TEAM, uv.lock | Автоматические проверки: `just check`, pre-commit и GitHub CI. Результаты ручной проверки фиксируются в [PR #10](https://github.com/Alexxios/dqushka/pull/10) |
| @Alexxios | [Issue #13](https://github.com/Alexxios/dqushka/issues/13) | OpenAI Codex | Перенос ty из web-шаблона: dev-зависимость и lockfile, `just typecheck`, CI, шаблоны пакетов, README/docs и регрессионные тесты `tests/tooling/test_typecheck.py` | Автоматически: `just check integration` и `just check` — Ruff, ty, генерация, TEAM, MkDocs и 7 тестов проходят, без пропусков; `uv lock --check` и pre-commit проходят. При пустых services/libs coverage сообщает `No data to report` |
| @Alexxios | [Issue #8](https://github.com/Alexxios/dqushka/issues/8), [PR #17](https://github.com/Alexxios/dqushka/pull/17) | OpenAI Codex | Уточнение правил отчётности в `AGENTS.md`, `CONTRIBUTING.md`, шаблоне PR, `docs/repository-workflow.md` и этом журнале: фактические проверки и помощь ИИ без шаблонных оговорок; заголовки PR строго на английском | `just check integration`: Ruff, ty и 7 тестов проходят без пропусков |

Для заимствованного кода фиксируйте источник и лицензию, сохраняйте обязательные
уведомления; не приписывайте чужой код себе.

Работа [Issue #15](https://github.com/Alexxios/dqushka/issues/15), исполнитель
@Alexxios: OpenAI Codex подготовил `scripts/datasets/`, синтетические материалы
`tests/datasets/`, тесты, Compose, Just-команды, `.env.example`, README/docs и
паспорта дальнейшей подготовки OULAD/Olist. Внешний код и реальные данные не
заимствовались. Источники сведений о наборах указаны в их паспортах.
Автоматически: `just check integration` — 20 тестов на промежуточном этапе;
финальный `just check` — 21 тест без пропусков, Ruff, ty, генерация README/TEAM
и строгая сборка MkDocs проходят. Проверен полный цикл команд build/up/seed/verify,
повторный seed/verify и down с реальным Compose-источником. Coverage сообщает
`No data to report`, поскольку его текущая область `services/`/`libs/` пуста.
Проверка человеком ещё не выполнена, одобрение другого участника не получено.

Дополнение к Issue #15: по запросу владельца Codex переименовал общий scope
`integration` в `monorepo` в Just, pytest/coverage, CI, Pants, генерации отчётов
и текущей документации. README пересоздан через шаблон. Добавлены проверки
запуска нового scope, путей его окружения/отчётов, сводки и отклонения старого имени.
Выше сохранены исторические команды и результаты до переименования;
они не являются инструкциями для текущей версии. Проверка человеком не выполнена.
Автоматически после переименования: `just check monorepo` и полный `just check`
проходят, по 23 теста без пропусков; `just reports` и сводка показывают
`monorepo | 23 passed | passing`. Все pre-commit hooks прошли.

| Issue / PR | Файлы проекта | Источник | Лицензия / условия и выполненные требования |
| --- | --- | --- | --- |
| [Issue #8](https://github.com/Alexxios/dqushka/issues/8) | Каркас workspace, scripts/, templates/, infra/, CI и документация | [Alexxios/template, src/web, 22674fa](https://github.com/Alexxios/template/tree/22674fa2af3bc86b2954c2348f532992823b79bb/src/web) | Proprietary; источник и целевой проект принадлежат Alexxios. Генерация выполнена по запросу владельца. Сохранены исходная лицензия проекта и copyright Ace of Cups |
| [Issue #13](https://github.com/Alexxios/dqushka/issues/13) | `justfile`, конфигурация ty и CI, шаблоны пакетов, документация; тесты адаптированы из `tests/web/test_commands.py` и `tests/web/test_isolation.py` | [Alexxios/template, 5c22407](https://github.com/Alexxios/template/tree/5c224073c0d7b8ae91fa51cd8323053edfc75b7a) | Proprietary, © 2026 Aleksei Glotov; перенос по запросу владельца. Исходная лицензия проекта и copyright Ace of Cups сохранены |

## Общие контракты и HTTP-клиент (Issue #23)

Codex подготовил модели ответов, клиент IAM, тесты и документацию, используя
генератор пакетов репозитория. Изолированные проверки прошли: 5 тестов
`dq_contracts` и 7 тестов `dq_http`, а также Ruff и ty для обоих пакетов.
Результаты общей проверки и интеграционных тестов зафиксированы в PR.

## Интерфейс входа и выхода

В рамках [Issue #24](https://github.com/Alexxios/dqushka/issues/24) OpenAI Codex
подготовил `services/ui`, AppTest, smoke-тест, Dockerfile, Kubernetes-манифесты,
описание API и состояния сессии, настройку окружения и lock-файл. Каркас создан
командой `just new-service ui` из шаблона репозитория (LicenseRef-Proprietary).

`just check services/ui` прошёл, 13 тестов. Полный `just check` прошёл, 48 тестов без
пропусков. В Chromium проверены отказ и успешный вход через работающий IAM с одноразовой
PostgreSQL, затем выход. В локальном Kubernetes собранный образ прошёл rollout, Service
ответил `200 ok` на `/_stcore/health`. При недоступном IAM форма в Chromium показала
ошибку и очистила пароль.
