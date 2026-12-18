"""PayLink FastAPI application.

Wires all module routers, configures OpenAPI metadata, manages DB lifecycle.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from paylink import db
from paylink.accounts.api import accounts_router, auth_router
from paylink.biller.api import admin_router as biller_admin_router
from paylink.biller.api import customer_router as biller_customer_router
from paylink.integrations.api import router as integrations_router
from paylink.integrations.api import set_payment_result_handler
from paylink.notifications.api import router as notifications_router
from paylink.openapi import custom_openapi, tags_metadata
from paylink.payments.callback import apply_biller_callback
from paylink.payments.routers.payment_router import router as payment_router
from paylink.reconciliation.api import router as reconciliation_router
from paylink.refund.api import router as refund_router
from paylink.topup.api import router as topup_router
from paylink.wallet.api import router as wallet_router


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Configure the DB engine on startup; dispose on shutdown."""
    db_url = os.environ.get(
        "PAYLINK_DB_URL",
        "postgresql+asyncpg://paylink:paylink@localhost:5432/paylink",
    )
    db.configure(db_url)
    try:
        yield
    finally:
        await db.dispose()


_DESCRIPTION = """
PayLink is a bill-payment and digital wallet backend for utility bills
(electricity, water, mobile top-up, internet).

**Money representation.** All monetary amounts are `Decimal` values in EGP.
In this API they travel as **JSON strings** (`"352.50"`, not `352.5`) to
preserve exact decimal precision. Never send or parse them as floats.

**Authentication.** Most endpoints require a bearer JWT obtained from
`POST /auth/login`. Use the *Authorize* button in Swagger UI to paste a token.

**Roles.** `customer`, `agent`, `support`, `admin`. Each endpoint lists which
roles may call it in its description.
"""


def create_app() -> FastAPI:
    application = FastAPI(
        title="PayLink API",
        version="1.0.0",
        description=_DESCRIPTION,
        openapi_tags=tags_metadata,
        lifespan=lifespan,
    )

    application.include_router(auth_router)
    application.include_router(accounts_router)
    application.include_router(biller_customer_router)
    application.include_router(biller_admin_router)
    application.include_router(wallet_router)
    application.include_router(payment_router)
    application.include_router(topup_router)
    application.include_router(refund_router)
    application.include_router(integrations_router)
    application.include_router(reconciliation_router)
    application.include_router(notifications_router)

    # Final results of asynchronous billers (TopUpNet) arrive through this route.
    set_payment_result_handler(apply_biller_callback)

    @application.get(
        "/health",
        tags=["health"],
        summary="Liveness probe",
        description="Unauthenticated liveness check. Returns 200 when the API process is up.",
        responses={200: {"description": "ok", "content": {"application/json": {"example": {"status": "ok"}}}}},
    )
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    # Override OpenAPI generation to add the BearerAuth security scheme.
    application.openapi = lambda: custom_openapi(application)  # type: ignore[method-assign]

    return application


app = create_app()
