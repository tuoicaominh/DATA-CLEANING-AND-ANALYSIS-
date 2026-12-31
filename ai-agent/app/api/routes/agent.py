from collections.abc import Awaitable, Callable
from typing import TypeVar

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from google.genai.errors import APIError as GenAIAPIError

from app.core.config import Settings, get_settings
from app.schemas.agent import (
    AnalysisResponse,
    ChatRequest,
    ComparisonAnalysisRequest,
    HealthAuditRequest,
    HealthAuditResponse,
    QualityAnalysisRequest,
    StatisticsAnalysisRequest,
)
from app.services.analyst_agent import DataAnalystAgent, DataAnalystAgentError
from app.services.data_cleaner_client import DataCleanerAPIError, DataCleanerClient

router = APIRouter(prefix="/agent", tags=["AI Data Analyst"])
bearer_scheme = HTTPBearer(auto_error=False)
T = TypeVar("T")


def require_bearer_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=401,
            detail="Thiếu Authorization Bearer token từ phiên đăng nhập Data Cleaner.",
        )
    return credentials.credentials


def get_analyst_agent(settings: Settings = Depends(get_settings)) -> DataAnalystAgent:
    client = DataCleanerClient(
        base_url=settings.data_cleaner_api_url,
        timeout_seconds=settings.data_cleaner_timeout_seconds,
    )
    return DataAnalystAgent(settings=settings, data_cleaner_client=client)


async def _run_agent_call(action: Callable[[], Awaitable[T]]) -> T:
    try:
        return await action()
    except (DataCleanerAPIError, DataAnalystAgentError) as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    except GenAIAPIError as exc:
        code = getattr(exc, "code", 502) or 502
        if code == 503:
            detail = "Máy chủ Google Gemini đang quá tải tạm thời (503). Hãy bấm thử lại sau vài giây."
        else:
            detail = f"Lỗi từ Google Gemini API ({code}): {getattr(exc, 'message', str(exc))}"
        raise HTTPException(status_code=503 if code == 503 else 502, detail=detail) from exc


@router.post("/chat", response_model=AnalysisResponse)
async def chat_with_analyst(
    payload: ChatRequest,
    token: str = Depends(require_bearer_token),
    agent: DataAnalystAgent = Depends(get_analyst_agent),
):
    return await _run_agent_call(
        lambda: agent.chat(
            job_id=payload.job_id,
            message=payload.message,
            token=token,
            history=payload.history,
            x_column_id=payload.x_column_id,
            y_column_id=payload.y_column_id,
        )
    )


@router.post("/analyze-quality", response_model=AnalysisResponse)
async def analyze_quality_report(
    payload: QualityAnalysisRequest,
    token: str = Depends(require_bearer_token),
    agent: DataAnalystAgent = Depends(get_analyst_agent),
):
    return await _run_agent_call(
        lambda: agent.analyze_quality(
            job_id=payload.job_id,
            token=token,
            suspicious_limit=payload.suspicious_limit,
            focus=payload.focus,
        )
    )


@router.post("/analyze-statistics", response_model=AnalysisResponse)
async def analyze_column_statistics(
    payload: StatisticsAnalysisRequest,
    token: str = Depends(require_bearer_token),
    agent: DataAnalystAgent = Depends(get_analyst_agent),
):
    return await _run_agent_call(
        lambda: agent.analyze_statistics(job_id=payload.job_id, token=token, focus=payload.focus)
    )


@router.post("/analyze-comparison", response_model=AnalysisResponse)
async def analyze_column_comparison(
    payload: ComparisonAnalysisRequest,
    token: str = Depends(require_bearer_token),
    agent: DataAnalystAgent = Depends(get_analyst_agent),
):
    if payload.x_column_id == payload.y_column_id:
        raise HTTPException(status_code=422, detail="Hãy chọn hai cột khác nhau để so sánh.")
    return await _run_agent_call(
        lambda: agent.analyze_comparison(
            job_id=payload.job_id,
            x_column_id=payload.x_column_id,
            y_column_id=payload.y_column_id,
            token=token,
            focus=payload.focus,
        )
    )


@router.post("/health-audit", response_model=HealthAuditResponse)
async def run_health_audit(
    payload: HealthAuditRequest,
    token: str = Depends(require_bearer_token),
    agent: DataAnalystAgent = Depends(get_analyst_agent),
):
    return await _run_agent_call(
        lambda: agent.health_audit(
            job_id=payload.job_id,
            token=token,
            suspicious_limit=payload.suspicious_limit,
        )
    )
