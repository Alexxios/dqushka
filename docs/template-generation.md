# Перегенерация инициализации

Обновление выполняется в [Issue #8](https://github.com/Alexxios/dqushka/issues/8).
Источник: [Alexxios/template, `src/web`](https://github.com/Alexxios/template/tree/22674fa2af3bc86b2954c2348f532992823b79bb/src/web),
коммит `22674fa2af3bc86b2954c2348f532992823b79bb` из актуальной `main` на GitHub. Локальный `../template` содержит тот же
структурный каркас; из `main` взяты также более свежие обновления зависимостей.
Генератор: Cookiecutter 2.7.1. Параметры находятся в корневом
`template-context.json` (JSON также является допустимым YAML для Cookiecutter).

Для воспроизведения исходного каркаса в отдельном каталоге:

```bash
uvx --from cookiecutter==2.7.1 cookiecutter gh:Alexxios/template \
  --checkout 22674fa2af3bc86b2954c2348f532992823b79bb \
  --directory src/web --no-input \
  --config-file template-context.json --output-dir /tmp/dqushka-render
```

Не генерируйте поверх рабочего репозитория и не пересоздавайте `.git`.
Сравните результат с рабочей веткой и перенесите изменения через PR.
Сохраняйте `.env`, прикладной код, ручные сведения команды и историю.

Параметры сохраняют `dqushka`, описание проекта, автора Ace of Cups,
его подтверждённый email, версию 0.1.0, Python 3.14 и лицензию Proprietary.
HTTPS-пример и PR previews отключены: прикладного сервиса пока нет.

Адаптации поверх чистой генерации:

- В TEAM подтверждён только `@Alexxios`; остальные сведения отложены владельцем.
- Добавлены фактический аудит требований, ссылки на общий репозиторий,
  параметры генерации и декларация ИИ/источника.
- Сохранён и обновлён общий `uv.lock`; настройки GitHub применяются отдельно
  и проверяются по API, поскольку Cookiecutter их не создаёт.
- Удалены прежние плоские `scripts/codegen.py`, `scripts/bind_badges.py`,
  `scripts/build_reports.py`, `scripts/new_workspace_member.py`: вместо них
  используются модули `scripts.codegen`, `scripts.reports`, `scripts.scaffold`.
- Нормализованы окончания сгенерированных файлов. Файл примеров
  `security/semgrep/rules.py` исключён из Ruff: неизвестные имена и опасные
  конструкции в нём нужны для проверки правил Semgrep, а автоисправления Ruff
  меняют смысл этих примеров. Остальной Python-код проверяется как обычно.

Текущий состав, настройки remote и результаты проверок указаны в
[аудите](repository-audit.md). Изменения проходят PR; независимое ревью и слияние
не подменяются автоматической генерацией.
