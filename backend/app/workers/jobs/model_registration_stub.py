"""
Phase 2.1 foundation stub for POST /models/base: writes the BaseModelEntity row
and marks itself completed immediately — no real Hugging Face Hub probing. The
async job envelope (202 + JobRef, poll /jobs/{id}) is real; the worker body gets
replaced with an actual HF-metadata-fetch job in Phase 2.2 without changing the
API contract, per docs/phase-2/PHASE_2_1_IMPLEMENTATION_PLAN.md §2.
"""

from app.services import model_service
from app.workers.job_runner import run_job


def run_model_registration(job_id: str, payload: dict) -> None:
    def _body(db, job):
        row = model_service.create_base_model(
            db,
            source_ref=payload["source_ref"],
            source=payload["source"],
            name=payload.get("name"),
            family=payload.get("family"),
            parameter_count=payload.get("parameter_count"),
            context_window=payload.get("context_window"),
        )
        job.result = {"base_model_id": str(row.id), "display_id": row.display_id}

    run_job(job_id, _body)
