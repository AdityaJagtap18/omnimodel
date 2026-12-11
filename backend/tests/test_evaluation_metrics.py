"""Deterministic correctness tests for the Evaluation Lab metric engine
(app/evaluation/*). Every expected value here is hand-computed, not merely "a number came back" --
per the audit's own rule: "Do not merely test that a metric returns a number. Verify its numerical
correctness."
"""

import pytest

from app.evaluation import statistics
from app.evaluation.dataset_validator import validate_dataset
from app.evaluation.metrics.classification_metrics import compute_classification_report, extract_predicted_label
from app.evaluation.registry import STATUS_CALCULATED, STATUS_MISSING_GROUND_TRUTH, get_loaded


class TestExactMatch:
    def test_identical_after_normalization(self):
        m = get_loaded("exact_match")
        r = m.compute(output_text="The capital is Paris.", reference_output="the capital is paris")
        assert r.status == STATUS_CALCULATED
        assert r.value == 1.0

    def test_different(self):
        m = get_loaded("exact_match")
        r = m.compute(output_text="Paris", reference_output="London")
        assert r.status == STATUS_CALCULATED
        assert r.value == 0.0

    def test_missing_ground_truth(self):
        m = get_loaded("exact_match")
        r = m.compute(output_text="Paris", reference_output=None)
        assert r.status == STATUS_MISSING_GROUND_TRUTH
        assert r.value is None


class TestTokenF1:
    def test_partial_overlap_hand_computed(self):
        # Normalization strips articles ("the", "a", "an") before tokenizing (SQuAD-style).
        # pred: "the cat sat on the mat"   -> "cat sat on mat"   (4 tokens)
        # ref:  "the cat sat on the floor" -> "cat sat on floor" (4 tokens)
        # common tokens (multiset intersection): cat, sat, on -> 3
        # precision = 3/4, recall = 3/4, f1 = 0.75
        m = get_loaded("token_f1")
        r = m.compute(output_text="the cat sat on the mat", reference_output="the cat sat on the floor")
        assert r.status == STATUS_CALCULATED
        assert r.value == pytest.approx(0.75, abs=1e-6)

    def test_perfect_match(self):
        m = get_loaded("token_f1")
        r = m.compute(output_text="hello world", reference_output="hello world")
        assert r.value == 1.0

    def test_no_overlap(self):
        m = get_loaded("token_f1")
        r = m.compute(output_text="completely different", reference_output="unrelated text here")
        assert r.value == 0.0


class TestRouge:
    def test_identical_text_scores_one(self):
        m = get_loaded("rouge1_f1")
        r = m.compute(output_text="the quick brown fox jumps", reference_output="the quick brown fox jumps")
        assert r.status == STATUS_CALCULATED
        assert r.value == pytest.approx(1.0, abs=1e-6)

    def test_disjoint_text_scores_zero(self):
        m = get_loaded("rouge1_f1")
        r = m.compute(output_text="alpha beta gamma", reference_output="delta epsilon zeta")
        assert r.value == pytest.approx(0.0, abs=1e-6)


class TestBleu:
    def test_identical_sentence_scores_near_one(self):
        m = get_loaded("bleu")
        r = m.compute(output_text="the cat sat on the mat", reference_output="the cat sat on the mat")
        assert r.status == STATUS_CALCULATED
        assert r.value == pytest.approx(1.0, abs=1e-6)


class TestJsonExtraction:
    def test_json_validity_true_with_surrounding_prose(self):
        m = get_loaded("json_validity")
        r = m.compute(output_text='Here is the answer: {"total": 42} -- hope that helps!')
        assert r.value == 1.0

    def test_json_validity_false_for_plain_text(self):
        m = get_loaded("json_validity")
        r = m.compute(output_text="I cannot determine this from the document.")
        assert r.value == 0.0

    def test_field_f1_hand_computed(self):
        # expected has 3 top-level fields; output has 2 of them correct (name, total) and 1 extra
        # field (currency) not in the expected schema.
        # precision = correct/parsed = 2/3, recall = correct/expected = 2/3, f1 = 2/3
        m = get_loaded("field_f1")
        r = m.compute(
            output_text='{"name": "Acme Corp", "total": "42", "currency": "USD"}',
            expected_json={"name": "Acme Corp", "total": 42, "date": "2024-01-01"},
        )
        assert r.status == STATUS_CALCULATED
        assert r.value == pytest.approx(2 / 3, abs=1e-6)

    def test_missing_field_rate_hand_computed(self):
        m = get_loaded("missing_field_rate")
        r = m.compute(
            output_text='{"name": "Acme Corp"}',
            expected_json={"name": "Acme Corp", "total": 42, "date": "2024-01-01"},
        )
        assert r.value == pytest.approx(2 / 3, abs=1e-6)

    def test_nested_object_compared_recursively(self):
        m = get_loaded("field_f1")
        r = m.compute(
            output_text='{"invoice": {"total": 100, "currency": "USD"}}',
            expected_json={"invoice": {"total": 100, "currency": "EUR"}},
        )
        # flattened expected: invoice.total=100 (correct), invoice.currency=EUR (wrong) -> recall 1/2
        # flattened parsed: invoice.total=100 (correct), invoice.currency=USD (not in expected's
        # values so wrong) -> precision 1/2 -> f1 = 0.5
        assert r.value == pytest.approx(0.5, abs=1e-6)


class TestClassificationReport:
    def test_accuracy_and_confusion_matrix_hand_computed(self):
        y_true = ["cat", "dog", "cat", "dog", "cat"]
        y_pred = ["cat", "dog", "dog", "dog", "cat"]  # one cat misclassified as dog
        report = compute_classification_report(y_true, y_pred, labels=["cat", "dog"])
        assert report["accuracy"].value == pytest.approx(0.8, abs=1e-9)
        # precision_macro / recall_macro hand-computed (only real labels "cat"/"dog" are scored --
        # no unmatched prediction occurred in this fixture, so no phantom third class is added):
        # cat: precision = 2/2 = 1.0 (no false positives for cat), recall = 2/3
        # dog: precision = 2/3, recall = 2/2 = 1.0
        # macro precision = (1.0 + 2/3)/2 = 5/6; macro recall = (2/3 + 1.0)/2 = 5/6
        assert report["precision_macro"].value == pytest.approx(5 / 6, abs=1e-6)
        assert report["recall_macro"].value == pytest.approx(5 / 6, abs=1e-6)

    def test_unmatched_prediction_counts_as_wrong_not_excluded(self):
        y_true = ["cat", "dog"]
        y_pred = ["cat", None]  # model's output didn't match any known label
        report = compute_classification_report(y_true, y_pred, labels=["cat", "dog"])
        assert report["accuracy"].value == pytest.approx(0.5, abs=1e-9)

    def test_insufficient_data_below_two_examples(self):
        report = compute_classification_report(["cat"], ["cat"], labels=["cat", "dog"])
        assert report["accuracy"].status == "insufficient_data"


class TestExtractPredictedLabel:
    def test_exact_match(self):
        assert extract_predicted_label("Dog", ["Cat", "Dog"]) == "Dog"

    def test_substring_match_in_sentence(self):
        assert extract_predicted_label("I believe this is a Dog.", ["Cat", "Dog"]) == "Dog"

    def test_no_match_returns_none_not_a_guess(self):
        assert extract_predicted_label("I cannot tell.", ["Cat", "Dog"]) is None

    def test_ambiguous_match_returns_none(self):
        # both "Cat" and "Dog" literally appear -- must not guess either
        assert extract_predicted_label("Could be a Cat or a Dog.", ["Cat", "Dog"]) is None


class TestPairedStatistics:
    def test_mcnemar_hand_computed(self):
        # 3 examples flip from wrong->right (improved), 0 flip right->wrong (regressed): exact
        # two-sided binomial test on 3 discordant pairs, p=0.5 -> p = 2 * 0.5**3 = 0.25
        baseline = [True, False, True, False, True, False, True, False, True, False]
        candidate = [True, True, True, True, True, True, True, False, True, False]
        r = statistics.compare_binary(baseline, candidate)
        assert r.n_improved == 3
        assert r.n_regressed == 0
        assert r.test_method == "mcnemar_exact"
        assert r.p_value == pytest.approx(0.25, abs=1e-9)

    def test_wilcoxon_all_improved_hand_computed(self):
        # candidate strictly greater than baseline on all 10 pairs -> minimum possible two-sided
        # Wilcoxon p-value for n=10 is 2*(1/2)**10
        baseline = [0.5, 0.6, 0.4, 0.55, 0.5, 0.45, 0.6, 0.5, 0.55, 0.5]
        candidate = [0.7, 0.75, 0.6, 0.8, 0.65, 0.7, 0.75, 0.6, 0.8, 0.7]
        r = statistics.compare_continuous(baseline, candidate, direction="higher_is_better")
        assert r.n_improved == 10
        assert r.n_regressed == 0
        assert r.p_value == pytest.approx(2 * (0.5 ** 10), abs=1e-9)

    def test_lower_is_better_flips_improvement_direction(self):
        # for a lower-is-better metric, a candidate with LOWER values counts as "improved"
        baseline = [1.0, 1.0, 1.0, 1.0, 1.0]
        candidate = [0.5, 0.5, 0.5, 0.5, 0.5]
        r = statistics.compare_continuous(baseline, candidate, direction="lower_is_better")
        assert r.n_improved == 5
        assert r.n_regressed == 0
        assert r.absolute_diff == pytest.approx(0.5, abs=1e-9)

    def test_too_few_examples_skips_significance_test(self):
        r = statistics.compare_binary([True, False], [True, True])
        assert r.test_method is None
        assert r.p_value is None
        assert "fewer than 5" in r.assumptions_note

    def test_holm_correction_hand_computed(self):
        corrected = statistics.holm_correction([("a", 0.01), ("b", 0.04), ("c", 0.5)])
        assert corrected["a"] == pytest.approx(0.03, abs=1e-9)
        assert corrected["b"] == pytest.approx(0.08, abs=1e-9)
        assert corrected["c"] == pytest.approx(0.5, abs=1e-9)


class TestDatasetValidator:
    def test_valid_rows_loaded_and_invalid_rows_reported(self):
        import json

        raw = "\n".join(
            [
                json.dumps({"id": "q1", "input": "What is the capital of France?", "reference_output": "Paris"}),
                "not valid json at all",
                json.dumps({"input": "missing a reference output, still loadable"}),
            ]
        ).encode("utf-8")
        result = validate_dataset(raw, "jsonl", default_task_type="question_answering")
        assert result.valid is True
        assert result.row_count == 3
        assert len(result.examples) == 2
        assert len(result.issues) == 1
        assert result.examples[0]["example_key"] == "q1"
        assert result.examples[1]["reference_output"] is None

    def test_all_rows_invalid_is_not_valid(self):
        raw = b"not json\nalso not json"
        result = validate_dataset(raw, "jsonl", default_task_type="question_answering")
        assert result.valid is False
        assert len(result.examples) == 0

    def test_unknown_task_type_rejected(self):
        import json

        raw = json.dumps({"input": "x", "task_type": "not_a_real_task_type"}).encode("utf-8")
        result = validate_dataset(raw, "jsonl", default_task_type=None)
        assert result.valid is False
        assert any("unknown task_type" in i.message for i in result.issues)
