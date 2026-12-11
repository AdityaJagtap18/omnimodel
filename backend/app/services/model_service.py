import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.base_model import BaseModelEntity
from app.models.trained_model import TrainedModel
from app.services.audit_service import write_audit


class NotFoundError(Exception):
    pass


class InvalidStateError(Exception):
    pass


class NoPreviousDeploymentError(Exception):
    pass


def list_base_models(db: Session) -> list[BaseModelEntity]:
    return list(db.execute(select(BaseModelEntity).order_by(BaseModelEntity.added_at.desc())).scalars().all())


def get_base_model(db: Session, model_id: uuid.UUID) -> BaseModelEntity:
    row = db.get(BaseModelEntity, model_id)
    if row is None:
        raise NotFoundError(model_id)
    return row


def create_base_model(
    db: Session,
    source_ref: str,
    source: str,
    name: str | None,
    family: str | None,
    parameter_count: str | None,
    context_window: int | None,
) -> BaseModelEntity:
    display_id = source_ref.split("/")[-1].lower().replace(" ", "-")
    row = BaseModelEntity(
        display_id=display_id,
        name=name or display_id,
        family=family or "unknown",
        parameter_count=parameter_count or "unknown",
        source=source,
        source_ref=source_ref,
        context_window=context_window or 4096,
        added_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_trained_models(db: Session) -> list[TrainedModel]:
    return list(
        db.execute(
            select(TrainedModel).where(TrainedModel.deleted_at.is_(None)).order_by(TrainedModel.created_at.desc())
        )
        .scalars()
        .all()
    )


def get_trained_model(db: Session, model_id: uuid.UUID) -> TrainedModel:
    row = db.get(TrainedModel, model_id)
    if row is None or row.deleted_at is not None:
        raise NotFoundError(model_id)
    return row


def update_trained_model(db: Session, model_id: uuid.UUID, name: str | None, status: str | None) -> TrainedModel:
    row = get_trained_model(db, model_id)
    if name is not None:
        row.name = name
    if status is not None:
        row.status = status
    db.commit()
    db.refresh(row)
    return row


def archive_trained_model(db: Session, model_id: uuid.UUID) -> None:
    row = get_trained_model(db, model_id)
    row.status = "retired"
    row.deleted_at = datetime.now(timezone.utc)
    db.commit()


def get_trained_model_by_display_id(db: Session, display_id: str) -> TrainedModel:
    """Every trained-model id the frontend ever sees (list responses, /models/options) is the
    human-readable display_id, not the internal UUID PK — deploy/rollback key off it for that
    reason, unlike the older PUT/DELETE /trained/{model_id} endpoints, which take the raw UUID
    and so have never actually been reachable from the frontend (nothing in it holds a raw UUID
    to pass). That mismatch predates this phase and is out of scope to fix here."""
    row = db.execute(select(TrainedModel).where(TrainedModel.display_id == display_id)).scalar_one_or_none()
    if row is None or row.deleted_at is not None:
        raise NotFoundError(display_id)
    return row


def deploy_trained_model(db: Session, actor_id: uuid.UUID, display_id: str) -> TrainedModel:
    """A pointer swap, no GPU dependency: exactly one trained model is ever 'deployed'
    system-wide. The previously-deployed model (if any) is demoted to 'ready', not deleted —
    this is what rollback_deployment reverses using the audit trail, not a separate history
    table (docs/backend/09-implementation-roadmap.md Phase 2.5)."""
    target = get_trained_model_by_display_id(db, display_id)
    if target.status == "retired":
        raise InvalidStateError("Cannot deploy a retired model")

    previously_deployed = db.execute(
        select(TrainedModel).where(TrainedModel.status == "deployed", TrainedModel.id != target.id)
    ).scalar_one_or_none()
    previous_id = previously_deployed.id if previously_deployed else None
    if previously_deployed is not None:
        previously_deployed.status = "ready"

    target.status = "deployed"
    write_audit(
        db,
        actor_id,
        "model.deployed",
        "trained_model",
        str(target.id),
        {"from_model_id": str(previous_id) if previous_id else None, "to_model_id": str(target.id)},
    )
    db.commit()
    db.refresh(target)
    return target


def rollback_deployment(db: Session, actor_id: uuid.UUID) -> TrainedModel:
    """Reverts to whichever model was deployed immediately before the current one, read from the
    audit trail (§10.10-style history-by-audit-log, not a dedicated history table)."""
    last_deploy = db.execute(
        select(AuditLog)
        .where(AuditLog.action == "model.deployed")
        .order_by(AuditLog.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if last_deploy is None:
        raise NoPreviousDeploymentError("No deployment has ever happened")

    from_model_id = last_deploy.audit_metadata.get("from_model_id")
    if not from_model_id:
        raise NoPreviousDeploymentError("No previous deployment to roll back to")

    target = get_trained_model(db, uuid.UUID(from_model_id))
    currently_deployed = db.execute(
        select(TrainedModel).where(TrainedModel.status == "deployed", TrainedModel.id != target.id)
    ).scalar_one_or_none()
    if currently_deployed is not None:
        currently_deployed.status = "ready"
    target.status = "deployed"
    write_audit(
        db,
        actor_id,
        "model.rollback",
        "trained_model",
        str(target.id),
        {
            "from_model_id": str(currently_deployed.id) if currently_deployed else None,
            "to_model_id": str(target.id),
        },
    )
    db.commit()
    db.refresh(target)
    return target
