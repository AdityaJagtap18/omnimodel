"""Paired statistical comparison between a baseline and a candidate model's per-example scores on
the same metric (framework spec §7). Every function here operates on two equal-length sequences of
per-example scores for the *same* examples, in the *same* order -- the orchestrator is responsible
for that pairing; this module never re-derives it.
"""

import math
from dataclasses import dataclass

import numpy as np


@dataclass
class PairedComparison:
    baseline_score: float
    candidate_score: float
    absolute_diff: float
    relative_pct: float | None
    n_improved: int
    n_regressed: int
    n_tied: int
    test_method: str | None
    p_value: float | None
    effect_size: float | None
    ci_low: float | None
    ci_high: float | None
    sample_count: int
    assumptions_note: str | None


def _direction_sign(direction: str) -> int:
    return 1 if direction == "higher_is_better" else -1


def compare_continuous(
    baseline_values: list[float],
    candidate_values: list[float],
    direction: str,
    n_bootstrap: int = 2000,
    seed: int = 42,
) -> PairedComparison:
    """For a continuous per-example score (e.g. token_f1, rouge1_f1). Reports the paired
    improvement counts, a bootstrap confidence interval on the mean difference, and a Wilcoxon
    signed-rank test -- chosen over a paired t-test because per-example metric scores are bounded
    in [0, 1] and rarely normally distributed, so the t-test's normality assumption is not
    defensible here without checking it per run (which this pass does not do automatically)."""
    n = len(baseline_values)
    assert n == len(candidate_values)
    sign = _direction_sign(direction)
    diffs = [sign * (c - b) for b, c in zip(baseline_values, candidate_values)]

    baseline_mean = sum(baseline_values) / n if n else 0.0
    candidate_mean = sum(candidate_values) / n if n else 0.0
    absolute_diff = sign * (candidate_mean - baseline_mean)
    relative_pct = None
    if baseline_mean != 0:
        relative_pct = (absolute_diff / abs(baseline_mean)) * 100

    n_improved = sum(1 for d in diffs if d > 1e-9)
    n_regressed = sum(1 for d in diffs if d < -1e-9)
    n_tied = n - n_improved - n_regressed

    if n < 5:
        return PairedComparison(
            baseline_score=baseline_mean, candidate_score=candidate_mean, absolute_diff=absolute_diff,
            relative_pct=relative_pct, n_improved=n_improved, n_regressed=n_regressed, n_tied=n_tied,
            test_method=None, p_value=None, effect_size=None, ci_low=None, ci_high=None,
            sample_count=n, assumptions_note="fewer than 5 paired examples: no significance test run",
        )

    rng = np.random.default_rng(seed)
    arr = np.array(diffs)
    boot_means = np.array([rng.choice(arr, size=n, replace=True).mean() for _ in range(n_bootstrap)])
    ci_low, ci_high = float(np.percentile(boot_means, 2.5)), float(np.percentile(boot_means, 97.5))

    p_value = None
    effect_size = None
    assumptions_note = None
    if n_improved + n_regressed == 0:
        assumptions_note = "every paired example tied: Wilcoxon is undefined for an all-zero difference sample"
    else:
        from scipy import stats

        try:
            statistic, p_value = stats.wilcoxon(arr, zero_method="wilcox", alternative="two-sided")
            # Matched-pairs rank-biserial correlation as the effect size for Wilcoxon.
            n_nonzero = n_improved + n_regressed
            effect_size = (n_improved - n_regressed) / n_nonzero if n_nonzero else None
        except ValueError as exc:
            assumptions_note = f"Wilcoxon could not be computed: {exc}"

    return PairedComparison(
        baseline_score=baseline_mean, candidate_score=candidate_mean, absolute_diff=absolute_diff,
        relative_pct=relative_pct, n_improved=n_improved, n_regressed=n_regressed, n_tied=n_tied,
        test_method="wilcoxon_signed_rank" if p_value is not None else None,
        p_value=p_value, effect_size=effect_size, ci_low=ci_low, ci_high=ci_high,
        sample_count=n, assumptions_note=assumptions_note,
    )


def compare_binary(
    baseline_correct: list[bool],
    candidate_correct: list[bool],
) -> PairedComparison:
    """For a binary per-example score (e.g. exact_match, classification_correct). Uses McNemar's
    test on the discordant pairs, which is the standard paired test for this exact situation
    (two classifiers' correct/incorrect verdicts on the same items) rather than an independent-
    samples test that would ignore the pairing."""
    n = len(baseline_correct)
    assert n == len(candidate_correct)
    baseline_mean = sum(baseline_correct) / n if n else 0.0
    candidate_mean = sum(candidate_correct) / n if n else 0.0
    absolute_diff = candidate_mean - baseline_mean
    relative_pct = (absolute_diff / baseline_mean) * 100 if baseline_mean != 0 else None

    n_improved = sum(1 for b, c in zip(baseline_correct, candidate_correct) if (not b) and c)
    n_regressed = sum(1 for b, c in zip(baseline_correct, candidate_correct) if b and (not c))
    n_tied = n - n_improved - n_regressed

    if n < 5:
        return PairedComparison(
            baseline_score=baseline_mean, candidate_score=candidate_mean, absolute_diff=absolute_diff,
            relative_pct=relative_pct, n_improved=n_improved, n_regressed=n_regressed, n_tied=n_tied,
            test_method=None, p_value=None, effect_size=None, ci_low=None, ci_high=None,
            sample_count=n, assumptions_note="fewer than 5 paired examples: no significance test run",
        )

    discordant = n_improved + n_regressed
    p_value = None
    assumptions_note = None
    if discordant == 0:
        assumptions_note = "no discordant pairs (baseline and candidate agreed on every example): McNemar is undefined"
    else:
        from scipy.stats import binomtest

        # Exact McNemar test = a two-sided exact binomial test on the discordant pairs.
        result = binomtest(n_improved, discordant, 0.5, alternative="two-sided")
        p_value = result.pvalue

    effect_size = (n_improved - n_regressed) / discordant if discordant else None

    rng = np.random.default_rng(42)
    diffs = np.array([int(c) - int(b) for b, c in zip(baseline_correct, candidate_correct)])
    boot_means = np.array([rng.choice(diffs, size=n, replace=True).mean() for _ in range(2000)])
    ci_low, ci_high = float(np.percentile(boot_means, 2.5)), float(np.percentile(boot_means, 97.5))

    return PairedComparison(
        baseline_score=baseline_mean, candidate_score=candidate_mean, absolute_diff=absolute_diff,
        relative_pct=relative_pct, n_improved=n_improved, n_regressed=n_regressed, n_tied=n_tied,
        test_method="mcnemar_exact" if p_value is not None else None,
        p_value=p_value, effect_size=effect_size, ci_low=ci_low, ci_high=ci_high,
        sample_count=n, assumptions_note=assumptions_note,
    )


def holm_correction(p_values: list[tuple[str, float]]) -> dict[str, float]:
    """Holm-Bonferroni step-down correction across multiple metrics tested in the same run, so a
    run that enables many metrics doesn't inflate its false-positive rate for "is X significantly
    better" across all of them. Returns {metric_name: corrected_p_value}."""
    m = len(p_values)
    if m == 0:
        return {}
    sorted_pairs = sorted(p_values, key=lambda x: x[1])
    corrected: dict[str, float] = {}
    running_max = 0.0
    for i, (name, p) in enumerate(sorted_pairs):
        adjusted = min(1.0, (m - i) * p)
        running_max = max(running_max, adjusted)
        corrected[name] = running_max
    return corrected
