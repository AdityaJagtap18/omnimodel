"""The metric registry (docs/product/OMNIMODEL_EVALUATION_FRAMEWORK.md §Metric Registry): the one
place a new metric is added. Nothing in the orchestrator, the API, or the frontend needs to change
to add a metric -- it only needs an entry here and a `compute` function.

A metric must never report a fabricated value. `MetricValue.status` is always one of the explicit
states below; `value` is only meaningful when `status == "calculated"`.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

# Explicit outcome states -- see Part 6 of the framework spec. A metric that could not be computed
# is a real, visible row with one of these statuses, never a silently-omitted or fabricated 0.0.
STATUS_CALCULATED = "calculated"
STATUS_NOT_APPLICABLE = "not_applicable"
STATUS_MISSING_GROUND_TRUTH = "missing_ground_truth"
STATUS_INSUFFICIENT_DATA = "insufficient_data"
STATUS_FAILED = "failed"
STATUS_UNSUPPORTED = "unsupported"

VALID_STATUSES = {
    STATUS_CALCULATED,
    STATUS_NOT_APPLICABLE,
    STATUS_MISSING_GROUND_TRUTH,
    STATUS_INSUFFICIENT_DATA,
    STATUS_FAILED,
    STATUS_UNSUPPORTED,
}


@dataclass
class MetricValue:
    status: str
    value: float | None = None
    error_detail: str | None = None

    def __post_init__(self) -> None:
        if self.status not in VALID_STATUSES:
            raise ValueError(f"invalid metric status: {self.status!r}")
        if self.status == STATUS_CALCULATED and self.value is None:
            raise ValueError("a 'calculated' MetricValue must carry a value")


@dataclass
class MetricDefinition:
    name: str
    description: str
    category: str  # text_generation|qa|extraction|classification|summarization|structured|retrieval
    task_types: tuple[str, ...]  # task_type strings this metric applies to; () means "all"
    required_inputs: tuple[str, ...]  # e.g. ("reference_output",), ("expected_json",), ("reference_context",)
    direction: str  # "higher_is_better" | "lower_is_better"
    unit: str
    compute: Callable[..., MetricValue] = field(repr=False)

    def applies_to(self, task_type: str) -> bool:
        return not self.task_types or task_type in self.task_types


_REGISTRY: dict[str, MetricDefinition] = {}
_loaded = False


def register(definition: MetricDefinition) -> None:
    if definition.name in _REGISTRY:
        raise ValueError(f"metric already registered: {definition.name}")
    _REGISTRY[definition.name] = definition


def get(name: str) -> MetricDefinition:
    return _REGISTRY[name]


def all_metrics() -> list[MetricDefinition]:
    return list(_REGISTRY.values())


def metrics_for_task(task_type: str) -> list[MetricDefinition]:
    return [m for m in _REGISTRY.values() if m.applies_to(task_type)]


def _ensure_loaded() -> None:
    """Metric modules register themselves on import; import them once, lazily, so importing
    `app.evaluation.registry` alone never has a side effect. Uses an explicit flag, not "is the
    registry non-empty", because a caller that directly imports one metrics submodule first (e.g.
    `from app.evaluation.metrics.classification_metrics import ...`) would otherwise leave this
    function believing everything is loaded after only one module actually ran."""
    global _loaded
    if _loaded:
        return
    from app.evaluation.metrics import (  # noqa: F401
        classification_metrics,
        extraction_metrics,
        retrieval_metrics,
        text_metrics,
    )
    _loaded = True


def metrics_for_task_loaded(task_type: str) -> list[MetricDefinition]:
    _ensure_loaded()
    return metrics_for_task(task_type)


def all_metrics_loaded() -> list[MetricDefinition]:
    _ensure_loaded()
    return all_metrics()


def get_loaded(name: str) -> MetricDefinition:
    _ensure_loaded()
    return get(name)
