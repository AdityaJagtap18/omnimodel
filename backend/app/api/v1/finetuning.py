from fastapi import APIRouter, Depends

from app.deps import get_current_user
from app.ml.registry import ADAPTATION_REGISTRY
from app.models.user import User
from app.schemas.experiment import FineTuningMethodDescriptor

router = APIRouter(prefix="/finetuning", tags=["finetuning"])


@router.get("/methods", response_model=list[FineTuningMethodDescriptor])
def list_methods(_user: User = Depends(get_current_user)):
    return [
        FineTuningMethodDescriptor(
            id=runner.id,
            label=runner.label,
            summary=runner.summary,
            implemented=runner.implemented,
            compatible_objectives=runner.compatible_objectives,
        )
        for runner in ADAPTATION_REGISTRY.values()
    ]
