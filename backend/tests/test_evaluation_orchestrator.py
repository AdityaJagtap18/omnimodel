"""Tests for app/evaluation/orchestrator.py's aggregation step, independent of actual GPU
inference: seeds EvaluationRun/EvaluationMetricResult rows directly and calls
_aggregate_and_compare, the same function the real orchestrator calls after generation finishes.

Covers the display-gap fix: a metric that was enabled for a run but could not be calculated for
any example (e.g. the dataset never supplied the ground truth it needs) must still show up in the
run-level results with an honest non-calculated status, not vanish silently.
"""

import uuid

from app.evaluation import registry
from app.evaluation.orchestrator import _aggregate_and_compare
from app.models.evaluation import (
    EvaluationComparison,
    EvaluationDataset,
    EvaluationMetricResult,
    EvaluationRun,
)
from app.models.user import User


def _make_run(db_session, enabled_metrics, task_type="information_extraction"):
    user = User(email=f"evaltest-{uuid.uuid4().hex[:8]}@example.com", password_hash="x", name="Eval Test", role="admin")
    db_session.add(user)
    db_session.flush()

    dataset = EvaluationDataset(
        display_id=f"EVALDS-TEST-{uuid.uuid4().hex[:8]}",
        name="orchestrator test dataset",
        format="jsonl",
        task_types=[task_type],
        row_count=2,
        size_bytes=10,
        checksum_sha256="0" * 64,
        storage_path="/tmp/does-not-matter.jsonl",
        original_filename="does-not-matter.jsonl",
        validation_status="valid",
        created_by=user.id,
    )
    db_session.add(dataset)
    db_session.flush()

    run = EvaluationRun(
        display_id=f"EVAL-TEST-{uuid.uuid4().hex[:8]}",
        name="orchestrator aggregation test",
        dataset_id=dataset.id,
        task_type=task_type,
        evaluation_mode="model_only",
        baseline_model_id="base",
        candidate_model_id="candidate",
        generation_config={},
        enabled_metrics=enabled_metrics,
        status="running",
        created_by=user.id,
    )
    db_session.add(run)
    db_session.flush()
    return run


class TestMissingGroundTruthDisplayGap:
    def test_metric_missing_ground_truth_everywhere_gets_placeholder_row(self, db_session):
        """exact_match requires reference_output. If every example in the run lacks it, the
        metric must still appear in the run-level aggregate as status=missing_ground_truth, not
        be silently dropped (the bug: app/evaluation/orchestrator.py's old `if not
        paired_baseline: continue` skipped creating any row at all)."""
        run = _make_run(db_session, enabled_metrics=["exact_match"], task_type="question_answering")

        for example_key in ("q1", "q2"):
            for role in ("baseline", "candidate"):
                db_session.add(
                    EvaluationMetricResult(
                        run_id=run.id, metric_name="exact_match", model_role=role, example_key=example_key,
                        value=None, status=registry.STATUS_MISSING_GROUND_TRUTH,
                        error_detail="reference_output not provided", direction="higher_is_better",
                    )
                )
        db_session.commit()

        _aggregate_and_compare(db_session, run, examples=[])

        aggregates = (
            db_session.query(EvaluationMetricResult)
            .filter_by(run_id=run.id, metric_name="exact_match", example_key=None)
            .all()
        )
        by_role = {a.model_role: a for a in aggregates}
        assert set(by_role) == {"baseline", "candidate"}
        for role, row in by_role.items():
            assert row.status == registry.STATUS_MISSING_GROUND_TRUTH
            assert row.value is None
            assert row.error_detail == "reference_output not provided"

        # No comparison row should be fabricated -- there is nothing calculable to compare.
        assert db_session.query(EvaluationComparison).filter_by(run_id=run.id).count() == 0

    def test_metric_calculated_for_both_roles_still_produces_normal_aggregate(self, db_session):
        """Sanity check that the fix didn't disturb the ordinary, already-working path: a metric
        with real paired calculated values still produces a normal aggregate + comparison row."""
        run = _make_run(db_session, enabled_metrics=["exact_match"], task_type="question_answering")

        for example_key, b_val, c_val in (("q1", 1.0, 1.0), ("q2", 0.0, 1.0)):
            db_session.add(
                EvaluationMetricResult(
                    run_id=run.id, metric_name="exact_match", model_role="baseline", example_key=example_key,
                    value=b_val, status=registry.STATUS_CALCULATED, direction="higher_is_better",
                )
            )
            db_session.add(
                EvaluationMetricResult(
                    run_id=run.id, metric_name="exact_match", model_role="candidate", example_key=example_key,
                    value=c_val, status=registry.STATUS_CALCULATED, direction="higher_is_better",
                )
            )
        db_session.commit()

        _aggregate_and_compare(db_session, run, examples=[])

        aggregates = (
            db_session.query(EvaluationMetricResult)
            .filter_by(run_id=run.id, metric_name="exact_match", example_key=None)
            .all()
        )
        by_role = {a.model_role: a for a in aggregates}
        assert by_role["baseline"].status == registry.STATUS_CALCULATED
        assert by_role["baseline"].value == 0.5
        assert by_role["candidate"].value == 1.0

        comparison = db_session.query(EvaluationComparison).filter_by(run_id=run.id, metric_name="exact_match").one()
        assert comparison.baseline_score == 0.5
        assert comparison.candidate_score == 1.0

    def test_mixed_statuses_reports_most_common_non_calculated_status(self, db_session):
        """If a role's examples failed for a mix of reasons (never all the same), the placeholder
        reports the most frequent one rather than refusing to report anything -- still strictly
        more informative than the old silent-drop behavior, and never fabricates a value."""
        run = _make_run(db_session, enabled_metrics=["exact_match"], task_type="question_answering")

        statuses = [
            registry.STATUS_MISSING_GROUND_TRUTH,
            registry.STATUS_MISSING_GROUND_TRUTH,
            registry.STATUS_FAILED,
        ]
        for i, status in enumerate(statuses):
            db_session.add(
                EvaluationMetricResult(
                    run_id=run.id, metric_name="exact_match", model_role="baseline", example_key=f"q{i}",
                    value=None, status=status, direction="higher_is_better",
                )
            )
            db_session.add(
                EvaluationMetricResult(
                    run_id=run.id, metric_name="exact_match", model_role="candidate", example_key=f"q{i}",
                    value=None, status=registry.STATUS_MISSING_GROUND_TRUTH, direction="higher_is_better",
                )
            )
        db_session.commit()

        _aggregate_and_compare(db_session, run, examples=[])

        aggregates = (
            db_session.query(EvaluationMetricResult)
            .filter_by(run_id=run.id, metric_name="exact_match", example_key=None)
            .all()
        )
        by_role = {a.model_role: a for a in aggregates}
        assert by_role["baseline"].status == registry.STATUS_MISSING_GROUND_TRUTH  # 2 of 3, most common
        assert by_role["candidate"].status == registry.STATUS_MISSING_GROUND_TRUTH
        assert by_role["baseline"].value is None
