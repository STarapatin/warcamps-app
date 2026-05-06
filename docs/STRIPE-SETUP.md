# Подключение Stripe (тест и продакшен)

Краткий чеклист для официальной оплаты через Stripe Checkout в WarCamps.

## 1. Аккаунт и ключи

1. Зарегистрируйтесь на [https://stripe.com](https://stripe.com) и создайте **Account**.
2. В [Dashboard → Developers → API keys](https://dashboard.stripe.com/apikeys):
   - **Тест:** `Publishable key` (фронту при необходимости) и **`Secret key`** → в API как `STRIPE_SECRET_KEY`.
   - **Боевой режим:** переключите «Viewing test data» → снова скопируйте **Secret key** (начинается с `sk_live_…`) и используйте **только на проде** в секретах оркестратора, не в git.

## 2. Переменные окружения API

| Переменная | Назначение |
|------------|------------|
| `STRIPE_SECRET_KEY` | Создание Checkout Session (`sk_test_…` или `sk_live_…`). |
| `STRIPE_WEBHOOK_SECRET` | Подпись webhook (`whsec_…`). Без неё события нельзя доверять. |

Альтернатива: ключи можно хранить в БД через админку (`/admin/settings`), тогда значения из БД имеют приоритет над env.

Опционально:

- `WEB_APP_DEFAULT_LOCALE` — локаль по умолчанию для URL success/cancel при `localePrefix: as-needed` в Next.js.

Публичные URL (для редиректов Steam и ссылок в письмах) уже задаются как `API_PUBLIC_URL`, `WEB_APP_ORIGIN` — см. [BACKEND-PLAN.md](./BACKEND-PLAN.md) и [compose.prod.yaml](../compose.prod.yaml).

## 3. Webhook (обязательно для смены статуса заказа на `paid`)

Endpoint в приложении: **`POST /v1/webhooks/stripe`**.

### Локально

1. Установите [Stripe CLI](https://stripe.com/docs/stripe-cli).
2. Авторизация: `stripe login`.
3. Проброс событий на ваш API:
   ```bash
   stripe listen --forward-to localhost:4000/v1/webhooks/stripe
   ```
4. CLI выведет **`Signing secret`** — подставьте в `STRIPE_WEBHOOK_SECRET` для контейнера/процесса API (или в `.env` при запуске без Docker).

Обрабатывается событие **`checkout.session.completed`** (см. `backend/app/routers/stripe_webhook.py`).

### Продакшен

1. Dashboard → **Developers → Webhooks → Add endpoint**.
2. URL: **`https://<ваш-api-домен>/v1/webhooks/stripe`** (только **HTTPS**).
3. Выберите событие **`checkout.session.completed`** (или минимальный набор, который реально шлёте).
4. Скопируйте **Signing secret** endpoint → `STRIPE_WEBHOOK_SECRET` в прод-окружении.

## 4. Проверка в тестовом режиме

1. Включите тестовые ключи (`sk_test_…`).
2. Поднимите API с `STRIPE_SECRET_KEY` и работающим webhook (`stripe listen` или тестовый endpoint в Dashboard с [Stripe CLI forward](https://stripe.com/docs/stripe-cli/webhooks) для удалённого стенда).
3. Оформите заказ на сайте → редирект в Stripe Checkout → тестовая карта, например **`4242 4242 4242 4242`**, любая будущая дата CVC.
4. После оплаты webhook должен выставить заказу статус **`paid`** и **`fulfillment_status: pending`**.

Суммы в тесте Stripe часто требуют **не меньше ~$0.50 USD** на позицию — учитывайте цены наборов.

## 5. Переход в live

1. Заполните требования Stripe (бизнес, банк, верификация).
2. Замените ключи на **live** (`sk_live_…`), создайте **отдельный** webhook endpoint на прод-домен с новым `whsec_…`.
3. Проверьте `CORS_ORIGINS`, `WEB_APP_ORIGIN`, `NEXT_PUBLIC_API_URL` при сборке фронта — совпадение с реальными доменами.
4. Пройдите одну полную оплату малым платежом и проверьте логи API и записи в Stripe Dashboard.

## 6. Где смотреть код

- Создание сессии оплаты: `backend/app/routers/orders.py` → `POST /v1/orders/{id}/stripe-session`.
- Webhook: `backend/app/routers/stripe_webhook.py`.
- Успех оплаты на фронте: `web/src/app/[locale]/(site)/checkout/success/checkout-success-client.tsx`.

Дополнительные команды разработки: [DEV-COMMANDS.md](./DEV-COMMANDS.md).
