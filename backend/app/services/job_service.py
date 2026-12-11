import uuid

from sqlalchemy.orm import Session

from app.models.job import Job


class NotFoundError(Exception):
    pass


def get_job(db: Session, job_id: uuid.UUID) -> Job:
    row = db.get(Job, job_id)
    if row is None:
        raise NotFoundError(job_id)
    return row
