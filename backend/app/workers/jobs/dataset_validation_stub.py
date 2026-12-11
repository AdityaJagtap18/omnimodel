"""
Phase 2.1 foundation stub: a trivial "does this file parse at all" check.
Full schema validation, split computation, and a real quality score are
Phase 2.2 — see docs/phase-2/PHASE_2_1_IMPLEMENTATION_PLAN.md §2. Never claims
more than it actually checked.
"""

import json
import uuid

from app.core.storage import resolve_storage_path
from app.models.dataset import Dataset
from app.workers.job_runner import run_job


def run_dataset_validation(job_id: str, payload: dict) -> None:
    dataset_id = uuid.UUID(payload["dataset_id"])

    def _body(db, job):
        dataset = db.get(Dataset, dataset_id)
        if dataset is None:
            raise ValueError("dataset row no longer exists")

        path = resolve_storage_path(*dataset.storage_path.split("/"))
        sample_count = 0
        try:
            if dataset.format == "jsonl":
                with open(path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        json.loads(line)
                        sample_count += 1
            elif dataset.format == "json":
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                sample_count = len(data) if isinstance(data, list) else 1
            else:  # csv — count non-empty lines minus header
                with open(path, "r", encoding="utf-8") as f:
                    lines = [ln for ln in f.read().splitlines() if ln.strip()]
                sample_count = max(len(lines) - 1, 0)
            dataset.validation_status = "valid"
            dataset.sample_count = sample_count
        except (json.JSONDecodeError, OSError) as exc:
            dataset.validation_status = "invalid"
            job.error = f"parse error: {exc}"[:900]

        db.commit()
        job.result = {"dataset_id": str(dataset_id), "sample_count": sample_count}

    run_job(job_id, _body)
