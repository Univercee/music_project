# Работа в этом репозитории

EasyMusic — платформа для занятий сольфеджио: FastAPI + SQLAlchemy + PostgreSQL
(`backend/`), React 19 + RTK Query + Vite (`frontend/`), UI-кит `@easymusic/ui` (`frontend/ui/`),
статическая главная страница (`frontend/site/`). Устройство — [README.md](README.md) и
[docs/](docs/); этот файл — правила и то, что из кода не видно.

Отвечать пользователю по-русски. Комментарии и сообщения коммитов — по-английски, в духе
окружающего кода.

## Правила

- **Весь новый код — с автотестами и документацией.** Проект должен оставаться легко
  масштабируемым, модульно заменяемым и легко изменяемым: новое встраивается через
  существующие точки расширения ([docs/architecture.md](docs/architecture.md), «Точки
  расширения»), а не обходом слоёв.
- **Коммит — только когда попросили.** [Conventional Commits](https://www.conventionalcommits.org/ru/v1.0.0/),
  в конце сообщения строка `Co-Authored-By:` агента.
- **Версия меняется только при коммите.** Пока коммита не просили, изменения пишутся в
  `CHANGELOG.md` под `## [Не выпущено]`, а версия в файлах остаётся прежней. При коммите:
  - номер по правилу в начале `CHANGELOG.md`: пока версия `0.x`, новое и несовместимое
    повышает вторую цифру, исправление — третью;
  - `## [Не выпущено]` → `## [X.Y.Z] — ГГГГ-ММ-ДД`;
  - версия в `backend/pyproject.toml`, `backend/uv.lock` (пакет `easymusic-backend`),
    `RELEASE` в `backend/app/main.py`, `frontend/package.json`, `frontend/ui/package.json`,
    `package.json`; затем `python -m scripts.export_schemas` и `pnpm gen:api`
    (`backend/tests/test_release.py` сверяет всё это с CHANGELOG);
  - аннотированный тег `vX.Y.Z`. Отправлять (`git push`) — только по просьбе.

  Всё это по шагам — скилл `easymusic-release` (`.claude/skills/easymusic-release/`): номер,
  CHANGELOG и версии в файлах меняет его скрипт `scripts/bump.py`.

## Прежде чем сказать «готово»

Бэкенд (`backend/`): `ruff check .`, `ruff format --check .`, `mypy app scripts`,
`lint-imports`, `python -m scripts.export_schemas --check`, `pytest` (с тестовой базой,
см. ниже). Фронтенд (`frontend/`): `pnpm check:api`, `pnpm typecheck`, `pnpm lint`,
`pnpm test`, `pnpm build`; UI-кит — `pnpm -C ui lint|typecheck|test`. Изменили страницы
или шлюз — сквозные тесты (README, «Сквозные тесты»). Workflow — `actionlint`, скрипты —
`shellcheck` (как в job `monitoring` в `.github/workflows/ci.yml`).

Чего проверить не удалось, так и говорится. Отчёт об успехе — только по выводу команды.

## Окружение разработчика (Windows, Git Bash)

- pnpm — через `corepack pnpm`; инструменты бэкенда — `backend/.venv/Scripts/*.exe`.
- Тестовая база — контейнер `db` стенда разработчика:
  `APP_TEST_DATABASE_URL=postgresql+asyncpg://easymusic:easymusic@127.0.0.1:54329/easymusic_test`. Поднять
  только её: `COMPOSE_FILE=docker-compose.yml docker compose up -d --wait db` (в
  локальном `.env` может стоять серверный `COMPOSE_FILE`, а на Windows он не читается).
- vitest и `tsc`: `NODE_OPTIONS=--max-old-space-size=4096`, vitest с `--maxWorkers=2`.
  Не запускать тесты и сборку одновременно: не хватит памяти, и сборка упадёт без причины.
- Heredoc в Git Bash портит обратные слэши и кавычки: скрипты и правки с `\` писать через
  инструменты работы с файлами, а не `cat <<EOF`.
- `MSYS_NO_PATHCONV=1` — только перед отдельной командой `docker` (экспорт ломает corepack и
  Windows-git).
- Windows не показывает отсутствие бита исполнения: на Linux nginx пропустит такой файл в
  `/docker-entrypoint.d/` (проверяет `backend/tests/test_delivery.py`).
- Поддомены `*.localhost` находят только браузеры; Node и curl — через `127.0.0.1` и
  заголовок `Host`.

## Что легко сломать

- **Слои бэкенда** проверяет import-linter (`[tool.importlinter]` в
  `backend/pyproject.toml`). Нижний слой не импортирует верхний: для обратной связи —
  хуки (`auth/hooks.py`: `on_role_changed`, `on_guest_merged`; `attempts/hooks.py`),
  регистрируются в `app/api.py`.
- **Роль у аккаунта одна** и меняется только через `AuthService.change_role` (хуки): со
  страницы «Доступ» (`auth/management.py`) или `scripts.roles`. Любое изменение чужой
  учётной записи через API — с подтверждением паролем и вторым фактором, записью в
  `audit_events` и письмом владельцу; root неизменяем
  ([docs/access-control.md](docs/access-control.md), «Управление учётными записями»).
- **Гость — строка `users` с обычной сессией**: `CurrentUser` его пропускает. Для нового
  эндпоинта — таблица в [docs/access-control.md](docs/access-control.md), «Гости» →
  «Новый эндпоинт»; `backend/tests/test_guest_routes.py` не даст пропустить решение.
  Списки и поиск людей исключают `role == 'guest'`.
- **Миграции** — расширяющие и сжимающие; что значит «совместима с предыдущим релизом» —
  [docs/architecture.md](docs/architecture.md), «Миграции».
- **Язык** добавляется в нескольких местах, включая шлюз:
  [docs/content-authoring.md](docs/content-authoring.md), «Как добавить язык».
- **Сгенерированные файлы** правятся генератором, не руками: `backend/openapi.json`,
  `frontend/src/shared/api/generated/`, дашборды и источники данных Grafana
  (`infra/monitoring/grafana/build_dashboards.py`). CI сверяет их с генератором.
- **nginx не наследует `add_header`** в `location`, где есть свои: такой блок снова
  включает фрагмент с заголовками (`infra/gateway/snippets/frontend.conf`).
- **Сервер ничего не собирает**: образы собираются в CI и передаются по SSH
  ([docs/deployment.md](docs/deployment.md)).
