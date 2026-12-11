"""
Shared audit-log writer (Phase 2.2 introduced the table for auth events; Phase 2.5 extends it to
every mutating admin action). One function, reused everywhere, so every write has the same shape.
"""

import uuid

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog


def write_audit(
    db: Session,
    actor_user_id: uuid.UUID | None,
    action: str,
    entity_type: str,
    entity_id: str,
    metadata: dict,
) -> None:
    db.add(
        AuditLog(
            actor_user_id=actor_user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            audit_metadata=metadata,
        )
    )
