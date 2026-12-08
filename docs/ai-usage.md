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
| @Alexxios | [Issue #18](https://github.com/Alexxios/dqushka/issues/18) | OpenAI Codex | Перенос официального `allure-framework/allure-action@v0.9.0` из web-шаблона: PR workflow, готовность и имена отчётов, удаление прежнего comment publisher, документация и `tests/tooling/test_allure_summary.py` | До rebase: `just check integration` и `just check` — 9 тестов, Ruff, ty, генерация, TEAM, MkDocs и pre-commit проходят; Allure CLI 3.33.0 и генератор страниц построили отчёт с 9 passed. После обновления на main с общим scope `monorepo`: `just check monorepo` — 25 тестов без пропусков, Ruff и ty проходят; итоговые проверки фиксируются в PR |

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
| [Issue #18](https://github.com/Alexxios/dqushka/issues/18) | `.github/workflows/{pull-request,checks}.yml`, `tests/tooling/test_allure_summary.py`, `docs/ci-reports.md` | [Alexxios/template, 9b11d26](https://github.com/Alexxios/template/tree/9b11d26c2859a336f78cff61116754b82efe8707) | Proprietary, © 2026 Aleksei Glotov; перенос по запросу владельца. Исходная лицензия проекта и copyright Ace of Cups сохранены. Allure action (ISC) подключён как внешний GitHub Action, без копирования его реализации |

Дополнение к Issue #18 / [PR #19](https://github.com/Alexxios/dqushka/pull/19):
Codex включил штатную опцию `pr_previews=yes` из
[Alexxios/template, 9b11d26](https://github.com/Alexxios/template/tree/9b11d26c2859a336f78cff61116754b82efe8707/src/web).
Перенесены publisher, workflow публикации/очистки, передача `preview-url` в
`remote-href` официального Allure action и регрессионные проверки snapshot/retention.
Для первоначального запуска добавлен fallback на закреплённый trusted template
до появления publisher в default branch, с сохранением уже опубликованного сайта.
Изменены `.github/workflows/`, `scripts/reports/publish.py`,
`tests/tooling/test_allure_summary.py` и CI/setup документация. Источник и условия:
Proprietary, © 2026 Aleksei Glotov; перенос по запросу владельца, исходная лицензия
проекта сохранена. Автоматически: `just check monorepo` и полный `just check` —
33 теста без пропусков, Ruff, ty, генерация, TEAM и строгая сборка MkDocs проходят;
pre-commit проходит. Результат реальной публикации фиксируется в PR.
Отдельная Issue в шаблоне не создавалась: `pr_previews=yes` и `remote-href` уже
поддерживаются указанной версией.

2026-12-08, Issue #18: по явному запросу владельца Codex разрешил deployment
для `refs/pull/*/merge` в environment `github-pages`, сохранив `main` и её защиту.
Повторный CI прошёл тесты, но выявил задержку видимости загруженного Pages
артефакта ([upstream #451](https://github.com/actions/deploy-pages/issues/451)).
В workflow добавлены 60 секунд ожидания индексации и имя артефакта с номером
попытки, обновлены инструкции по настройке. Итог повторной публикации фиксируется
в PR; новый код из внешнего источника не копировался.
