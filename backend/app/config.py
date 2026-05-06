from __future__ import annotations

from typing import Literal

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _split_cors(s: str | None) -> list[str]:
    if not s:
        return []
    return [x.strip() for x in s.split(",") if x.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    node_env: Literal["development", "production", "test"] = Field(
        default="development",
        validation_alias=AliasChoices("NODE_ENV", "ENVIRONMENT"),
    )
    port: int = Field(default=4000, validation_alias="PORT")
    host: str = Field(default="0.0.0.0", validation_alias="HOST")
    database_url: str | None = Field(default=None, validation_alias="DATABASE_URL")
    redis_url: str | None = Field(default=None, validation_alias="REDIS_URL")
    jwt_secret: str | None = Field(default=None, validation_alias="JWT_SECRET")
    cors_origins_raw: str | None = Field(default=None, validation_alias="CORS_ORIGINS")
    log_level: str | None = Field(default=None, validation_alias="LOG_LEVEL")
    api_public_url: str | None = Field(default=None, validation_alias="API_PUBLIC_URL")
    web_app_origin: str | None = Field(default=None, validation_alias="WEB_APP_ORIGIN")
    auth_success_path: str = Field(
        default="/account",
        validation_alias="WEB_APP_AUTH_SUCCESS_PATH",
    )
    web_app_default_locale: str = Field(
        default="ru",
        validation_alias="WEB_APP_DEFAULT_LOCALE",
    )
    steam_web_api_key: str | None = Field(
        default=None,
        validation_alias="STEAM_WEB_API_KEY",
    )
    twitch_channel: str | None = Field(
        default=None,
        validation_alias="TWITCH_CHANNEL",
    )
    # Секрет для вызовов /v1/admin/* из доверенного прокси (Next.js).
    admin_api_secret: str | None = Field(
        default=None,
        validation_alias="ADMIN_API_SECRET",
    )
    stripe_secret_key: str | None = Field(
        default=None,
        validation_alias="STRIPE_SECRET_KEY",
    )
    stripe_webhook_secret: str | None = Field(
        default=None,
        validation_alias="STRIPE_WEBHOOK_SECRET",
    )
    yookassa_shop_id: str | None = Field(
        default=None,
        validation_alias="YOOKASSA_SHOP_ID",
    )
    yookassa_secret_key: str | None = Field(
        default=None,
        validation_alias="YOOKASSA_SECRET_KEY",
    )
    yookassa_webhook_secret: str | None = Field(
        default=None,
        validation_alias="YOOKASSA_WEBHOOK_SECRET",
    )
    yookassa_usd_to_rub_rate: float = Field(
        default=95.0,
        ge=1.0,
        le=10000.0,
        validation_alias="YOOKASSA_USD_TO_RUB_RATE",
    )
    server_live_poll_interval_sec: float = Field(
        default=5.0,
        ge=2.0,
        le=120.0,
        validation_alias="SERVER_LIVE_POLL_INTERVAL_SEC",
    )
    server_live_rcon_timeout_sec: float = Field(
        default=5.0,
        ge=1.0,
        le=60.0,
        validation_alias="SERVER_LIVE_RCON_TIMEOUT_SEC",
    )
    server_live_webrcon_reconnect_sec: float = Field(
        default=5.0,
        ge=1.0,
        le=120.0,
        validation_alias="SERVER_LIVE_WEBRCON_RECONNECT_SEC",
    )
    server_live_webrcon_max_backoff_sec: float = Field(
        default=120.0,
        ge=5.0,
        le=600.0,
        validation_alias="SERVER_LIVE_WEBRCON_MAX_BACKOFF_SEC",
    )
    # Интервал ping от клиента websockets; 0 = отключить (на свой риск).
    server_live_webrcon_ping_interval_sec: float = Field(
        default=30.0,
        ge=0.0,
        le=300.0,
        validation_alias="SERVER_LIVE_WEBRCON_PING_INTERVAL_SEC",
    )
    server_live_webrcon_ping_timeout_sec: float = Field(
        default=60.0,
        ge=5.0,
        le=300.0,
        validation_alias="SERVER_LIVE_WEBRCON_PING_TIMEOUT_SEC",
    )
    # Player Ranks (uMod) через отдельную MySQL/MariaDB БД
    playerranks_mysql_host: str | None = Field(
        default=None,
        validation_alias="PLAYERRANKS_MYSQL_HOST",
    )
    playerranks_mysql_port: int = Field(
        default=3306,
        validation_alias="PLAYERRANKS_MYSQL_PORT",
        ge=1,
        le=65535,
    )
    playerranks_mysql_user: str | None = Field(
        default=None,
        validation_alias="PLAYERRANKS_MYSQL_USER",
    )
    playerranks_mysql_password: str | None = Field(
        default=None,
        validation_alias="PLAYERRANKS_MYSQL_PASSWORD",
    )
    playerranks_mysql_database: str = Field(
        default="warcamps",
        validation_alias="PLAYERRANKS_MYSQL_DATABASE",
        min_length=1,
    )
    playerranks_mysql_table: str = Field(
        default="playerranksdb",
        validation_alias="PLAYERRANKS_MYSQL_TABLE",
        min_length=1,
        max_length=200,
    )
    # Нецензурные ники: список слов через запятую. Если пусто — фильтр выключен.
    nick_bad_words: str | None = Field(
        default=None,
        validation_alias="NICK_BAD_WORDS",
    )
    # Парсинг Rust Wiki через docker compose exec web (корень репозитория в контейнере api).
    rust_wiki_workspace_root: str | None = Field(
        default=None,
        validation_alias="RUST_WIKI_WORKSPACE_ROOT",
    )
    rust_wiki_compose_project: str = Field(
        default="warcamps",
        validation_alias="RUST_WIKI_COMPOSE_PROJECT",
        min_length=1,
        max_length=64,
    )
    # Каталог приложения Next внутри контейнера `web` (npm run wiki-*). В прод-образе обычно /app.
    rust_wiki_web_app_dir: str = Field(
        default="/app",
        validation_alias="RUST_WIKI_WEB_APP_DIR",
        min_length=1,
        max_length=512,
    )
    # Web Push (VAPID) для уведомлений игроку об обновлении тикета поддержки.
    web_push_vapid_public_key: str | None = Field(
        default=None,
        validation_alias="WEB_PUSH_VAPID_PUBLIC_KEY",
    )
    web_push_vapid_private_key: str | None = Field(
        default=None,
        validation_alias="WEB_PUSH_VAPID_PRIVATE_KEY",
    )
    web_push_vapid_contact: str = Field(
        default="mailto:support@localhost",
        validation_alias="WEB_PUSH_VAPID_CONTACT",
    )
    telegram_bot_token: str | None = Field(
        default=None,
        validation_alias="TELEGRAM_BOT_TOKEN",
    )
    telegram_admin_chat_ids_raw: str | None = Field(
        default=None,
        validation_alias="TELEGRAM_ADMIN_CHAT_IDS",
    )

    @property
    def cors_origins(self) -> list[str]:
        return _split_cors(self.cors_origins_raw)

    @property
    def sqlalchemy_url(self) -> str | None:
        if not self.database_url:
            return None
        u = self.database_url.strip()
        if u.startswith("postgresql://"):
            return u.replace("postgresql://", "postgresql+psycopg://", 1)
        return u

    @property
    def telegram_admin_chat_ids(self) -> list[int]:
        raw = (self.telegram_admin_chat_ids_raw or "").strip()
        if not raw:
            return []
        out: list[int] = []
        for part in raw.split(","):
            p = part.strip()
            if not p:
                continue
            try:
                out.append(int(p))
            except ValueError:
                continue
        return out

    @property
    def uvicorn_log_level(self) -> str:
        if self.log_level:
            return self.log_level.lower()
        return "info" if self.node_env == "production" else "debug"

    @model_validator(mode="after")
    def production_rules(self) -> Settings:
        if self.node_env != "production":
            return self
        if not self.database_url:
            raise ValueError("DATABASE_URL обязателен в production")
        if not self.jwt_secret or len(self.jwt_secret) < 32:
            raise ValueError(
                "В production нужен JWT_SECRET не короче 32 символов",
            )
        if not self.cors_origins:
            raise ValueError(
                "В production задайте CORS_ORIGINS (через запятую)",
            )
        if not self.api_public_url:
            raise ValueError("В production задайте API_PUBLIC_URL")
        if not self.web_app_origin:
            raise ValueError("В production задайте WEB_APP_ORIGIN")
        return self

    def resolved_api_public_url(self) -> str:
        return self.api_public_url or "http://localhost:4000"

    def resolved_web_app_origin(self) -> str:
        return self.web_app_origin or "http://localhost:3000"


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
