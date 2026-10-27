# Логирование и мониторинг

Что происходит с установкой, где это посмотреть и что делать, когда пришёл алерт.

| Задача | Инструмент | Где смотреть |
|---|---|---|
| Метрики | Prometheus + экспортёры | Grafana, <http://localhost:3000> |
| Логи | Alloy → Loki | Grafana, дашборд «Logs» |
| Алерты | Prometheus и Loki → Alertmanager | Telegram и почта; <http://localhost:9093> |
| Ошибки приложения | GlitchTip | <http://localhost:8002> |

Приложение работает и без мониторинга: это отдельный compose-файл, а интеграции в коде
выключены, пока не заданы их переменные.

## Запуск

Мониторинг накладывается на стек приложения вторым файлом:

```bash
# production
docker compose -f docker-compose.prod.yml -f docker-compose.monitoring.yml up -d
# на Linux-сервере — ещё и метрики контейнеров и самого сервера
docker compose -f docker-compose.prod.yml -f docker-compose.monitoring.yml --profile host up -d
# разработка
docker compose -f docker-compose.yml -f docker-compose.monitoring.yml up -d
```

Переменные (`.env` сервера, образец — `.env.production.example`):

| Переменная | Зачем | По умолчанию |
|---|---|---|
| `GRAFANA_ADMIN_PASSWORD` | пароль пользователя `admin` в Grafana | `admin` — **замените** |
| `TG_BOT_TOKEN`, `TG_BOT_ADMIN_ID` | бот и чат для алертов и для копий обратной связи ([operations.md](operations.md), «Обратная связь») | не заданы: алерты в Telegram не уходят, обратная связь только сохраняется |
| `TG_PROXY_URL` | HTTP-прокси, через который бэкенд и Alertmanager ходят в Telegram, если с сервера он недоступен ([operations.md](operations.md), «Telegram через прокси») | пусто: напрямую |
| `ALERTS_EMAIL` | адреса (через запятую), куда алерты приходят ещё и письмом — независимо от Telegram | пусто: письмом не приходят |
| `ALERTS_DOCS_URL` | куда ведёт «What to do» в алерте: страница `monitoring.md` | с поддоменами — `dev.<домен>/docs/monitoring/` (сайт документации установки); без них — название раздела без ссылки |
| `ALERTS_SMARTHOST`, `ALERTS_SMTP_USERNAME`, `ALERTS_SMTP_PASSWORD`, `ALERTS_MAIL_FROM` | через какой сервер и от кого идут письма с алертами («Почта» ниже) | свой почтовый сервер установки `mail:25`, от `noreply@APP_BASE_DOMAIN` (или `MAIL_FROM`) |
| `APP_ERROR_REPORTING_DSN` | куда бэкенд шлёт свои сбои; деплой вписывает сам | пусто: никуда |
| `APP_FRONTEND_ERROR_REPORTING_DSN` | куда страница шлёт ошибки браузера; деплой вписывает сам, страница получает его при старте контейнера (`/runtime-config.js`), без пересборки | пусто: никуда |
| `GLITCHTIP_ADMIN_EMAIL` | учётная запись для входа в GlitchTip; без неё — `TLS_EMAIL`. Пароль (`GLITCHTIP_ADMIN_PASSWORD`) деплой создаёт и пишет в `.env` сам | — |
| `GLITCHTIP_SECRET_KEY`, `GLITCHTIP_DB_PASSWORD` | секреты GlitchTip | значения для разработки — **замените** |
| `PROMETHEUS_RETENTION`, `LOKI_RETENTION`, `GLITCHTIP_RETENTION_DAYS` | сроки хранения | 15 дней, 336 ч (14 дней), 30 дней |

### Доступ к интерфейсам

Grafana, Prometheus, Alertmanager и GlitchTip публикуются только на `127.0.0.1` сервера.
С рабочего компьютера их открывают через SSH-туннель:

```bash
ssh -L 3000:localhost:3000 -L 9090:localhost:9090 -L 9093:localhost:9093 -L 8002:localhost:8002 user@server
```

Если нужен постоянный доступ — поставьте перед ними свой обратный прокси с TLS и
авторизацией. Открывать эти порты в интернет напрямую нельзя: у Prometheus и Alertmanager
нет входа по паролю, а Alloy и cAdvisor читают сокет Docker.

Когда части установки разнесены по хостам, Grafana, Prometheus и Alertmanager открываются
на `dev.<домен>` (`/grafana/`, `/prometheus/`, `/alertmanager/`) под учётной записью
приложения — для разработчика и root, без отдельных паролей; порты на loopback для этого
не нужны. Настройки — [operations.md](operations.md), «Поддомены».

### Telegram

1. Создайте бота у [@BotFather](https://t.me/BotFather) и запишите токен в `TG_BOT_TOKEN`.
2. Напишите боту любое сообщение (бот не может начать разговор первым) и узнайте свой
   числовой id, например у [@userinfobot](https://t.me/userinfobot); для группы — id
   группы (отрицательное число). Запишите его в `TG_BOT_ADMIN_ID`.
3. Перезапустите Alertmanager: `docker compose ... up -d alertmanager`. В его логе будет
   строка `alerts are sent to: Telegram chat …`.
4. Проверьте доставку тестовым алертом:

   ```bash
   docker compose ... exec alertmanager amtool alert add TestAlert severity=warning \
     --annotation='summary="Test alert"' --annotation='description="Delivery works."' \
     --alertmanager.url=http://localhost:9093
   ```

Одинаковые алерты приходят одним сообщением; критические повторяются каждый час, остальные —
каждые четыре; когда причина исчезла, приходит сообщение `RESOLVED`.

Если с сервера Telegram недоступен (проверка после деплоя пишет `FAIL  telegram: … Network is
unreachable` или `timed out`), бэкенд и Alertmanager ходят в него через прокси на другом
сервере — `TG_PROXY_URL`, [operations.md](operations.md), «Telegram через прокси». Строка в
логе тогда — `… through the proxy host:port`.

### Почта

Алерты приходят и письмом, если в `ALERTS_EMAIL` есть адреса (через запятую) — вместе с
Telegram или вместо него. Письмо и чат независимы: заблокированный Telegram не мешает
письмам, и наоборот. Тема — `[EasyMusic] CRITICAL: <summary>` (или `RESOLVED: …`), тело —
стандартное письмо Alertmanager со ссылками на него.

- **Свой почтовый сервер установки** (`docker-compose.mail.yml`, production) — ничего больше
  задавать не нужно: письма уходят через `mail:25` внутри стека, от `noreply@APP_BASE_DOMAIN`
  (или `MAIL_FROM`), подписанные DKIM, как письма приложения.
- **Другой сервер** (Google и т. п.): `ALERTS_SMARTHOST=smtp.gmail.com:587`,
  `ALERTS_SMTP_USERNAME`, `ALERTS_SMTP_PASSWORD` (пароль приложения) и `ALERTS_MAIL_FROM` —
  адрес этой учётной записи. С учётной записью письма идут только по TLS.
- **Разработка**: `ALERTS_SMARTHOST=mailpit:1025` — письма видны в Mailpit.

После изменения — `docker compose ... up -d alertmanager`; в логе: `alerts are sent to: …,
and mail to …`. Проверка — тем же тестовым алертом, что и для Telegram.

### GlitchTip

**Настраивается первым деплоем сам** (`infra/secrets/first-run.sh`, его вызывает
`release.sh` после `up`). Если в `.env` нет адресов для отчётов:

1. в GlitchTip создаются учётная запись (`GLITCHTIP_ADMIN_EMAIL`, иначе `TLS_EMAIL`; пароль
   создаётся и сохраняется в `.env` как `GLITCHTIP_ADMIN_PASSWORD`), организация и два
   проекта: бэкенд и браузер (`infra/monitoring/glitchtip/bootstrap.py`);
2. оба адреса вписываются в `.env`;
3. бэкенд и фронтенд перезапускаются с ними. Пересборка не нужна: страница получает адрес
   при старте контейнера (`/runtime-config.js`, `frontend/runtime-config.sh`).

Следующие деплои видят адреса в `.env` и ничего не делают. Вручную, то же самое:

```bash
sh infra/secrets/first-run.sh error-reports
```

## Что измеряется

Метрики приложения объявлены в одном файле — `backend/app/core/metrics.py`. Бэкенд отдаёт
их по адресу `/metrics`; gateway этот адрес наружу не проксирует.

| Метрика | Что показывает |
|---|---|
| `http_requests_total{method,route,status}` | запросы; `route` — шаблон маршрута, а не путь |
| `http_request_duration_seconds{method,route}` | время ответа |
| `easymusic_http_requests_in_progress` | запросы в работе сейчас |
| `easymusic_build_info{version}` | какой релиз запущен |
| `easymusic_db_pool_connections{state}` | соединения пула БД: `checked_out`, `idle`, `overflow` |
| `easymusic_mail_sent_total{result}` | письма: `ok`, `failed` |
| `easymusic_auth_logins_total{result}` | входы по исходу: `ok`, `invalid_credentials`, `email_not_verified`, … |
| `easymusic_auth_registrations_total{role}` | регистрации |
| `easymusic_auth_registrations_expired_total` | регистрации, удалённые из-за того, что по ссылке не перешли |
| `easymusic_auth_guests_total{event}` | гости (общедоступные уроки без аккаунта): `created`, `merged` — перешли в аккаунт при входе, `expired` — удалены за неиспользованием |
| `easymusic_attempts_finished_total{kind,passed}` | завершённые практики и тесты |
| `easymusic_authoring_validation_seconds`, `easymusic_authoring_validations_waiting` | проверка черновиков учителей: время и очередь |
| `easymusic_content_cache_events_total{event}` | попадания и промахи кэша контента |

В метках нет идентификаторов пользователей, курсов и попыток: число рядов не растёт вместе с
данными. Это проверяют тесты.

Кроме них: PostgreSQL (`pg_*`, `postgres-exporter`), gateway (`nginx_*`), контейнеры и
сервер (`container_*`, `node_*` — с профилем `host`), сами инструменты мониторинга и
сертификат gateway (`easymusic_tls_*` — срок действия, исход последнего обращения к центру сертификации; их отдаёт сервис `certs`), резервные копии (`easymusic_backup_*` — время, размер и исход последней копии каждой базы; их
отдаёт контейнер `backup`, если стек запущен с `docker-compose.backup.yml`).

**Несколько процессов.** При `WEB_CONCURRENCY > 1` опрос попадает в случайный процесс.
Поэтому в production задан `PROMETHEUS_MULTIPROC_DIR` (каталог на tmpfs): процессы пишут
туда, а `/metrics` отдаёт сумму. Каталог должен быть пуст при старте контейнера — tmpfs это
обеспечивает.

### Дашборды

- **Application** — запросы, ошибки, задержки по маршрутам и репликам; входы, регистрации,
  завершённые тесты; почта, пул БД, кэш, проверка черновиков; ошибки бэкенда из логов.
- **Infrastructure** — PostgreSQL, резервные копии, gateway, контейнеры и сервер, состояние
  самого мониторинга.
- **Logs** — поиск по логам: сервис, уровень, текст или id запроса; медленные и упавшие запросы.

Дашборды лежат в репозитории (`infra/monitoring/grafana/dashboards/*.json`) и в браузере не
правятся. Их пишет генератор:

```bash
python infra/monitoring/grafana/build_dashboards.py          # записать файлы
python infra/monitoring/grafana/build_dashboards.py --check  # проверить, что файлы актуальны
```

## Логи

Все контейнеры пишут в stdout; Alloy забирает логи контейнеров **этого** compose-проекта и
отправляет в Loki. Хранятся 14 дней (`LOKI_RETENTION`).

- **Бэкенд** пишет по одному JSON-объекту на строку: `ts`, `level`, `logger`, `msg`,
  `request_id`; у строки запроса ещё `method`, `path` (без строки запроса), `route`,
  `status`, `duration_ms`, `user_id`. Пароли, токены и e-mail в логи не попадают.
- **Gateway** пишет запросы тоже в JSON, с тем же `request_id` и адресом реплики
  (`upstream`), которая ответила.

**Найти один запрос.** У каждого ответа есть заголовок `X-Request-ID`. Впишите его значение
в поле «Text or request id» дашборда Logs — увидите строку gateway и строку бэкенда. Тот же
id стоит в отчёте GlitchTip (тег `request_id`).

Метки в Loki: `service`, `container`, `level`, `logger`. Остальное — поля строки; примеры
запросов:

```logql
{service="backend", level="ERROR"}
{service="backend", logger="app.http"} | json | duration_ms > 1000
{service=~"backend|gateway"} |= "0f3c…"          # один запрос по id
{service="backend"} | json | user_id = "…"        # всё, что делала учётная запись
```

## Ошибки приложения

GlitchTip получает то, чего код не ожидал: необработанные исключения бэкенда, ответы 5xx и
ошибки JavaScript в браузере. Одинаковые ошибки он складывает в одну запись со счётчиком.

- Отказы «по делу» (неверный пароль, чужая страница, черновик не прошёл проверку — всё, что
  отвечает 4xx) ошибками не считаются и не отправляются.
- В отчёте есть: исключение со стеком, маршрут, релиз, id запроса, id и роль учётной записи.
- В отчёте нет: заголовка `Authorization`, cookies, тел и строк запросов, e-mail, значений
  локальных переменных, того, что вводили в формы.
- Браузер отправляет отчёты на адрес самого приложения (`/api/<номер проекта>/envelope/`),
  gateway передаёт их в GlitchTip. Политика CSP при этом не меняется.

Если страница упала, человек видит сообщение с кнопкой «Обновить страницу» вместо пустого
экрана; рамка приложения с навигацией остаётся.

В коде SDK знают два файла: `backend/app/core/error_reporting.py` и
`frontend/src/shared/lib/errorReporting.ts`. Замена трекера — правка этих двух файлов.

## Алерты

| Алерт | Важность | Когда срабатывает |
|---|---|---|
| `AllBackendsDown` | критический | ни одна реплика бэкенда не отвечает минуту |
| `BackendDown` | предупреждение | реплика не отвечает две минуты |
| `GatewayDown` | критический | gateway не отвечает минуту |
| `PostgresDown` | критический | база или её экспортёр не отвечают минуту |
| `HighErrorRate` | критический | больше 5 % запросов заканчиваются 5xx в течение 5 минут |
| `HighLatency` | предупреждение | p95 времени ответа больше секунды в течение 10 минут |
| `DbPoolExhausted` | предупреждение | у реплики 5 минут нет свободных соединений с базой |
| `DbConnectionsNearLimit` | предупреждение | занято больше 80 % `max_connections` |
| `MailFailing` | критический | письма не уходят |
| `BackupTooOld` | критический | новейшей копии базы больше двух интервалов копирования |
| `BackupFailed` | предупреждение | последняя попытка сделать копию базы не удалась |
| `LoginFailureSpike` | предупреждение | больше 50 неверных паролей за 10 минут |
| `ErrorLogBurst` | предупреждение | больше 10 строк `ERROR` за 5 минут |
| `MigrationFailed` | критический | миграция базы завершилась ошибкой |
| `DiskSpaceLow` | предупреждение | свободно меньше 15 % диска (профиль `host`) |
| `MemoryLow` | предупреждение | доступно меньше 10 % памяти (профиль `host`) |
| `ContainerRestarting` | предупреждение | контейнер перезапустился больше двух раз за 15 минут (профиль `host`) |
| `MonitoringTargetDown` | предупреждение | не отвечает часть самого мониторинга |

Правила: `infra/monitoring/prometheus/rules/` и `infra/monitoring/loki/rules/`.

### Что делать

<a id="backend-down"></a>
**Бэкенд не отвечает** (`BackendDown`, `AllBackendsDown`). `docker compose ... ps backend`
и `logs --tail 100 backend`. Частые причины: реплика не стартовала (в логе
`Application startup failed` — смотрите строку выше: база недоступна, нет root и не заданы
`APP_ROOT_*`, не применена миграция); контейнер убит по памяти (`docker inspect`,
`OOMKilled`). Одна упавшая реплика пользователей не задевает: gateway шлёт запросы остальным.

<a id="gateway-down"></a>
**Gateway не отвечает** (`GatewayDown`). `logs gateway`: ошибка конфигурации после правки
`infra/gateway/*.conf` (проверьте `nginx -t`), занятый порт, не стартовавший фронтенд, от
которого gateway зависит.

<a id="postgres-down"></a>
**PostgreSQL не отвечает** (`PostgresDown`). `logs db`. Закончился диск — самая частая
причина; затем `DiskSpaceLow` и раздел про диск. Если жива база, но не экспортёр —
приложение работает, чините `postgres-exporter`.

<a id="high-error-rate"></a>
**Много ошибок 5xx** (`HighErrorRate`). Дашборд Application → «Server errors by route»: какой
маршрут. Затем GlitchTip — там исключение со стеком, или Logs → «Failed requests». Если
началось после выкатки — откатите релиз.

<a id="high-latency"></a>
**Медленные ответы** (`HighLatency`). Application → «Slowest routes». Если медленно всё —
смотрите «Database pool» (нет свободных соединений) и Infrastructure (CPU, память, диск).
Если один маршрут — Logs → «Slow requests» покажет, какие запросы.

<a id="db-connections"></a>
**Соединения с базой** (`DbPoolExhausted`, `DbConnectionsNearLimit`). Всего соединений =
реплики × `WEB_CONCURRENCY` × (`APP_DB_POOL_SIZE` + `APP_DB_MAX_OVERFLOW`); это должно быть
меньше `max_connections` PostgreSQL. Либо увеличьте пул, либо уменьшите число процессов,
либо поставьте PgBouncer. Пул, занятый целиком при малой нагрузке, — признак запроса,
который держит соединение: ищите медленные маршруты.

<a id="mail-failing"></a>
**Письма не уходят** (`MailFailing`). Без письма с подтверждением никто не может войти.
`logs backend | grep "could not send mail"`: неверные `APP_SMTP_*`, отозванный пароль
приложения Google, закрытые исходящие порты 587/465 у хостинга. После исправления root
получит письмо заново командой `python -m scripts.root confirm`.

<a id="mail-queue"></a>
**Письма застряли в очереди** (`MailQueueStuck`). Свой почтовый сервер
(`docker-compose.mail.yml`) принял письма, но не может их передать: серверы получателей
отказывают или недоступны. Postfix пытается снова несколько дней, но люди ждут сейчас.
`logs mail` покажет ответ получателя (`status=deferred` и причина). Обычные причины:
хостинг закрыл исходящий порт 25; у IP нет обратной записи (PTR) или она не совпадает с
`mail.<домен>`; нет или неверны SPF и DKIM в DNS (`exec mail /bin/sh
/usr/local/lib/mail/entrypoint.sh dns` — какие должны быть); адрес попал в чёрный список
(проверить на mxtoolbox.com). Очередь: `exec mail postqueue -p`; отправить сейчас:
`exec mail postqueue -f`. Порядок — [operations.md](operations.md#почта).

<a id="backup-failing"></a>
**Нет свежей копии базы** (`BackupTooOld`, `BackupFailed`). Данные целы, но при аварии
потеряется больше, чем должно. `logs backup` покажет причину: недоступно хранилище, отозван
ключ, кончилось место в бакете, база не отвечает. Сервис сам повторяет попытку каждые
`BACKUP_RETRY_MINUTES`; проверить вручную — `run --rm backup once`. `BackupTooOld` срабатывает
и тогда, когда контейнер `backup` остановлен: его последние показания помнятся неделю. Счёт
идёт по базе, а не по контейнеру: после деплоя у нового контейнера другой адрес, и
показания прежнего, застывшие на его последней копии, тревоги не поднимают. Если
копии отключены намеренно, заглушите алерт в Alertmanager. Порядок восстановления —
[operations.md](operations.md#резервные-копии).

Что с копиями на самом деле (на сервере, в каталоге установки):

```bash
docker compose ps -a backup                      # один контейнер, Up
docker compose logs --tail 50 backup             # copied easymusic to s3://… — или причина
docker compose exec backup /bin/sh /usr/local/lib/backup/entrypoint.sh check
docker compose run --rm backup list | tail -n 3  # три последние копии в бакете
```

<a id="certificate-failing"></a>
**Сертификат не выпущен или не продлевается** (`CertificateNotIssued`,
`CertificateExpiresSoon`). В первом случае gateway работает на собственном сертификате,
которому браузеры не верят; во втором до конца действующего осталось меньше двух недель.
`logs certs` покажет ответ центра сертификации. Обычные причины: имя не указывает на этот
сервер, порт 80 закрыт снаружи (проверка идёт по HTTP), превышен лимит выпусков у Let's
Encrypt, потерян том `tls-account`. Состояние: `exec certs /bin/sh
/usr/local/lib/tls/entrypoint.sh status`; попытка сейчас: тот же скрипт с `renew-now`.
Порядок — [operations.md](operations.md#tls).

<a id="login-failures"></a>
**Много неверных паролей** (`LoginFailureSpike`). Возможен подбор. Gateway уже ограничивает
частоту входов с одного адреса (`AUTH_RATE_LIMIT`); в логах gateway видно, с каких адресов
идут запросы к `/api/v1/auth/login` (поле `client`). При необходимости закройте адрес на
уровне сервера.

<a id="error-logs"></a>
**Ошибки в логе** (`ErrorLogBurst`). Logs → `{service="backend", level="ERROR"}`; то же,
сгруппированное, — в GlitchTip.

<a id="migration-failed"></a>
**Миграция не прошла** (`MigrationFailed`). `logs migrate`. Новый бэкенд не стартует, пока
миграция не завершится успешно; прежние реплики продолжают работать. Исправьте причину и
запустите `docker compose ... run --rm migrate`. Про порядок миграций — operations.md.

<a id="disk-space"></a>
**Мало места на диске** (`DiskSpaceLow`). `docker system df`: старые образы и кэш сборки
(`docker image prune`, `docker builder prune`). Затем тома: логи Loki и метрики Prometheus
ограничены сроками хранения, база приложения — нет.

<a id="memory"></a>
**Мало памяти** (`MemoryLow`). Infrastructure → «Memory by service»: кто растёт. Сам
мониторинг занимает около 1–1,5 ГБ; на маленьком сервере можно не запускать GlitchTip или
сократить сроки хранения.

<a id="container-restarting"></a>
**Контейнер перезапускается** (`ContainerRestarting`). `logs --tail 200 <сервис>` и
`docker inspect <контейнер>` (код выхода, `OOMKilled`).

<a id="monitoring-down"></a>
**Часть мониторинга не отвечает** (`MonitoringTargetDown`). Приложение при этом работает, но
вы видите не всё. `logs <сервис>`; у Loki и Prometheus частая причина — закончился диск.

## Как расширять

**Метрика.** Объявить в `backend/app/core/metrics.py` (имя с префиксом `easymusic_`, метки только из
ограниченных множеств), увеличить в коде модуля, показать на дашборде или в алерте — тест
`tests/test_monitoring.py` не пропустит метрику, на которую никто не смотрит.

**Панель или дашборд.** Правка `infra/monitoring/grafana/build_dashboards.py` и запуск
генератора. Тест проверит, что каждая метрика в запросах кем-то отдаётся.

**Алерт.** Правило в `infra/monitoring/prometheus/rules/` (или `loki/rules/` — по логам) с
`severity`, `summary`, `description`, `runbook`; тест правила в
`infra/monitoring/prometheus/tests/`; строка в таблице и раздел «что делать» здесь.

**Другой получатель алертов.** Ещё одна функция в `infra/monitoring/alertmanager/start.sh`
рядом с `telegram` и `email` (дописывает свой `*_configs` к получателю `team`), её
переменные в `docker-compose.monitoring.yml` и проверка в `alertmanager/test.sh`.

## Проверка конфигурации

```bash
P="$(pwd)/infra/monitoring"
docker run --rm -v "$P/prometheus:/etc/prometheus:ro" --entrypoint promtool prom/prometheus:v3.5.0 \
  check config /etc/prometheus/prometheus.yml
docker run --rm -v "$P/prometheus:/etc/prometheus:ro" --entrypoint promtool prom/prometheus:v3.5.0 \
  test rules /etc/prometheus/tests/application_test.yml
sh infra/monitoring/alertmanager/test.sh   # конфигурация Alertmanager для каждого получателя
docker run --rm -v "$P/alloy:/etc/alloy:ro" grafana/alloy:v1.10.2 fmt /etc/alloy/config.alloy
cd backend && pytest tests/test_monitoring.py tests/core/test_metrics.py tests/core/test_error_reporting.py
```

То же делает CI (job `monitoring`). Работу стека целиком проверяет `scripts/monitoring_smoke.py`:

```bash
python backend/scripts/monitoring_smoke.py     # при поднятом стеке приложения с мониторингом
```

## Ресурсы и ограничения

### Процессор

Мониторинг наблюдает за приложением и не должен отбирать у него сервер, поэтому у каждого
его сервиса есть жёсткая доля процессора (`cpus` в `docker-compose.monitoring.yml`).
Сервис, дошедший до своей доли, замедляется, но не останавливается.

| Настройка | По умолчанию | Кому |
|---|---|---|
| `MONITORING_CPUS_LARGE` | `0.15` ядра | Prometheus, Grafana, Loki, GlitchTip и его обработчик |
| `MONITORING_CPUS_MEDIUM` | `0.10` | Alloy, cAdvisor, база GlitchTip |
| `MONITORING_CPUS_SMALL` | `0.05` | экспортёры PostgreSQL, nginx и узла, Alertmanager, кэш GlitchTip |

В сумме это 1,3 ядра на весь мониторинг в худшем случае — 65 % сервера с двумя ядрами;
вместе с приложением в покое остаётся ниже 80 %. В обычной работе мониторинг занимает
несколько процентов одного ядра, доли — это потолок на случай, когда инструменту плохо.
На сервере побольше доли стоит поднять: Grafana с долей 0,15 открывает тяжёлый дашборд
заметно медленнее. Разовая миграция GlitchTip ограничена половиной ядра.

Кроме потолка уменьшена сама работа:

- Prometheus опрашивает цели раз в 30 секунд, а cAdvisor и node-exporter — раз в минуту;
  правила считаются раз в минуту. Алерты ждут не меньше пяти минут, так что на них это не
  влияет; самый мелкий шаг графика в Grafana — минута.
- cAdvisor смотрит на контейнеры раз в 30 секунд, ищет новые раз в две минуты и собирает
  только процессор и память контейнеров: остальные группы метрик (диск, сеть, процессы,
  планировщик и другие) выключены, на дашбордах и в алертах их нет.

Если мониторинг всё равно нагружает сервер, первым делом посмотрите, кто именно, и хватает
ли памяти — нехватка памяти выглядит как занятый процессор (система уходит в подкачку), и
доли от неё не спасают:

```bash
docker stats --no-stream      # процессор и память по контейнерам
free -m                       # занята ли подкачка
```

Самые тяжёлые части можно не запускать: cAdvisor и node-exporter включаются только профилем
`host`, а без GlitchTip (пять контейнеров, около 400 МБ) остаются метрики, логи и алерты.

### Остальное

- GlitchTip — это три контейнера (страницы, обработчик и разовая миграция), своя база и кэш.
- Весь стек занимает около 1–1,5 ГБ памяти: на сервере с 2 ГБ ему тесно рядом с приложением. Он рассчитан на один сервер: Loki и Prometheus
  хранят данные на локальном томе и не масштабируются горизонтально.
- cAdvisor и node-exporter (профиль `host`) полезны на Linux-сервере; на Docker Desktop они
  видят виртуальную машину, а не компьютер.
- Сокет Docker смонтирован в Alloy и cAdvisor только на чтение, но это всё равно доступ к
  метаданным всех контейнеров сервера.
- Процесс бэкенда, убитый без завершения (OOM), оставляет свои gauge-метрики в общем каталоге
  до перезапуска контейнера; счётчики от этого не страдают.
- Трассировки запросов нет: сервис один, а `request_id` связывает gateway, бэкенд и отчёт об
  ошибке.
