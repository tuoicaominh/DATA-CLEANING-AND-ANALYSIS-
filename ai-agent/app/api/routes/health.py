from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.services.analyst_agent import LOCAL_MODEL_NAME

router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check(settings: Settings = Depends(get_settings)):
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "model": LOCAL_MODEL_NAME,
        "mode": "self-contained-local-ml",
    }
