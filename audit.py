"""Audit trail for admin / support actions (FR-25).

Money movements are audited automatically by a database trigger on
ledger_entries (see V1__init.sql). Everything else that an admin or support
user changes (billers, services, verification level, blocking) calls
``record_audit`` from inside the SAME transaction as the change, so the audit
row and the change commit or roll back together.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from paylink.accounts.domain import Role


async def record_audit(
    session: AsyncSession,
    *,
    actor_id: int | None,
    actor_role: Role | None,
    action: str,
    entity_type: str,
    entity_id: int | str,
    details: dict[str, Any] | None = None,
) -> None:
    """Insert one audit_log row. Must be called inside an open transaction."""
    await session.execute(
        text(
            "INSERT INTO audit_log (actor_user_id, actor_role, action, entity_type, entity_id, details) "
            "VALUES (:actor, :role, :action, :etype, :eid, CAST(:details AS jsonb))"
        ),
        {
            "actor": actor_id,
            "role": actor_role.value if actor_role is not None else None,
            "action": action,
            "etype": entity_type,
            "eid": str(entity_id),
            "details": json.dumps(details or {}, default=str),
        },
    )
