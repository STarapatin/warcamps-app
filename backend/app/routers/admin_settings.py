from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps_admin import require_admin_api_secret
from app.site_settings_store import (
    get_site_public_settings,
    get_twitch_channel,
    get_twitch_channels,
    get_twitch_default_channel,
    set_site_public_settings,
    set_twitch_channel,
    set_twitch_channels,
)
from app.payment_secrets_store import payment_settings_status, set_payment_settings
from app.steam_key_store import set_steam_web_api_key, steam_key_status
from app.wipe_calendar import (
    normalize_optional_hhmm,
    normalize_wipe_calendar_dates,
    validate_iso_date_string,
)

router = APIRouter(prefix="/v1/admin", tags=["admin"])


class WipeCalendarEventBody(BaseModel):
    """Событие в календаре вайпов (публичный JSON в site_public_settings)."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    id: str | None = Field(default=None, max_length=80)
    date: str = Field(min_length=10, max_length=10)
    time_utc: str | None = Field(default=None, alias="timeUtc", max_length=5)
    kind: Literal["global", "map", "update", "other"] = "global"
    server_ids: list[str] | None = Field(default=None, alias="serverIds")

    @model_validator(mode="before")
    @classmethod
    def _legacy_time_msk(cls, data: object) -> object:
        if not isinstance(data, dict):
            return data
        d = dict(data)
        tu = d.get("timeUtc")
        if (tu is None or (isinstance(tu, str) and not str(tu).strip())) and d.get(
            "timeMsk",
        ):
            d["timeUtc"] = d["timeMsk"]
        return d

    @field_validator("date")
    @classmethod
    def _date_ok(cls, v: str) -> str:
        return validate_iso_date_string(v)

    @field_validator("time_utc", mode="before")
    @classmethod
    def _time_ok(cls, v: object) -> str | None:
        if v is None:
            return None
        if isinstance(v, str) and not v.strip():
            return None
        return normalize_optional_hhmm(str(v) if v is not None else None)

    @field_validator("server_ids", mode="before")
    @classmethod
    def _servers_ok(cls, v: object) -> list[str] | None:
        if v is None:
            return None
        if not isinstance(v, list):
            raise ValueError("serverIds must be an array of strings")
        out: list[str] = []
        for x in v:
            if not isinstance(x, str) or not x.strip():
                raise ValueError("serverIds entries must be non-empty strings")
            out.append(x.strip()[:200])
        return out or None


@router.get(
    "/settings/steam",
    dependencies=[Depends(require_admin_api_secret)],
)
def get_steam_settings(db: Session = Depends(get_db)) -> dict:
    return steam_key_status(db)


class SteamSettingsBody(BaseModel):
    steam_web_api_key: str | None = Field(default=None, alias="steamWebApiKey")
    clear_database: bool = Field(default=False, alias="clearDatabase")

    model_config = {"populate_by_name": True}


@router.put(
    "/settings/steam",
    dependencies=[Depends(require_admin_api_secret)],
)
def put_steam_settings(body: SteamSettingsBody, db: Session = Depends(get_db)) -> dict:
    if body.clear_database:
        set_steam_web_api_key(db, plain_key=None)
        return steam_key_status(db)
    if body.steam_web_api_key is not None:
        k = body.steam_web_api_key.strip()
        if len(k) < 8:
            raise HTTPException(
                status_code=400,
                detail="Ключ Steam Web API слишком короткий",
            )
        set_steam_web_api_key(db, plain_key=k)
    return steam_key_status(db)


@router.get(
    "/settings/site",
    dependencies=[Depends(require_admin_api_secret)],
)
def get_site_settings(db: Session = Depends(get_db)) -> dict:
    extra = get_site_public_settings(db)
    return {
        "twitchChannel": get_twitch_channel(db),
        "twitchChannels": get_twitch_channels(db),
        "twitchDefaultChannel": get_twitch_default_channel(db),
        **extra,
    }


class SiteSettingsBody(BaseModel):
    twitch_channel: str | None = Field(default=None, alias="twitchChannel")
    twitch_channels: list[str] | None = Field(default=None, alias="twitchChannels")
    twitch_default_channel: str | None = Field(default=None, alias="twitchDefaultChannel")
    clear_twitch_channel: bool = Field(default=False, alias="clearTwitchChannel")
    social_links: list[dict] | None = Field(default=None, alias="socialLinks")
    footer_tagline_ru: str | None = Field(default=None, alias="footerTaglineRu")
    footer_tagline_en: str | None = Field(default=None, alias="footerTaglineEn")
    footer_contacts_ru: str | None = Field(default=None, alias="footerContactsRu")
    footer_contacts_en: str | None = Field(default=None, alias="footerContactsEn")
    footer_stack_text: str | None = Field(default=None, alias="footerStackText")
    rules_description_ru: str | None = Field(default=None, alias="rulesDescriptionRu")
    rules_description_en: str | None = Field(default=None, alias="rulesDescriptionEn")
    support_description_ru: str | None = Field(default=None, alias="supportDescriptionRu")
    support_description_en: str | None = Field(default=None, alias="supportDescriptionEn")
    faq_home_ru: list[dict] | None = Field(default=None, alias="faqHomeRu")
    faq_home_en: list[dict] | None = Field(default=None, alias="faqHomeEn")
    discord_url: str | None = Field(default=None, alias="discordUrl")
    support_discord_title_ru: str | None = Field(default=None, alias="supportDiscordTitleRu")
    support_discord_title_en: str | None = Field(default=None, alias="supportDiscordTitleEn")
    support_discord_body_ru: str | None = Field(default=None, alias="supportDiscordBodyRu")
    support_discord_body_en: str | None = Field(default=None, alias="supportDiscordBodyEn")
    support_discord_cta_ru: str | None = Field(default=None, alias="supportDiscordCtaRu")
    support_discord_cta_en: str | None = Field(default=None, alias="supportDiscordCtaEn")
    support_links_title_ru: str | None = Field(default=None, alias="supportLinksTitleRu")
    support_links_title_en: str | None = Field(default=None, alias="supportLinksTitleEn")
    support_link_rules_ru: str | None = Field(default=None, alias="supportLinkRulesRu")
    support_link_rules_en: str | None = Field(default=None, alias="supportLinkRulesEn")
    support_link_shop_ru: str | None = Field(default=None, alias="supportLinkShopRu")
    support_link_shop_en: str | None = Field(default=None, alias="supportLinkShopEn")
    support_link_blog_ru: str | None = Field(default=None, alias="supportLinkBlogRu")
    support_link_blog_en: str | None = Field(default=None, alias="supportLinkBlogEn")
    support_faq_items_ru: list[dict] | None = Field(default=None, alias="supportFaqItemsRu")
    support_faq_items_en: list[dict] | None = Field(default=None, alias="supportFaqItemsEn")
    shop_enabled: bool | None = Field(default=None, alias="shopEnabled")
    wipe_calendar: list[str] | None = Field(default=None, alias="wipeCalendar")
    wipe_calendar_events: list[WipeCalendarEventBody] | None = Field(
        default=None,
        alias="wipeCalendarEvents",
    )

    model_config = {"populate_by_name": True}

    @field_validator("wipe_calendar", mode="before")
    @classmethod
    def _validate_wipe_calendar(cls, v: object) -> list[str] | None:
        if v is None:
            return None
        if not isinstance(v, list):
            raise ValueError("wipeCalendar must be an array of date strings YYYY-MM-DD")
        strs = [x for x in v if isinstance(x, str)]
        if len(strs) != len(v):
            raise ValueError("wipeCalendar entries must be strings")
        try:
            return normalize_wipe_calendar_dates(strs)
        except ValueError:
            raise ValueError(
                "wipeCalendar: each value must be a valid calendar date YYYY-MM-DD",
            ) from None


@router.put(
    "/settings/site",
    dependencies=[Depends(require_admin_api_secret)],
)
def put_site_settings(body: SiteSettingsBody, db: Session = Depends(get_db)) -> dict:
    if body.clear_twitch_channel:
        set_twitch_channel(db, channel=None)
        return {
            "twitchChannel": get_twitch_channel(db),
            "twitchChannels": get_twitch_channels(db),
            "twitchDefaultChannel": get_twitch_default_channel(db),
        }

    if body.twitch_channels is not None or body.twitch_default_channel is not None:
        channels = body.twitch_channels if body.twitch_channels is not None else []
        try:
            set_twitch_channels(
                db,
                channels=channels,
                default_channel=body.twitch_default_channel,
            )
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Некорректные Twitch channels: 3-25 символов, "
                    "латиница/цифры/_. Канал по умолчанию должен быть в списке."
                ),
            )
    elif body.twitch_channel is not None:
        try:
            set_twitch_channel(db, channel=body.twitch_channel)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="Некорректный Twitch channel (3-25, латиница/цифры/_)",
            )

    keys_payload = {
        "socialLinks": body.social_links,
        "footerTaglineRu": body.footer_tagline_ru,
        "footerTaglineEn": body.footer_tagline_en,
        "footerContactsRu": body.footer_contacts_ru,
        "footerContactsEn": body.footer_contacts_en,
        "footerStackText": body.footer_stack_text,
        "rulesDescriptionRu": body.rules_description_ru,
        "rulesDescriptionEn": body.rules_description_en,
        "supportDescriptionRu": body.support_description_ru,
        "supportDescriptionEn": body.support_description_en,
        "faqHomeRu": body.faq_home_ru,
        "faqHomeEn": body.faq_home_en,
        "discordUrl": body.discord_url,
        "supportDiscordTitleRu": body.support_discord_title_ru,
        "supportDiscordTitleEn": body.support_discord_title_en,
        "supportDiscordBodyRu": body.support_discord_body_ru,
        "supportDiscordBodyEn": body.support_discord_body_en,
        "supportDiscordCtaRu": body.support_discord_cta_ru,
        "supportDiscordCtaEn": body.support_discord_cta_en,
        "supportLinksTitleRu": body.support_links_title_ru,
        "supportLinksTitleEn": body.support_links_title_en,
        "supportLinkRulesRu": body.support_link_rules_ru,
        "supportLinkRulesEn": body.support_link_rules_en,
        "supportLinkShopRu": body.support_link_shop_ru,
        "supportLinkShopEn": body.support_link_shop_en,
        "supportLinkBlogRu": body.support_link_blog_ru,
        "supportLinkBlogEn": body.support_link_blog_en,
        "supportFaqItemsRu": body.support_faq_items_ru,
        "supportFaqItemsEn": body.support_faq_items_en,
        "shopEnabled": body.shop_enabled,
    }
    wipe_updates: dict = {}
    if body.wipe_calendar_events is not None:
        wipe_updates["wipeCalendarEvents"] = [
            e.model_dump(mode="json", by_alias=True) for e in body.wipe_calendar_events
        ]
        wipe_updates["wipeCalendar"] = normalize_wipe_calendar_dates(
            [e.date for e in body.wipe_calendar_events],
        )
    elif body.wipe_calendar is not None:
        wipe_updates["wipeCalendar"] = body.wipe_calendar

    has_public_update = any(v is not None for v in keys_payload.values()) or bool(
        wipe_updates,
    )
    if has_public_update:
        current = get_site_public_settings(db)
        next_data = dict(current)
        for k, v in keys_payload.items():
            if v is None:
                continue
            next_data[k] = v
        next_data.update(wipe_updates)
        set_site_public_settings(db, next_data)

    return {
        "twitchChannel": get_twitch_channel(db),
        "twitchChannels": get_twitch_channels(db),
        "twitchDefaultChannel": get_twitch_default_channel(db),
        **get_site_public_settings(db),
    }


@router.get(
    "/settings/payments",
    dependencies=[Depends(require_admin_api_secret)],
)
def get_payment_settings(db: Session = Depends(get_db)) -> dict:
    return payment_settings_status(db)


class PaymentsSettingsBody(BaseModel):
    stripe_enabled: bool | None = Field(default=None, alias="stripeEnabled")
    stripe_secret_key: str | None = Field(default=None, alias="stripeSecretKey")
    stripe_webhook_secret: str | None = Field(default=None, alias="stripeWebhookSecret")
    yookassa_enabled: bool | None = Field(default=None, alias="yookassaEnabled")
    yookassa_shop_id: str | None = Field(default=None, alias="yookassaShopId")
    yookassa_secret_key: str | None = Field(default=None, alias="yookassaSecretKey")
    yookassa_webhook_secret: str | None = Field(default=None, alias="yookassaWebhookSecret")
    clear_database: bool = Field(default=False, alias="clearDatabase")

    model_config = {"populate_by_name": True}


@router.put(
    "/settings/payments",
    dependencies=[Depends(require_admin_api_secret)],
)
def put_payment_settings(body: PaymentsSettingsBody, db: Session = Depends(get_db)) -> dict:
    return set_payment_settings(
        db,
        stripe_enabled=body.stripe_enabled,
        stripe_secret_key=body.stripe_secret_key,
        stripe_webhook_secret=body.stripe_webhook_secret,
        yookassa_enabled=body.yookassa_enabled,
        yookassa_shop_id=body.yookassa_shop_id,
        yookassa_secret_key=body.yookassa_secret_key,
        yookassa_webhook_secret=body.yookassa_webhook_secret,
        clear_database=body.clear_database,
    )
