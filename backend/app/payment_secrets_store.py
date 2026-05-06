from __future__ import annotations

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AppSecret

STRIPE_SECRET_KEY_DB = "stripe_secret_key"
STRIPE_WEBHOOK_SECRET_DB = "stripe_webhook_secret"
YOOKASSA_SHOP_ID_DB = "yookassa_shop_id"
YOOKASSA_SECRET_KEY_DB = "yookassa_secret_key"
YOOKASSA_WEBHOOK_SECRET_DB = "yookassa_webhook_secret"
STRIPE_ENABLED_DB = "stripe_enabled"
YOOKASSA_ENABLED_DB = "yookassa_enabled"


def _read_secret(db: Session | None, key: str) -> str | None:
    if db is None:
        return None
    row = db.get(AppSecret, key)
    if not row or not row.value or not row.value.strip():
        return None
    return row.value.strip()


def _write_secret(db: Session, key: str, value: str | None) -> None:
    row = db.get(AppSecret, key)
    if value is None or not value.strip():
        if row is not None:
            db.delete(row)
        return
    v = value.strip()
    if row is None:
        db.add(AppSecret(key=key, value=v))
    else:
        row.value = v


def _hint(value: str | None) -> str | None:
    if not value:
        return None
    if len(value) <= 4:
        return "****"
    return f"…{value[-4:]}"


def get_stripe_secret_key(db: Session | None) -> str | None:
    return _read_secret(db, STRIPE_SECRET_KEY_DB) or get_settings().stripe_secret_key


def get_stripe_webhook_secret(db: Session | None) -> str | None:
    return _read_secret(db, STRIPE_WEBHOOK_SECRET_DB) or get_settings().stripe_webhook_secret


def get_yookassa_shop_id(db: Session | None) -> str | None:
    return _read_secret(db, YOOKASSA_SHOP_ID_DB) or get_settings().yookassa_shop_id


def get_yookassa_secret_key(db: Session | None) -> str | None:
    return _read_secret(db, YOOKASSA_SECRET_KEY_DB) or get_settings().yookassa_secret_key


def get_yookassa_webhook_secret(db: Session | None) -> str | None:
    return _read_secret(db, YOOKASSA_WEBHOOK_SECRET_DB) or get_settings().yookassa_webhook_secret


def _read_bool(db: Session | None, key: str, *, default: bool = True) -> bool:
    raw = _read_secret(db, key)
    if raw is None:
        return default
    v = raw.strip().lower()
    return v in {"1", "true", "yes", "on"}


def is_stripe_enabled(db: Session | None) -> bool:
    return _read_bool(db, STRIPE_ENABLED_DB, default=True)


def is_yookassa_enabled(db: Session | None) -> bool:
    return _read_bool(db, YOOKASSA_ENABLED_DB, default=True)


def payment_settings_status(db: Session) -> dict:
    stripe_effective = get_stripe_secret_key(db)
    stripe_wh_effective = get_stripe_webhook_secret(db)
    yk_shop = get_yookassa_shop_id(db)
    yk_secret = get_yookassa_secret_key(db)
    yk_wh = get_yookassa_webhook_secret(db)
    return {
        "stripeEnabled": is_stripe_enabled(db),
        "stripeConfigured": bool(stripe_effective),
        "stripeSecretKeyHint": _hint(stripe_effective),
        "stripeWebhookSecretHint": _hint(stripe_wh_effective),
        "yookassaEnabled": is_yookassa_enabled(db),
        "yookassaConfigured": bool(yk_shop and yk_secret),
        "yookassaShopIdHint": _hint(yk_shop),
        "yookassaSecretKeyHint": _hint(yk_secret),
        "yookassaWebhookSecretHint": _hint(yk_wh),
    }


def set_payment_settings(
    db: Session,
    *,
    stripe_secret_key: str | None = None,
    stripe_webhook_secret: str | None = None,
    yookassa_shop_id: str | None = None,
    yookassa_secret_key: str | None = None,
    yookassa_webhook_secret: str | None = None,
    stripe_enabled: bool | None = None,
    yookassa_enabled: bool | None = None,
    clear_database: bool = False,
) -> dict:
    if clear_database:
        _write_secret(db, STRIPE_SECRET_KEY_DB, None)
        _write_secret(db, STRIPE_WEBHOOK_SECRET_DB, None)
        _write_secret(db, YOOKASSA_SHOP_ID_DB, None)
        _write_secret(db, YOOKASSA_SECRET_KEY_DB, None)
        _write_secret(db, YOOKASSA_WEBHOOK_SECRET_DB, None)
        _write_secret(db, STRIPE_ENABLED_DB, None)
        _write_secret(db, YOOKASSA_ENABLED_DB, None)
        db.commit()
        return payment_settings_status(db)

    if stripe_secret_key is not None:
        _write_secret(db, STRIPE_SECRET_KEY_DB, stripe_secret_key)
    if stripe_webhook_secret is not None:
        _write_secret(db, STRIPE_WEBHOOK_SECRET_DB, stripe_webhook_secret)
    if yookassa_shop_id is not None:
        _write_secret(db, YOOKASSA_SHOP_ID_DB, yookassa_shop_id)
    if yookassa_secret_key is not None:
        _write_secret(db, YOOKASSA_SECRET_KEY_DB, yookassa_secret_key)
    if yookassa_webhook_secret is not None:
        _write_secret(db, YOOKASSA_WEBHOOK_SECRET_DB, yookassa_webhook_secret)
    if stripe_enabled is not None:
        _write_secret(db, STRIPE_ENABLED_DB, "1" if stripe_enabled else "0")
    if yookassa_enabled is not None:
        _write_secret(db, YOOKASSA_ENABLED_DB, "1" if yookassa_enabled else "0")
    db.commit()
    return payment_settings_status(db)
