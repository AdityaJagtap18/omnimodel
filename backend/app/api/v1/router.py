from fastapi import APIRouter

from app.api.v1 import (
    auth,
    chat,
    compare,
    dashboard,
    datasets,
    documents,
    evaluation,
    experiments,
    finetuning,
    jobs,
    models,
    settings,
    users,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(models.router)
api_router.include_router(experiments.router)
api_router.include_router(finetuning.router)
api_router.include_router(datasets.router)
api_router.include_router(documents.router)
api_router.include_router(jobs.router)
api_router.include_router(dashboard.router)
api_router.include_router(users.router)
api_router.include_router(settings.router)
api_router.include_router(chat.router)
api_router.include_router(compare.router)
api_router.include_router(evaluation.router)
