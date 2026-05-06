# WarCamps — план разработки (бэклог)

Файл фиксирует **приоритеты после готового дизайна**: убираем заглушки и подключаем реальный функционал. Детали инфраструктуры и уже сделанного — в [BACKEND-PLAN.md](./BACKEND-PLAN.md), UI — в [web/docs/DESIGN-SYSTEM.md](../web/docs/DESIGN-SYSTEM.md). **Команды разработки и скрипты** — [DEV-COMMANDS.md](./DEV-COMMANDS.md).

**Принцип:** визуальную систему не ломаем без нужды; меняем источники данных, API и сценарии.

---

## Опора (уже есть)

- Steam OpenID, сессии, `/v1/me`, CORS, Docker, Alembic.
- Заказы: `orders` / `order_lines`, `POST /v1/orders`, `GET /v1/me/orders`, checkout для API-сессии.
- Кабинет: сессия Steam, список заказов, корзина в шапке (без дубля в mobile menu).

---

## Фаза 1 — Оплата и статусы заказа

1. ~~Платёжный шлюз Stripe: `POST /v1/orders/{id}/stripe-session`, webhook `POST /v1/webhooks/stripe`, таблица `processed_stripe_events`, статусы `pending` → `awaiting_payment` → `paid`.~~
2. ~~Checkout: редирект на Stripe Checkout при наличии `STRIPE_SECRET_KEY`; иначе fallback на success с `ref`. Success с `session_id` опрашивает `GET /v1/orders/checkout-status`.~~
3. **Дальше:** неуспешная оплата / `payment_failed`, возвраты, прод‑проверка сумм и лимитов; при необходимости второй провайдер.

**Критерий (база):** webhook с подписью меняет статус на `paid`; повтор события идемпотентен.

**Env:** `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, опционально `WEB_APP_DEFAULT_LOCALE` (пути success/cancel для `localePrefix: as-needed`).

---

## Фаза 2 — Каталог и валидация корзины

1. ~~Таблица `kits` (или синхронизация с текущим каталогом): slug, цены, локали, видимость.~~
2. ~~`GET /v1/kits`, `GET /v1/kits/{slug}`; магазин/главная с API (fallback на статику); `POST /v1/orders` сверяет цены и `kit_id` с БД.~~
3. ~~Проверка `server_id` против `game_servers` + `GET /v1/servers`.~~
4. ~~Минимум выдачи: поле `orders.fulfillment_status` (`none` → `pending` после оплаты в webhook).~~ Дальше: очередь/воркер, смена статуса при выдаче на сервер.

**Критерий:** сумма и позиции заказа не расходятся с каталогом.

**Миграция:** `0004_kits_game_servers_fulfillment.py`. Локально: `./scripts/dev-migrate.sh` (стек должен быть запущен).

---

## Фаза 3 — Подписки (замена demoSubscriptions)

1. Модель подписок / entitlements: пользователь, сервер, набор, срок, статус.
2. `GET /v1/me/subscriptions` — страница `/account/subscriptions` без `account-demo.ts`.
3. Создание записей из оплаченного заказа (webhook или шаг активации).

**Критерий:** таблица подписок в UI = ответ API.

---

## Фаза 4 — Серверы и онлайн

1. Таблица `servers` + `GET /v1/servers`.
2. Заменить заглушки: `/servers`, `game-servers.ts`, при необходимости `server-connect.ts` и баннеры на главной.
3. Опционально: воркер/крон + Redis для кэша онлайна (см. BACKEND-PLAN, веха 6).

---

## Фаза 5 — Блог / новости

1. Таблицы постов (slug, locale, контент, дата публикации).
2. Публичные GET для списка и slug; `/blog` и главная — с API, при необходимости fallback на статику на время миграции.
3. Админка: сохранение через API вместо демо.

---

## Фаза 6 — Поддержка и юридическое

1. Тикеты: форма `/support` → `POST` в API, просмотр в админке (сначала read-only).
2. Privacy / Terms: замена шаблонов на согласованные тексты.

---

## Фаза 7 — Укрепление

1. Демо Steam в localStorage: ограничить dev / feature-flag; в проде — один путь через API.
2. Redis: сессии, rate limit или очереди по мере нагрузки.
3. Роли на API для админки.
4. Логи/метрики/трассировка по необходимости.

---

## Как вести работу

- Идти по фазам **1 → 2**, пока не стабилен платёж и статусы.
- Перед задачей формулировать: **какая заглушка удаляется** и **какой экран/API это подтверждает**.
- Миграции БД: `./scripts/dev-migrate.sh` или автозапуск `alembic upgrade head` при старте API.

---

*Обновляй этот файл по мере закрытия фаз или смены приоритетов.*
