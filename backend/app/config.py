from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://docutune:docutune@localhost:5432/docutune"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = "dev-only-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 15
    jwt_refresh_token_expire_days: int = 7
    rotation_cache_seconds: int = 10

    storage_root: str = "./storage"
    cors_origins: str = "http://localhost:4200"

    environment: str = "development"

    max_dataset_upload_bytes: int = 500 * 1024 * 1024
    max_document_upload_bytes: int = 25 * 1024 * 1024

    # See docs/backend/07-ml-execution-and-hardware.md §7.7 -- added to an estimate before it's
    # checked against free/total VRAM, since actual peak usage varies run-to-run.
    vram_safety_margin_gb: float = 1.5

    mlflow_tracking_uri: str = "http://localhost:5550"

    # Every N training steps: a loss_points row is written, progress is checked against
    # cancel_requested, and (inside worker-gpu) a checkpoint is saved. See §5.4/§5.11.
    training_checkpoint_interval_steps: int = 2

    # Disabled under pytest (see tests/conftest.py) so the test suite's manual dispatch_pending()/
    # worker-function calls aren't racing an automatic background loop against the same DB rows.
    enable_outbox_dispatcher: bool = True

    # Disabled under pytest (see tests/conftest.py) for the same reason as the outbox dispatcher
    # above -- hundreds of requests against the same test client within a single short test run
    # would otherwise trip the real production rate-limit budgets.
    enable_rate_limiting: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
