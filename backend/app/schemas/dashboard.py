from datetime import datetime

from app.schemas.common import CamelModel


class RecentExperiment(CamelModel):
    display_id: str
    name: str
    adaptation_method: str
    status: str
    final_train_loss: float | None
    created_at: datetime


class DashboardOverview(CamelModel):
    """Real counts and, since Phase 2.7/2.8 made training real, real recent-experiment rows --
    found stale during the Phase 2.10 regression pass: this schema's docstring and the Overview
    screen's copy both still said "no chart series, no experiment rows ... those modules don't
    exist yet", which was true in Phase 2.3 but has been false since real training landed. Still
    no fabricated chart series here: per-experiment loss/GPU curves already have a real home on
    the Experiments and Observability screens (Rule C -- not duplicating them here)."""

    registered_models: int
    datasets: int
    training_jobs_running: int
    deployed_models: int
    recent_experiments: list[RecentExperiment]


class RecentInferenceRequest(CamelModel):
    model_id: str
    latency_ms: float
    token_count: int
    content_format: str
    created_at: datetime


class InferenceStats(CamelModel):
    """Real aggregate stats over actual chat replies (Message rows with role='assistant' and a
    real model_id) -- scoped to chat specifically, not Compare's one-off ad hoc runs, which are
    not persisted as rows anywhere to aggregate over. Found missing during the Phase 2.10
    regression pass: the Observability "Inference" tab unconditionally said "once real model
    inference is implemented", which had been true in Phase 2.6 but stopped being true the moment
    Phase 2.9 shipped it."""

    total_requests: int
    avg_latency_ms: float | None
    avg_token_count: float | None
    recent: list[RecentInferenceRequest]
