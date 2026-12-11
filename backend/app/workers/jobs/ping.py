"""
Demonstrative CPU-only job: proves the full pipeline end to end
(enqueue -> outbox -> RQ -> status transition -> poll) without any ML dependency.
"""

import time

from app.workers.job_runner import run_job


def run_ping(job_id: str, payload: dict) -> None:
    def _body(db, job):
        time.sleep(1)
        job.result = {"message": "pong", "echo": payload}

    run_job(job_id, _body)
