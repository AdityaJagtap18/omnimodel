"""Thin wrapper around the MLflow SDK -- workers/jobs/training.py never calls mlflow directly, so
it stays testable without a live MLflow server (mock this module in unit tests). See
docs/backend/05-job-execution-and-state-machine.md §5.6.
"""

from app.config import get_settings


def _client():
    import mlflow

    mlflow.set_tracking_uri(get_settings().mlflow_tracking_uri)
    return mlflow


def start_run(experiment_name: str, run_name: str, tags: dict) -> str:
    """Closes the run before returning -- every other function here reopens it by run_id via
    `with mlflow.start_run(run_id=...)`, which fails if this one is left active (MLflow only
    tracks one active run per thread)."""
    mlflow = _client()
    mlflow.set_experiment(experiment_name)
    with mlflow.start_run(run_name=run_name, tags=tags) as run:
        return run.info.run_id


def log_params(run_id: str, params: dict) -> None:
    mlflow = _client()
    with mlflow.start_run(run_id=run_id):
        mlflow.log_params(params)


def log_metrics(run_id: str, metrics: dict, step: int) -> None:
    mlflow = _client()
    with mlflow.start_run(run_id=run_id):
        mlflow.log_metrics(metrics, step=step)


def end_run(run_id: str, status: str) -> None:
    """status: one of mlflow's RunStatus strings, e.g. FINISHED, FAILED, KILLED."""
    mlflow = _client()
    with mlflow.start_run(run_id=run_id):
        mlflow.end_run(status=status)
