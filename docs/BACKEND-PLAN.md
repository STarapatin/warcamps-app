# WarCamps — бэкенд и инфраструктура: план вех

Документ фиксирует **итерации** после появления Docker-стека и минимального API. Детали UI — в [DESIGN-SYSTEM.md](../web/docs/DESIGN-SYSTEM.md).

---

## 0. Текущее состояние (итерация «Docker + каркас API»)

- **Compose**: `compose.yaml` + `compose.dev.yaml` (локалка) / `compose.prod.yaml` (прод).
- **Сервисы**: PostgreSQL 16, Redis 7, **warcamps-api** (FastAPI, Python 3.12, Uvicorn), **web** (Next.js 16, `output: "standalone"`).
- **API**: `GET /health` (жив), `GET /ready` (проверка БД, 503 если недоступна).
- **Сеть**: `api` и `web` в одной bridge-сети; БД/Redis без публикации портов в базовом файле (в деве порты 5432/6379 проброшены на хост).

### Команды

Полный справочник и обёртки `./scripts/*.sh` — [DEV-COMMANDS.md](./DEV-COMMANDS.md).

```bash
# Только проверить конфиг
docker compose -f compose.yaml -f compose.dev.yaml config

# Локалка: API — Python-образ + том ./backend:/app и uvicorn --reload; web — npm в Dockerfile.dev
docker compose -f compose.yaml -f compose.dev.yaml up --build

# Прод-сборка локально (без hot reload)
docker compose -f compose.yaml -f compose.prod.yaml up -d --build
```

Прод: задать `NEXT_PUBLIC_API_URL` при сборке web (реальный публичный URL API).

```bash
NEXT_PUBLIC_API_URL=https://api.example.com docker compose -f compose.yaml -f compose.prod.yaml up -d --build
```

### Безопасность

Пароли Postgres в `compose.yaml` — **только для демо**. В проде: секреты оркестратора, отдельный `POSTGRES_PASSWORD`, не коммитить `.env` с реальными значениями.

---

## Веха 1 — Схема БД и миграции ✅ (база)

- **SQLAlchemy 2** (модели в `backend/app/models.py`) + **Alembic**: ревизии в `backend/alembic/versions/`.
- Таблицы: **`users`** (`steam_id` unique), **`sessions`** (FK на users), **`audit_log`**.
- Локально: из `backend/` с заданным `DATABASE_URL` — `alembic upgrade head` (или полагаться на автозапуск при старте Uvicorn).
- При старте API выполняется **`alembic upgrade head`** (идемпотентно), если задан `DATABASE_URL`.
- Образ API копирует `alembic.ini` и каталог `alembic/` для прод-контейнера.

**Критерий готовности**: чистая БД поднимается миграциями до актуальной схемы без ручного SQL — выполнено.

---

## Веха 2 — Конфиг и observability ✅ (база)

- **`app/config.py`**: `pydantic-settings` + `Settings`, единая точка чтения env (`NODE_ENV` или `ENVIRONMENT` как алиас).
- **Поля**: `PORT`, `HOST`, `DATABASE_URL`, `REDIS_URL`, `JWT_SECRET`, `CORS_ORIGINS`, `LOG_LEVEL`, `API_PUBLIC_URL`, `WEB_APP_ORIGIN`, опционально `STEAM_WEB_API_KEY`.
- **Production**: обязательны `DATABASE_URL`, `JWT_SECRET` (≥32), непустой `CORS_ORIGINS`, `API_PUBLIC_URL`, `WEB_APP_ORIGIN`; иначе приложение не стартует.
- **Development**: при пустом `CORS_ORIGINS` middleware CORS не подключается (в `compose.yaml` для API заданы типичные localhost origin).
- **Uvicorn**: уровень логов из `LOG_LEVEL` или по умолчанию `info`/`debug` от режима.
- **`compose.yaml`**: API в `NODE_ENV=development` для демо-стека без секретов; **`compose.prod.yaml`** задаёт `production` + секреты из `.env`; **`compose.dev.yaml`** переопределяет URL при необходимости.
- `/v1/version` отдаёт `{"version": ...}` (`GIT_COMMIT_SHA` / `GIT_SHA` или строка `dev`).

**Критерий готовности**: при неверном env — падение с понятным списком полей — выполнено. OpenTelemetry — позже по необходимости.

---

## Веха 3 — Аутентификация (Steam / сессии) ✅ (база)

- **Steam OpenID 2.0**: `GET /v1/auth/steam` → Valve → `GET /v1/auth/steam/callback` → `check_authentication`, извлечение `steamId64`.
- **Пользователь**: upsert в `users` по `steam_id`.
- **Сессия**: случайный токен в httpOnly cookie **`wc_session`**, в БД — **SHA-256** в `sessions.token_hash`; срок ~30 суток.
- **CSRF**: `state` + cookie **`wc_steam_state`**; куда вернуться после входа — query **`?next=`** + cookie **`wc_steam_next`** (только path, начинается с `/`).
- **`POST /v1/auth/logout`** — снимает cookie и строку сессии в БД.
- **`GET /v1/me`** — профиль по `wc_session` (401 без сессии).
- **Конфиг**: `API_PUBLIC_URL`, `WEB_APP_ORIGIN`, опционально `WEB_APP_AUTH_SUCCESS_PATH` (дефолт `/account`); в production задаются явно (см. `loadConfig`).
- **Фронт** (`/auth/steam`): при `NEXT_PUBLIC_API_URL` основная кнопка ведёт на `{API}/v1/auth/steam?next=…`; ошибки Steam — query `error` на `/auth/steam`.
- **Cookies**: httpOnly, `Secure` в production; `JWT_SECRET` используется для жёстких проверок env в production (подпись cookie — по мере необходимости).

**Дальше**: профиль из Steam Web API (`display_name`, аватар), Redis для сессий, защита админки через роли на API вместо cookie Next.

**Критерий готовности**: после входа можно вызвать `GET /v1/me` с `credentials: 'include'` с фронта на тот же хост/доменную схему, что и API — выполнено для локалки (`localhost` + разные порты в большинстве браузеров).

---

## Веха 4 — Магазин и заказы

- Сущности: `kits` (или синхронизация с существующим JSON), `orders`, `order_lines`, статусы оплаты.
- Webhook платёжки (Stripe и т.д.) — отдельный route + идемпотентность.
- Связка заказ ↔ Steam ID ↔ сервер выдачи.

**Критерий готовности**: оформление заказа создаёт запись в БД; тестовый webhook меняет статус.

---

## Веха 5 — Контент (блог / новости)

- CRUD или минимум `GET` списка и `GET` по slug из БД; локали `ru`/`en`.
- Админка: сохранение черновиков через API вместо демо-флеша.

**Критерий готовности**: главная и `/blog` читают данные из API (с fallback или полным переключением).

---

## Веха 6 — Сервера и статус

- Таблица серверов + опциональный воркер/крон: опрос RCON или внешнего API → кэш в Redis.
- Публичный `GET /servers` для фронта; обновление плашки online на основе факта, а не env.

**Критерий готовности**: фронт берёт список серверов и online из API.

---

## Веха 7 — Поддержка и уведомления

- Тикеты с формы `/support`; очередь для админки.
- Опционально: очередь (BullMQ на Redis) для писем/Discord webhook.

**Критерий готовности**: создание тикета сохраняется; в админке список (хотя бы read-only).

---

## Веха 8 — Прод-эксплуатация

- Reverse proxy (Caddy/Traefik/Nginx): TLS, `web` + `api` на поддоменах.
- Бэкапы Postgres, политика хранения.
- `sitemap`/`robots` с учётом локалей.

---

*Порядок вех 3–7 можно частично параллелить (разные люди), но миграции и конфиг (1–2) лучше закрыть в первую очередь.*
