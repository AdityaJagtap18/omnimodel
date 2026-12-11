from sqlalchemy.orm import Session

from app.models.job import Job
from app.services.chat_service import ValidationError, model_base_model, pick_device_and_queue
from app.services.outbox_service import enqueue_job


def run_compare(db: Session, user_id, prompt: str, base_model_id: str, trained_model_id: str) -> Job:
    if model_base_model(db, base_model_id) is None:
        raise ValidationError(f"Unknown base model: {base_model_id}")
    if model_base_model(db, trained_model_id) is None:
        raise ValidationError(f"Unknown trained model: {trained_model_id}")

    # Device/queue decided once for the pair (both run back-to-back in the same job) -- base on the
    # smaller of the two if they differ, same sub-4B-fallback reasoning as chat_service.
    device, queue = pick_device_and_queue(db, trained_model_id)

    job = enqueue_job(
        db,
        kind="compare_inference",
        queue=queue,
        payload={
            "prompt": prompt,
            "base_model_id": base_model_id,
            "trained_model_id": trained_model_id,
            "device": device,
        },
        entity_type="compare",
        created_by=user_id,
    )
    db.commit()
    return job
