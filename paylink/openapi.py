"""OpenAPI customization: tags, BearerAuth scheme, global security."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

tags_metadata = [
    {"name": "health", "description": "Liveness probe (no auth)."},
    {"name": "auth", "description": "Registration and login. No auth required."},
    {"name": "accounts", "description": "Support/admin account operations: verification, blocking."},
    {"name": "billers", "description": "Customer-facing biller catalog: active billers and services."},
    {"name": "admin: billers", "description": "Admin CRUD for billers, services, and required fields."},
    {"name": "wallets", "description": "Wallet balance (available/held) and ledger transaction history."},
    {"name": "topups", "description": "Wallet top-ups: card and agent cash."},
    {"name": "refunds", "description": "Refund requests for completed payments."},
]


_SECURITY_SCHEME = {
    "BearerAuth": {
        "type": "http",
        "scheme": "bearer",
        "bearerFormat": "JWT",
        "description": "Paste a JWT obtained from POST /auth/login.",
    }
}


def custom_openapi(app: FastAPI) -> dict:
    """Build the OpenAPI schema with our custom security scheme.

    Idempotent: the result is cached on app.openapi_schema.
    """
    if app.openapi_schema:
        return app.openapi_schema

    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
        tags=app.openapi_tags,
    )

    components = schema.setdefault("components", {})
    components["securitySchemes"] = _SECURITY_SCHEME

    # Global default: every endpoint requires BearerAuth.
    # Public endpoints override with `security: []` on their route decorator.
    schema["security"] = [{"BearerAuth": []}]

    app.openapi_schema = schema
    return schema
