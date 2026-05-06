from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.migrate import run_db_migrations
from app.routers import (
    admin_kits,
    admin_orders,
    admin_rust_wiki,
    admin_servers,
    admin_settings,
    admin_subscriptions,
    admin_support_tickets,
    admin_users,
    auth,
    content,
    health,
    kits,
    me,
    me_ticket_notifications,
    orders,
    playerranks,
    site_settings,
    server_live,
    servers,
    stripe_webhook,
    rust_catalog,
    subscriptions,
    support_tickets,
    support_tickets_ws,
    yookassa_webhook,
    version,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    poll_task: asyncio.Task[None] | None = None
    expirer_task: asyncio.Task[None] | None = None
    if settings.database_url:
        run_db_migrations()
        from app.webrcon_supervisor import run_webrcon_supervisor
        from app.subscription_expirer import run_subscription_expirer

        poll_task = asyncio.create_task(run_webrcon_supervisor(settings))
        expirer_task = asyncio.create_task(run_subscription_expirer())
    yield
    if poll_task is not None:
        poll_task.cancel()
        try:
            await poll_task
        except asyncio.CancelledError:
            pass
    if expirer_task is not None:
        expirer_task.cancel()
        try:
            await expirer_task
        except asyncio.CancelledError:
            pass


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="WarCamps API",
        lifespan=lifespan,
    )
    origins = settings.cors_origins
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    app.include_router(health.router)
    app.include_router(version.router)
    app.include_router(auth.router)
    app.include_router(me.router)
    app.include_router(me_ticket_notifications.router)
    app.include_router(kits.router)
    app.include_router(servers.router)
    app.include_router(server_live.router)
    app.include_router(playerranks.router)
    app.include_router(rust_catalog.router)
    app.include_router(site_settings.router)
    app.include_router(orders.router)
    app.include_router(subscriptions.router)
    app.include_router(stripe_webhook.router)
    app.include_router(yookassa_webhook.router)
    app.include_router(admin_settings.router)
    app.include_router(admin_rust_wiki.router)
    app.include_router(admin_kits.router)
    app.include_router(admin_orders.router)
    app.include_router(admin_servers.router)
    app.include_router(admin_subscriptions.router)
    app.include_router(content.router)
    app.include_router(content.admin_router)
    app.include_router(support_tickets.router)
    app.include_router(admin_support_tickets.router)
    app.include_router(admin_users.router)
    app.include_router(support_tickets_ws.router)
    return app


app = create_app()
