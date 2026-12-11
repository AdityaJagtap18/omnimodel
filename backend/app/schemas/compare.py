from app.schemas.common import CamelModel, JobRef


class CompareRequest(CamelModel):
    prompt: str
    base_model_id: str
    trained_model_id: str


class CompareResponse(JobRef):
    pass
