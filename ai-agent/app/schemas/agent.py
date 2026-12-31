from typing import Any, Literal
from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=12000)


class ChatRequest(BaseModel):
    job_id: int = Field(gt=0, description="ID của processing job đã hoàn tất bên Data Cleaner.")
    message: str = Field(min_length=1, max_length=4000, description="Câu hỏi hoặc yêu cầu phân tích của người dùng.")
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)
    x_column_id: int | None = Field(default=None, gt=0, description="ID cột X đang chọn trên giao diện (nếu có).")
    y_column_id: int | None = Field(default=None, gt=0, description="ID cột Y đang chọn trên giao diện (nếu có).")


class QualityAnalysisRequest(BaseModel):
    job_id: int = Field(gt=0)
    suspicious_limit: int = Field(default=25, ge=1, le=100)
    focus: str | None = Field(default=None, max_length=1000, description="Trọng tâm muốn AI phân tích thêm (tùy chọn).")


class StatisticsAnalysisRequest(BaseModel):
    job_id: int = Field(gt=0)
    focus: str | None = Field(default=None, max_length=1000)


class ComparisonAnalysisRequest(BaseModel):
    job_id: int = Field(gt=0)
    x_column_id: int = Field(gt=0)
    y_column_id: int = Field(gt=0)
    focus: str | None = Field(default=None, max_length=1000)


class ToolCallTrace(BaseModel):
    tool: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class AnalysisResponse(BaseModel):
    job_id: int
    answer: str
    model: str
    tools_used: list[ToolCallTrace] = Field(default_factory=list)


class HealthAuditRequest(BaseModel):
    job_id: int = Field(gt=0)
    suspicious_limit: int = Field(default=25, ge=1, le=100)


class AuditFinding(BaseModel):
    severity: Literal["high", "medium", "low"]
    category: str
    column: str
    title: str
    detail: str
    metric: str | None = None


class AuditRecommendation(BaseModel):
    priority: Literal["high", "medium", "low"]
    title: str
    action_detail: str
    suggested_rule: str | None = None


class HealthAuditResponse(BaseModel):
    job_id: int
    health_score: int = Field(ge=0, le=100)
    health_grade: str
    summary: str
    findings: list[AuditFinding] = Field(default_factory=list)
    recommendations: list[AuditRecommendation] = Field(default_factory=list)
    metrics_snapshot: dict[str, Any] = Field(default_factory=dict)
    model: str
