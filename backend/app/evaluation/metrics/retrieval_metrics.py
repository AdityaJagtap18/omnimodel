"""RAG retrieval metrics (framework spec §6.7, retrieval half only).

These require a dataset example's `reference_context` (the real, human-specified relevant
passage(s) for that question) and the run's actually-retrieved chunks for that example
(`EvaluationExampleResult.retrieved_context`, populated only in `rag`/`end_to_end_rag` evaluation
modes). A retrieved chunk counts as relevant if its text contains, or is contained in, one of the
reference passages (case-insensitive) -- an explicit, inspectable matching rule, not a fuzzy or
learned one.

Generation-side RAG metrics (faithfulness, answer relevance, citation precision/recall) are **not
implemented** in this pass: a defensible, non-fabricated implementation needs either a labeled
claims dataset or a trusted secondary LLM-as-judge call, neither of which exists in this
application today. See docs/product/EVALUATION_METRIC_REFERENCE.md.
"""

import math

from app.evaluation.registry import STATUS_CALCULATED, STATUS_MISSING_GROUND_TRUTH, MetricValue


def _is_relevant(retrieved_text: str, reference_passages: list[str]) -> bool:
    retrieved_norm = retrieved_text.strip().lower()
    for ref in reference_passages:
        ref_norm = ref.strip().lower()
        if not ref_norm:
            continue
        if ref_norm in retrieved_norm or retrieved_norm in ref_norm:
            return True
    return False


def _relevance_mask(retrieved_chunks: list[dict], reference_passages: list[str]) -> list[bool]:
    return [_is_relevant(c.get("snippet") or c.get("text") or "", reference_passages) for c in retrieved_chunks]


def recall_at_k(retrieved_chunks: list[dict], reference_passages: list[str], k: int) -> MetricValue:
    if not reference_passages:
        return MetricValue(status=STATUS_MISSING_GROUND_TRUTH)
    top_k = retrieved_chunks[:k]
    mask = _relevance_mask(top_k, reference_passages)
    # A reference passage is "found" if ANY retrieved chunk in the top-k matches it; we count
    # distinct reference passages matched, not distinct retrieved chunks, to avoid overcounting
    # when several retrieved chunks match the same reference passage.
    found = set()
    for chunk, is_rel in zip(top_k, mask):
        if not is_rel:
            continue
        text = (chunk.get("snippet") or chunk.get("text") or "").strip().lower()
        for i, ref in enumerate(reference_passages):
            if ref.strip().lower() in text or text in ref.strip().lower():
                found.add(i)
    return MetricValue(status=STATUS_CALCULATED, value=len(found) / len(reference_passages))


def precision_at_k(retrieved_chunks: list[dict], reference_passages: list[str], k: int) -> MetricValue:
    if not reference_passages:
        return MetricValue(status=STATUS_MISSING_GROUND_TRUTH)
    top_k = retrieved_chunks[:k]
    if not top_k:
        return MetricValue(status=STATUS_CALCULATED, value=0.0)
    mask = _relevance_mask(top_k, reference_passages)
    return MetricValue(status=STATUS_CALCULATED, value=sum(mask) / len(top_k))


def hit_rate_at_k(retrieved_chunks: list[dict], reference_passages: list[str], k: int) -> MetricValue:
    if not reference_passages:
        return MetricValue(status=STATUS_MISSING_GROUND_TRUTH)
    top_k = retrieved_chunks[:k]
    mask = _relevance_mask(top_k, reference_passages)
    return MetricValue(status=STATUS_CALCULATED, value=1.0 if any(mask) else 0.0)


def mean_reciprocal_rank(retrieved_chunks: list[dict], reference_passages: list[str]) -> MetricValue:
    if not reference_passages:
        return MetricValue(status=STATUS_MISSING_GROUND_TRUTH)
    mask = _relevance_mask(retrieved_chunks, reference_passages)
    for rank, is_rel in enumerate(mask, start=1):
        if is_rel:
            return MetricValue(status=STATUS_CALCULATED, value=1.0 / rank)
    return MetricValue(status=STATUS_CALCULATED, value=0.0)


def ndcg_at_k(retrieved_chunks: list[dict], reference_passages: list[str], k: int) -> MetricValue:
    if not reference_passages:
        return MetricValue(status=STATUS_MISSING_GROUND_TRUTH)
    top_k = retrieved_chunks[:k]
    mask = _relevance_mask(top_k, reference_passages)
    dcg = sum((1.0 if rel else 0.0) / math.log2(i + 2) for i, rel in enumerate(mask))
    ideal_hits = min(len(reference_passages), len(top_k))
    idcg = sum(1.0 / math.log2(i + 2) for i in range(ideal_hits))
    if idcg == 0:
        return MetricValue(status=STATUS_CALCULATED, value=0.0)
    return MetricValue(status=STATUS_CALCULATED, value=dcg / idcg)


# Registry entries: these are run against (retrieved_chunks, reference_passages) pairs by the
# orchestrator's RAG-mode path, not the generic per-example (output_text, reference_output) path
# every other metric module uses -- retrieval metrics score what was *fetched*, not what the model
# *said*. Exposed here as plain functions (not `MetricDefinition`s in the shared registry) because
# their inputs genuinely differ in shape; the Evaluation Metric Reference doc still documents them
# as "retrieval-category metrics" alongside the registry-driven ones.
RETRIEVAL_METRIC_FUNCTIONS = {
    "recall_at_5": lambda chunks, refs: recall_at_k(chunks, refs, 5),
    "precision_at_5": lambda chunks, refs: precision_at_k(chunks, refs, 5),
    "hit_rate_at_5": lambda chunks, refs: hit_rate_at_k(chunks, refs, 5),
    "mrr": lambda chunks, refs: mean_reciprocal_rank(chunks, refs),
    "ndcg_at_5": lambda chunks, refs: ndcg_at_k(chunks, refs, 5),
}
