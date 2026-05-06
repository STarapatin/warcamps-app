# WarCamps — команды разработки

Краткий справочник для ежедневной работы: Docker Compose, фронт на хосте, миграции, прод. Детали бэкенда — [BACKEND-PLAN.md](./BACKEND-PLAN.md), бэклог — [DEVELOPMENT-PLAN.md](./DEVELOPMENT-PLAN.md).

## Быстрый старт (Docker, локалка)

Если меняли **`backend/requirements.txt`**, пересоберите образ **`api`** (старый образ без новых пакетов даёт `ModuleNotFoundError` при старте — весь API, включая Steam, не поднимется):

```bash
docker compose -f compose.yaml -f compose.dev.yaml build api && docker compose -f compose.yaml -f compose.dev.yaml up -d api
```

1. Скопируйте при необходимости `.env.example` → `.env` в **корне репозитория** (Compose подхватывает переменные).
2. Один раз установите зависимости фронта на хосте (том `node_modules` в dev-образе опирается на локальный lockfile):

   ```bash
   ./scripts/web-install.sh
   ```

3. Поднимите стек с hot reload:

   ```bash
   ./scripts/dev-up.sh
   ```

4. Откройте сайт: [http://localhost:3000](http://localhost:3000), API: [http://localhost:4000/health](http://localhost:4000/health).

**Важно:** открывайте сайт и задавайте `NEXT_PUBLIC_API_URL` с **одним и тем же loopback-именем** (`localhost` или `127.0.0.1`), иначе cookie сессии Steam не попадёт в запросы к API. Подробнее — комментарии в `web/src/lib/steam-session.ts`.

**Compose для `web` (dev):** репозиторий в **`/workspace`**, приложение Next — **`/workspace/web`**; зависимости в именованном томе **`web_dev_node_modules`** (не путать с `./web/node_modules` на хосте). После изменений **`web/package.json`**: `docker compose -f compose.yaml -f compose.dev.yaml exec web npm ci`. Если контейнер **web** не запущен: `docker compose -f compose.yaml -f compose.dev.yaml run --rm web npm ci` (тот же том). Первый подъём после пустого тома: сначала **`run … npm ci`**, затем **`up`** — иначе в логах будет **`next: not found`**. Образ **`web` без Playwright;** из админки при необходимости запускается только **`wiki-catalog`** (community-каталог). Обход Cloudflare/HTML — локально: **`tools/rust-wiki-mirror`** (`pip install -r tools/rust-wiki-mirror/requirements.txt`, **`playwright install chromium`**, затем **`./tools/rust-wiki-mirror/run.sh login`**).

**Rust Wiki (локально на ПК):** **`tools/rust-wiki-mirror`** — Playwright, сессия в **`tools/rust-wiki-mirror/.cache/storage-state.json`**, вывод в **`tools/rust-wiki-mirror/out/`**, публикация в **`web/public/data/rust-wiki/`**. Системный Chrome: **`PLAYWRIGHT_CHROME_CHANNEL=chrome`**. Старт из **корня репозитория**: **`./tools/rust-wiki-mirror/run.sh all --repo "$(pwd)"`** (флаг **`--repo`** — именно корень монорепо; из подкаталога зеркала: **`--repo "$(cd ../.. && pwd)"`**). При **403** на `ru-wiki`: **`run.sh fetch --headed`** / **`run.sh all … --headed-fetch`**, повторный **`run.sh login`**, переменные **`RUST_WIKI_FETCH_MAX_RETRIES`**, **`RUST_WIKI_403_BACKOFF_MS`**, **`RUST_WIKI_DELAY_MS_MIN`/`MAX`**, **`RUST_WIKI_RU_DELAY_MULT`**. Импорт в БД: **`cd backend && PYTHONPATH=. python3 scripts/import_rust_wiki_data.py`** (или **`./scripts/rust_wiki_data_refresh.sh`** после зеркала).

**Rust Wiki / предметы без RU-HTML:** **`scripts/rust_items_ingest/ingest.py`** (httpx) читает **`web/public/data/rust-wiki/source/community-item-names-en.raw.json`**, скачивает PNG в **`web/public/data/rust-wiki/icons/`**, обновляет **`items.catalog.json`**, пишет **`items.export.ndjson`** (строка JSON на предмет для импорта в свою БД) и manifest — см. `--help**. Пример: **`docker compose -f compose.yaml -f compose.dev.yaml exec api python3 /workspace/scripts/rust_items_ingest/ingest.py`**.

После миграции **0016** каталог можно **загрузить в Postgres** из **`items.catalog.json`** (поля EN/RU + категория по эвристике). Обычный апдейт после зеркала: **`./scripts/rust_wiki_data_refresh.sh`** (derived JSON + синк в БД; при остановленном compose задайте **`DATABASE_URL`**). Вручную: **`docker compose -f compose.yaml -f compose.dev.yaml exec api bash -lc \"cd /app && PYTHONPATH=/app python3 scripts/import_rust_wiki_data.py\"`**. Чтение: **`GET /v1/rust-catalog/categories`** и **`GET /v1/rust-catalog/items`** (опционально `?category=ranged`, `?q=rifle`).

---

## Скрипты `./scripts/*.sh`

Все пути — от **корня репозитория**. Скрипты используют `bash`, `set -euo pipefail` и `docker compose`.

| Скрипт | Назначение |
|--------|------------|
| `dev-up.sh` | `compose.yaml` + `compose.dev.yaml` → `up --build` (аргументы пробрасываются, напр. `-d`) |
| `dev-down.sh` | `down` для dev-стека |
| `dev-ps.sh` | Статус контейнеров |
| `dev-logs.sh` | `logs -f`; опционально имя сервиса: `./scripts/dev-logs.sh api` |
| `dev-config.sh` | Проверка `compose config` без запуска |
| `dev-migrate.sh` | `alembic upgrade head` внутри сервиса `api` |
| `dev-shell-api.sh` | `sh` в контейнере `api` |
| `dev-shell-web.sh` | `sh` в контейнере `web` |
| `dev-shell-db.sh` | `psql` в `db` (пользователь `warcamps`) |
| `db-dump.sh` | Выгрузка Postgres в SQL (по умолчанию `./backups/db-YYYYmmdd-HHMMSS.sql`) |
| `db-import.sh` | Импорт SQL/SQL.GZ дампа в Postgres (`ON_ERROR_STOP=1`) |
| `web-install.sh` | `npm ci` в `./web` на хосте |
| `web-build.sh` | `npm run build` в `./web` |
| `web-lint.sh` | `npm run lint` в `./web` |
| `verify-local.sh` | `compose config` (dev) + `web` production build |
| `prod-up.sh` | Прод-стек: `up -d --build` (требуется `.env`) |
| `prod-down.sh` | Остановка прод-стека |
| `rust_wiki_data_refresh.sh` | Rust Wiki: `items.catalog.json` + derived calc JSON + `entities-index` + **`sync_rust_catalog`** в Postgres (`SKIP_DB=1`, `WITH_COMMUNITY_INGEST=1` — см. шапку скрипта) |
| `rust_catalog_full_pipeline.sh` | Только community ingest (иконки) + синк каталога в Postgres без шагов Node выше |

Сделать исполняемыми один раз:

```bash
chmod +x scripts/*.sh scripts/lib/common.sh
```

Примеры дампа/восстановления:

```bash
# Дамп в файл по умолчанию (./backups/...)
./scripts/db-dump.sh

# Дамп в конкретный путь
./scripts/db-dump.sh ./backups/pre-release.sql

# Импорт SQL
./scripts/db-import.sh ./backups/pre-release.sql

# Импорт сжатого файла
./scripts/db-import.sh ./backups/pre-release.sql.gz
```

На некоторых системах `common.sh` не обязан быть executable (он только подключается через `source`).

---

## Эквиваленты вручную (Docker Compose)

```bash
# Dev: поднять
docker compose -f compose.yaml -f compose.dev.yaml up --build

# Dev: фон
docker compose -f compose.yaml -f compose.dev.yaml up -d --build

# Проверка конфига
docker compose -f compose.yaml -f compose.dev.yaml config

# Миграции (api уже запущен)
docker compose -f compose.yaml -f compose.dev.yaml exec api alembic upgrade head
```

Прод (после настройки `.env`):

```bash
docker compose -f compose.yaml -f compose.prod.yaml up -d --build
```

Сборка web с публичным URL API для браузера:

```bash
NEXT_PUBLIC_API_URL=https://api.example.com docker compose -f compose.yaml -f compose.prod.yaml up -d --build
```

---

## API без Docker (опционально)

Из каталога `backend/` с установленными зависимостями и переменной `DATABASE_URL` (например на `127.0.0.1:5432`, если Postgres проброшен из `compose.dev.yaml`):

```bash
cd backend
pip install -r requirements.txt
export DATABASE_URL=postgresql://warcamps:warcamps@127.0.0.1:5432/warcamps
uvicorn app.main:app --reload --host 0.0.0.0 --port 4000
```

Миграции вручную:

```bash
cd backend && alembic upgrade head
```

---

## Фронт без Docker (опционально)

```bash
cd web
npm ci
npm run dev
```

Задайте в `.env.local` минимум `NEXT_PUBLIC_API_URL=http://localhost:4000` (согласуйте хост с тем, как открываете сайт в браузере).

---

## Stripe (локальная отладка webhook)

Полный чеклист тест/прод: **[STRIPE-SETUP.md](./STRIPE-SETUP.md)**.

CLI Stripe пересылает события на ваш API:

```bash
stripe listen --forward-to localhost:4000/v1/webhooks/stripe
```

Секрет из вывода команды положите в `STRIPE_WEBHOOK_SECRET` для сервиса `api` (через `.env` или override в compose).

Ключи Stripe/YooKassa также можно задать из админки: `/admin/settings` → блок `Платёжные провайдеры` (сохранение в `app_secrets`).

---

## YooKassa (локальная отладка webhook)

Endpoint в API: `POST /v1/webhooks/yookassa`.

Для теста выставьте:

- `YOOKASSA_SHOP_ID`
- `YOOKASSA_SECRET_KEY`
- `YOOKASSA_WEBHOOK_SECRET` (опционально, если хотите проверку заголовка `x-yookassa-webhook-token`)
- `YOOKASSA_USD_TO_RUB_RATE` (курс конвертации для checkout)

Подробно: [YOOKASSA-SETUP.md](./YOOKASSA-SETUP.md).

---

## Полезные URL

| URL | Описание |
|-----|----------|
| `GET /health` | Liveness API |
| `GET /ready` | Готовность (БД) |
| `GET /v1/version` | Версия / git SHA |

---

## Структура скриптов

- `scripts/lib/common.sh` — общие функции `compose_dev`, `compose_prod`, `compose_base` (ожидает переменную `REPO_ROOT` до `source`).

Новые команды лучше добавлять отдельными файлами в `scripts/` и при необходимости расширять `common.sh`.
