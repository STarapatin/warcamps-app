# Подключение YooKassa (тест и продакшен)

Краткий чеклист для оплаты через YooKassa в WarCamps.

## 1. Данные магазина

Нужны:

- `Shop ID`
- `Secret key`

В проекте они используются для создания платежа `POST /v1/orders/{id}/yookassa-session`.

## 2. Переменные окружения API

| Переменная | Назначение |
|------------|------------|
| `YOOKASSA_SHOP_ID` | Идентификатор магазина YooKassa |
| `YOOKASSA_SECRET_KEY` | Секретный ключ API |
| `YOOKASSA_WEBHOOK_SECRET` | Опциональный токен для проверки `x-yookassa-webhook-token` |
| `YOOKASSA_USD_TO_RUB_RATE` | Курс конвертации USD→RUB для расчёта суммы платежа |

Также можно хранить ключи в БД через админку: `/admin/settings` → `Платёжные провайдеры` (приоритет над env).

## 3. Webhook

Endpoint: `POST /v1/webhooks/yookassa`.

Ожидаемое событие: `payment.succeeded`.

Требуемые метаданные платежа:

- `order_id`
- `user_id`

По webhook заказ помечается `paid`, активируется подписка, запускается выдача WebRCON.

## 4. Проверка

1. Создайте заказ на сайте.
2. Вызовите `POST /v1/orders/{id}/yookassa-session`.
3. Пройдите оплату в тестовом кабинете YooKassa.
4. Убедитесь, что webhook дошел и заказ получил статус `paid`.

## 5. Где смотреть код

- Checkout session: `backend/app/routers/orders.py` (`/yookassa-session`)
- Webhook: `backend/app/routers/yookassa_webhook.py`
- Хранилище секретов: `backend/app/payment_secrets_store.py`
