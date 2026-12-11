"""
RAG retrieval-quality evaluation gate (Phase 2.4b, docs/backend/10-document-intelligence-and-rag.md
§10.9). Runs the frozen eval set in tests/fixtures/rag_eval_set.jsonl through the REAL upload →
parse → chunk → embed → retrieve pipeline (no mocked/fabricated retrieval results) and reports
real, deterministic, reproducible numbers.

Two of the roadmap's seven metrics (answer faithfulness, end-to-end response latency) require a
generation step (an LLM producing an answer) that does not exist yet — that is Phase 2.9's job.
Reporting a number for them here would mean fabricating an LLM response, which Rule B forbids.
They are reported as "not_measurable_yet" with an explicit reason instead of a invented value.

Usage:
    backend/.venv/Scripts/python.exe tests/eval/run_rag_eval.py \
        --eval-set tests/fixtures/rag_eval_set.jsonl \
        --embedding-model bge-small-en \
        --top-k 5 \
        --out ../docs/phase-2/rag_eval_baseline.json
"""

import argparse
import json
import statistics
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core.security import hash_password  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models.document import Document  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services import document_service, retrieval_service  # noqa: E402


def _build_pdf(text: str) -> bytes:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from pdf_builder import build_simple_pdf

    return build_simple_pdf(text)


def _run_processing_inline(db, document_id: uuid.UUID) -> None:
    """Runs the real parsing+chunking+embedding job body synchronously, bypassing RQ — same
    code path as the RQ job, just invoked directly so this script needs no running worker.
    document_service.upload_document already enqueued this job (the real outbox row); this just
    finds it and executes its body immediately instead of waiting for a worker to dequeue it."""
    from app.models.job import Job
    from app.workers.jobs.document_processing import run_document_processing

    job = (
        db.query(Job)
        .filter(Job.entity_type == "document", Job.entity_id == document_id)
        .order_by(Job.created_at.desc())
        .first()
    )
    run_document_processing(str(job.id), {"document_id": str(document_id)})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--eval-set", default="tests/fixtures/rag_eval_set.jsonl")
    parser.add_argument("--embedding-model", default="bge-small-en")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--out", default="../docs/phase-2/rag_eval_baseline.json")
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parents[2]  # backend/
    eval_set_path = (base_dir / args.eval_set) if not Path(args.eval_set).is_absolute() else Path(args.eval_set)
    documents_path = eval_set_path.parent / "rag_eval_documents.json"

    with open(documents_path, "r", encoding="utf-8") as f:
        documents_content: dict[str, str] = json.load(f)

    qa_pairs = []
    with open(eval_set_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                qa_pairs.append(json.loads(line))

    db = SessionLocal()
    run_email = f"rag-eval-{uuid.uuid4().hex[:10]}@internal.docutune.test"
    user = User(
        id=uuid.uuid4(),
        email=run_email,
        password_hash=hash_password("rag-eval-not-a-real-login-1"),
        name="RAG Eval Runner",
        role="user",
        status="active",
        created_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.commit()

    document_ids: dict[str, uuid.UUID] = {}
    try:
        for filename, content in documents_content.items():
            row = document_service.upload_document(db, user.id, filename, _build_pdf(content))
            _run_processing_inline(db, row.id)
            db.refresh(row)
            if row.status != "processed":
                raise RuntimeError(f"Seed document {filename} did not process cleanly: status={row.status}")
            document_ids[filename] = row.id

        precision_hits = []
        recall_hits = []
        context_scores = []
        latencies_ms = []

        for qa in qa_pairs:
            document_id = document_ids[qa["document"]]
            t0 = time.perf_counter()
            results = retrieval_service.retrieve_for_document(
                db, owner_id=user.id, document_id=document_id, question=qa["question"], top_k=args.top_k
            )
            latencies_ms.append((time.perf_counter() - t0) * 1000)

            expected_substring = qa["expected_source_substring"]
            hit_indices = [i for i, r in enumerate(results) if expected_substring in r.text]
            precision_hits.append(1.0 if hit_indices else 0.0)
            recall_hits.append(1.0 if hit_indices else 0.0)  # single expected chunk per question here
            if results:
                context_scores.append(sum(r.score for r in results) / len(results))

        def _p(values: list[float], pct: float) -> float:
            if not values:
                return 0.0
            s = sorted(values)
            idx = min(len(s) - 1, int(round(pct * (len(s) - 1))))
            return s[idx]

        report = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "embedding_model_id": args.embedding_model,
            "git_commit": "no git repository in this environment",
            "eval_set": str(eval_set_path.relative_to(base_dir)),
            "qa_pair_count": len(qa_pairs),
            "top_k": args.top_k,
            "metrics": {
                "retrieval_precision_at_k": round(statistics.mean(precision_hits), 4),
                "retrieval_recall_at_k": round(statistics.mean(recall_hits), 4),
                "context_relevance_avg_cosine_similarity": round(statistics.mean(context_scores), 4),
                "citation_correctness": {
                    "value": round(statistics.mean(precision_hits), 4),
                    "note": (
                        "No generation stage exists yet (Phase 2.9), so the pre-generation citations "
                        "field is identical to the retrieved chunk set; this number is retrieval "
                        "precision@k used as a proxy until a real generation step produces its own "
                        "citations list to measure independently."
                    ),
                },
                "answer_faithfulness": {
                    "value": None,
                    "status": "not_measurable_yet",
                    "reason": "Requires a generated answer; real chat/comparison inference is Phase 2.9.",
                },
                "retrieval_latency_ms": {
                    "p50": round(_p(latencies_ms, 0.5), 2),
                    "p95": round(_p(latencies_ms, 0.95), 2),
                },
                "end_to_end_response_latency_ms": {
                    "value": None,
                    "status": "not_measurable_yet",
                    "reason": "Requires POST /conversations/{id}/messages, which does not exist yet (Phase 2.9).",
                },
            },
        }

        out_path = (base_dir / args.out) if not Path(args.out).is_absolute() else Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

        print(json.dumps(report, indent=2))
        print(f"\nWritten to {out_path}")
    finally:
        from app.models.file_tombstone import FileTombstone
        from app.models.job import Job
        from app.models.outbox import Outbox

        for document_id in document_ids.values():
            try:
                document_service.delete_document(db, document_id, user.id)
            except Exception:
                pass
        # This eval run's rows are throwaway, not real user data — hard-delete them (rather than
        # leaving the normal soft-delete tombstone trail) so the script is fully idempotent and
        # leaves no trace in the dev database between runs.
        job_ids = [j.id for j in db.query(Job).filter(Job.entity_type == "document").all() if j.entity_id in document_ids.values()]
        db.query(FileTombstone).filter(
            FileTombstone.entity_type == "document", FileTombstone.entity_id.in_(document_ids.values())
        ).delete(synchronize_session=False)
        db.query(Outbox).filter(Outbox.job_id.in_(job_ids)).delete(synchronize_session=False)
        db.query(Job).filter(Job.id.in_(job_ids)).delete(synchronize_session=False)
        db.query(Document).filter(Document.id.in_(document_ids.values())).delete(synchronize_session=False)
        db.query(User).filter(User.id == user.id).delete()
        db.commit()
        db.close()


if __name__ == "__main__":
    main()
