"""Text generation / QA / summarization metrics (framework spec §6.1, §6.2, §6.5).

These are lexical-overlap or embedding-similarity metrics. None of them establish factual
correctness on their own -- the docstrings and the metric reference doc say so explicitly, per the
framework spec's own instruction not to oversell them.
"""

import re
import string

from app.evaluation.registry import (
    STATUS_CALCULATED,
    STATUS_FAILED,
    STATUS_INSUFFICIENT_DATA,
    STATUS_MISSING_GROUND_TRUTH,
    MetricDefinition,
    MetricValue,
    register,
)

_ARTICLES = re.compile(r"\b(a|an|the)\b", re.IGNORECASE)
_PUNCT_TABLE = str.maketrans("", "", string.punctuation)


def _normalize(text: str) -> str:
    """SQuAD-style normalization: lowercase, strip articles/punctuation, collapse whitespace."""
    text = text.lower()
    text = _ARTICLES.sub(" ", text)
    text = text.translate(_PUNCT_TABLE)
    return " ".join(text.split())


def _tokens(text: str) -> list[str]:
    return _normalize(text).split()


# ---------------------------------------------------------------------------
# Exact Match
# ---------------------------------------------------------------------------
def _compute_exact_match(output_text: str, reference_output: str | None, **_) -> MetricValue:
    if not reference_output:
        return MetricValue(status=STATUS_MISSING_GROUND_TRUTH)
    try:
        match = 1.0 if _normalize(output_text) == _normalize(reference_output) else 0.0
        return MetricValue(status=STATUS_CALCULATED, value=match)
    except Exception as exc:  # noqa: BLE001
        return MetricValue(status=STATUS_FAILED, error_detail=str(exc)[:500])


register(
    MetricDefinition(
        name="exact_match",
        description="1.0 if the normalized output exactly equals the normalized reference, else 0.0. "
        "Normalization follows the standard SQuAD convention (lowercase, strip articles/punctuation, "
        "collapse whitespace).",
        category="text_generation",
        task_types=(),
        required_inputs=("reference_output",),
        direction="higher_is_better",
        unit="fraction",
        compute=_compute_exact_match,
    )
)


# ---------------------------------------------------------------------------
# Token-level Precision / Recall / F1
# ---------------------------------------------------------------------------
def _token_prf(output_text: str, reference_output: str) -> tuple[float, float, float]:
    pred_tokens = _tokens(output_text)
    ref_tokens = _tokens(reference_output)
    if not pred_tokens and not ref_tokens:
        return 1.0, 1.0, 1.0
    if not pred_tokens or not ref_tokens:
        return 0.0, 0.0, 0.0
    from collections import Counter

    common = Counter(pred_tokens) & Counter(ref_tokens)
    num_same = sum(common.values())
    if num_same == 0:
        return 0.0, 0.0, 0.0
    precision = num_same / len(pred_tokens)
    recall = num_same / len(ref_tokens)
    f1 = 2 * precision * recall / (precision + recall)
    return precision, recall, f1


def _make_token_prf_metric(which: str):
    idx = {"precision": 0, "recall": 1, "f1": 2}[which]

    def _compute(output_text: str, reference_output: str | None, **_) -> MetricValue:
        if not reference_output:
            return MetricValue(status=STATUS_MISSING_GROUND_TRUTH)
        try:
            value = _token_prf(output_text, reference_output)[idx]
            return MetricValue(status=STATUS_CALCULATED, value=value)
        except Exception as exc:  # noqa: BLE001
            return MetricValue(status=STATUS_FAILED, error_detail=str(exc)[:500])

    return _compute


register(
    MetricDefinition(
        name="token_precision",
        description="Fraction of the generated output's (normalized) tokens that also appear in the "
        "reference output, with repetition counted via multiset intersection (SQuAD-style).",
        category="qa",
        task_types=(),
        required_inputs=("reference_output",),
        direction="higher_is_better",
        unit="fraction",
        compute=_make_token_prf_metric("precision"),
    )
)
register(
    MetricDefinition(
        name="token_recall",
        description="Fraction of the reference output's (normalized) tokens recovered by the generated output.",
        category="qa",
        task_types=(),
        required_inputs=("reference_output",),
        direction="higher_is_better",
        unit="fraction",
        compute=_make_token_prf_metric("recall"),
    )
)
register(
    MetricDefinition(
        name="token_f1",
        description="Harmonic mean of token_precision and token_recall. The standard SQuAD-style "
        "generative-QA metric; more forgiving than exact_match for partially-correct answers.",
        category="qa",
        task_types=(),
        required_inputs=("reference_output",),
        direction="higher_is_better",
        unit="fraction",
        compute=_make_token_prf_metric("f1"),
    )
)


# ---------------------------------------------------------------------------
# ROUGE-1 / ROUGE-2 / ROUGE-L  (real rouge-score library, not a hand-rolled approximation)
# ---------------------------------------------------------------------------
_rouge_scorer = None


def _get_rouge_scorer():
    global _rouge_scorer
    if _rouge_scorer is None:
        from rouge_score import rouge_scorer

        _rouge_scorer = rouge_scorer.RougeScorer(["rouge1", "rouge2", "rougeL"], use_stemmer=True)
    return _rouge_scorer


def _make_rouge_metric(key: str, field: str):
    def _compute(output_text: str, reference_output: str | None, **_) -> MetricValue:
        if not reference_output:
            return MetricValue(status=STATUS_MISSING_GROUND_TRUTH)
        if not output_text.strip() or not reference_output.strip():
            return MetricValue(status=STATUS_CALCULATED, value=0.0)
        try:
            scores = _get_rouge_scorer().score(reference_output, output_text)
            value = getattr(scores[key], field)
            return MetricValue(status=STATUS_CALCULATED, value=float(value))
        except Exception as exc:  # noqa: BLE001
            return MetricValue(status=STATUS_FAILED, error_detail=str(exc)[:500])

    return _compute


for _rouge_key, _rouge_name in (("rouge1", "ROUGE-1"), ("rouge2", "ROUGE-2"), ("rougeL", "ROUGE-L")):
    register(
        MetricDefinition(
            name=f"{_rouge_key.lower()}_f1",
            description=f"{_rouge_name} F-measure (lexical n-gram / longest-common-subsequence overlap "
            "against the reference), computed by the real `rouge-score` library. A lexical overlap "
            "metric -- high lexical overlap does not by itself prove factual correctness.",
            category="summarization",
            task_types=(),
            required_inputs=("reference_output",),
            direction="higher_is_better",
            unit="fraction",
            compute=_make_rouge_metric(_rouge_key, "fmeasure"),
        )
    )


# ---------------------------------------------------------------------------
# BLEU (sacrebleu, the standard reference implementation)
# ---------------------------------------------------------------------------
def _compute_bleu(output_text: str, reference_output: str | None, **_) -> MetricValue:
    if not reference_output:
        return MetricValue(status=STATUS_MISSING_GROUND_TRUTH)
    if not output_text.strip():
        return MetricValue(status=STATUS_CALCULATED, value=0.0)
    try:
        import sacrebleu

        score = sacrebleu.sentence_bleu(output_text, [reference_output]).score  # 0-100 scale
        return MetricValue(status=STATUS_CALCULATED, value=score / 100.0)
    except Exception as exc:  # noqa: BLE001
        return MetricValue(status=STATUS_FAILED, error_detail=str(exc)[:500])


register(
    MetricDefinition(
        name="bleu",
        description="Sentence-level BLEU (sacrebleu's reference implementation), rescaled from its "
        "native 0-100 to a 0-1 fraction. A lexical n-gram precision metric designed for machine "
        "translation; on short, single-reference QA/extraction answers it is a weak, noisy signal.",
        category="text_generation",
        task_types=(),
        required_inputs=("reference_output",),
        direction="higher_is_better",
        unit="fraction",
        compute=_compute_bleu,
    )
)


# ---------------------------------------------------------------------------
# Semantic Similarity (reuses the app's own real embedding model -- bge-small-en-v1.5)
# ---------------------------------------------------------------------------
def _compute_semantic_similarity(output_text: str, reference_output: str | None, **_) -> MetricValue:
    if not reference_output:
        return MetricValue(status=STATUS_MISSING_GROUND_TRUTH)
    if not output_text.strip() or not reference_output.strip():
        return MetricValue(status=STATUS_CALCULATED, value=0.0)
    try:
        from app.ml.embeddings import embed_texts

        vectors = embed_texts("bge-small-en", [output_text, reference_output])
        a, b = vectors[0], vectors[1]
        # Vectors are already L2-normalized by embed_texts, so the dot product is the cosine similarity.
        cosine = sum(x * y for x, y in zip(a, b))
        return MetricValue(status=STATUS_CALCULATED, value=float(cosine))
    except Exception as exc:  # noqa: BLE001
        return MetricValue(status=STATUS_FAILED, error_detail=str(exc)[:500])


register(
    MetricDefinition(
        name="semantic_similarity",
        description="Cosine similarity between the generated output's and reference output's real "
        "sentence embeddings (the application's own BAAI/bge-small-en-v1.5 model -- the same model "
        "used for document retrieval). A reference-based semantic indicator, not proof of factual "
        "correctness: two semantically similar sentences can still disagree on the one fact that matters.",
        category="text_generation",
        task_types=(),
        required_inputs=("reference_output",),
        direction="higher_is_better",
        unit="cosine_similarity",
        compute=_compute_semantic_similarity,
    )
)


# ---------------------------------------------------------------------------
# Output length / compression ratio (summarization)
# ---------------------------------------------------------------------------
def _compute_compression_ratio(output_text: str, reference_context: list | None, **_) -> MetricValue:
    if not reference_context:
        return MetricValue(status=STATUS_MISSING_GROUND_TRUTH, error_detail="no source passage to compress")
    source_text = " ".join(reference_context) if isinstance(reference_context, list) else str(reference_context)
    source_len = len(_tokens(source_text))
    if source_len == 0:
        return MetricValue(status=STATUS_INSUFFICIENT_DATA, error_detail="source passage is empty")
    out_len = len(_tokens(output_text))
    return MetricValue(status=STATUS_CALCULATED, value=out_len / source_len)


register(
    MetricDefinition(
        name="compression_ratio",
        description="Output token count divided by source-passage token count. Below 1.0 means the "
        "summary is shorter than its source; this says nothing about whether it preserved the "
        "important content.",
        category="summarization",
        task_types=("summarization",),
        required_inputs=("reference_context",),
        direction="lower_is_better",
        unit="ratio",
        compute=_compute_compression_ratio,
    )
)
