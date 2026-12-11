"""Real model-evaluation harness, built for the independent verification audit
(docs/product/INDEPENDENT_VERIFICATION_AUDIT.md).

Unlike `run_rag_eval.py` (retrieval only), this exercises REAL generation: it logs into the real
running backend (http://localhost:8010), calls the real `POST /compare` endpoint for a small,
hand-written set of test cases against the real base model and each real trained model that
currently exists in this database, polls the real job queue for completion, and records the
model's real text output, real latency, and real token count. No response is fabricated, no
metric is invented: a case counts as "correct" only when the model's real output contains the
expected answer substring (case-insensitive), and nothing else is scored as correct or incorrect
by guesswork.

This is intentionally a small set (6 cases x 3 trained models = 18 real `/compare` calls, each of
which runs two real generations) rather than a large one, so a single run completes in a few
minutes against a single consumer GPU rather than requiring a dedicated eval cluster -- consistent
with this project's "no superficial completeness" rule: a small, 100% real eval beats a large one
that times out or gets mocked to finish faster.

Usage (requires the real backend + worker-gpu already running):
    PYTHONUTF8=1 .venv/Scripts/python.exe tests/eval/run_model_eval.py
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import requests

API_BASE = "http://localhost:8010/api/v1"
OUT_DIR = Path(__file__).resolve().parents[3] / "docs" / "product" / "eval"
RESULTS_JSON = OUT_DIR / "model_eval_results.json"


@dataclass
class TestCase:
    id: str
    prompt: str
    expected_substrings: list[str]  # case-insensitive; ANY matching counts as correct
    category: str


TEST_CASES: list[TestCase] = [
    TestCase("arith-1", "What is 6 plus 7? Answer with just the number.", ["13"], "arithmetic"),
    TestCase("arith-2", "What is 9 plus 8? Answer with just the number.", ["17"], "arithmetic"),
    TestCase("arith-3", "What is 15 minus 6? Answer with just the number.", ["9"], "arithmetic"),
    TestCase("fact-1", "What is the capital of France?", ["paris"], "factual"),
    TestCase("fact-2", "What is the capital of Japan?", ["tokyo"], "factual"),
    TestCase("fact-3", "How many days are in a week?", ["7", "seven"], "factual"),
]


def _login(session: requests.Session, email: str, password: str) -> None:
    resp = session.post(f"{API_BASE}/auth/login", json={"email": email, "password": password})
    resp.raise_for_status()
    token = resp.json()["accessToken"]
    session.headers["Authorization"] = f"Bearer {token}"


def _poll_job(session: requests.Session, job_id: str, timeout_s: float = 120.0) -> dict:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        resp = session.get(f"{API_BASE}/jobs/{job_id}")
        resp.raise_for_status()
        body = resp.json()
        if body["status"] in ("completed", "failed"):
            return body
        time.sleep(1.0)
    raise TimeoutError(f"job {job_id} did not finish within {timeout_s}s")


def _is_correct(response_text: str, expected: list[str]) -> bool:
    lowered = response_text.lower()
    return any(exp.lower() in lowered for exp in expected)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    _login(session, "demo@docutune-test.com", "demo-password-1")

    models_resp = session.get(f"{API_BASE}/models/trained")
    models_resp.raise_for_status()
    trained_models = models_resp.json()
    base_resp = session.get(f"{API_BASE}/models/base")
    base_resp.raise_for_status()
    base_models = base_resp.json()
    base_model_id = next(m["id"] for m in base_models if m["id"] == "qwen2.5-1.5b-instruct")

    # Pick up to 3 distinct, real trained models on this base model, preferring one of each
    # adaptation method where available, so the comparison spans QLoRA/LoRA/Full, not 3 QLoRA runs.
    by_method: dict[str, dict] = {}
    for m in trained_models:
        if m.get("status") not in ("ready", "deployed"):
            continue
        method = m["adaptationMethod"].lower()
        by_method.setdefault(method, m)
    selected = list(by_method.values())[:3]

    print(f"Evaluating against base model '{base_model_id}' and {len(selected)} trained model(s):")
    for m in selected:
        print(f"  - {m['id']} ({m['adaptationMethod']})")

    run_started = datetime.now(timezone.utc).isoformat()
    results: list[dict] = []

    for trained in selected:
        trained_id = trained["id"]
        for case in TEST_CASES:
            resp = session.post(
                f"{API_BASE}/compare",
                json={"prompt": case.prompt, "baseModelId": base_model_id, "trainedModelId": trained_id},
            )
            resp.raise_for_status()
            job_id = resp.json()["jobId"]
            job = _poll_job(session, job_id)
            if job["status"] != "completed":
                print(f"  [FAILED] {case.id} vs {trained_id}: job {job_id} -> {job.get('error')}")
                continue
            result = job["result"]
            for role, entry in (("base", result["base"]), ("trained", result["trained"])):
                correct = _is_correct(entry["response"], case.expected_substrings)
                results.append(
                    {
                        "case_id": case.id,
                        "category": case.category,
                        "prompt": case.prompt,
                        "expected_substrings": case.expected_substrings,
                        "role": role,
                        "model_id": entry["modelId"],
                        "model_label": entry["modelLabel"],
                        "response": entry["response"],
                        "latency_ms": entry["latencyMs"],
                        "token_count": entry["tokenCount"],
                        "correct": correct,
                    }
                )
                print(
                    f"  [{ 'OK' if correct else 'MISS' }] {case.id} / {entry['modelLabel']}: "
                    f"{entry['response'][:60]!r} ({entry['latencyMs']:.0f}ms, {entry['tokenCount']} tok)"
                )

    payload = {
        "run_started_at": run_started,
        "run_finished_at": datetime.now(timezone.utc).isoformat(),
        "base_model_id": base_model_id,
        "evaluated_trained_models": [m["id"] for m in selected],
        "test_case_count": len(TEST_CASES),
        "results": results,
    }
    RESULTS_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"\nWrote {len(results)} real result rows to {RESULTS_JSON}")


if __name__ == "__main__":
    main()
