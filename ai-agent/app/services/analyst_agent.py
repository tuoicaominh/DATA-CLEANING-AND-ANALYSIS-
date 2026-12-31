from typing import Any

from app.core.config import Settings
from app.schemas.agent import (
    AnalysisResponse,
    AuditFinding,
    ChatMessage,
    HealthAuditResponse,
    ToolCallTrace,
)
from app.services.data_cleaner_client import DataCleanerClient
from app.services.health_metrics import compute_health_metrics
from app.services.local_ai_engine import (
    answer_vietnamese_question,
    explain_column_comparison,
    explain_column_statistics,
    explain_quality_report,
    generate_audit_synthesis,
)
from app.services.ml_analyzer import load_dataframe, run_ml_deep_analysis

LOCAL_MODEL_NAME = "mzith-local-ml-v1"


class DataAnalystAgentError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


class DataAnalystAgent:
    """100% Self-Contained Data Intelligence AI (ML IsolationForest + Pandas + Vietnamese NLQ/NLG)."""

    def __init__(
        self,
        settings: Settings,
        data_cleaner_client: DataCleanerClient,
        genai_client: Any = None,
    ):
        self.settings = settings
        self.data_cleaner = data_cleaner_client

    async def _load_ml_context(self, job_id: int, token: str) -> tuple[Any, dict[str, Any] | None]:
        if not hasattr(self.data_cleaner, "download_cleaned_file"):
            return None, None
        try:
            content, filename = await self.data_cleaner.download_cleaned_file(job_id=job_id, token=token)
            df = load_dataframe(content, filename)
            return df, run_ml_deep_analysis(df)
        except Exception:
            return None, None

    async def chat(
        self,
        job_id: int,
        message: str,
        token: str,
        history: list[ChatMessage] | None = None,
        x_column_id: int | None = None,
        y_column_id: int | None = None,
    ) -> AnalysisResponse:
        job_data = await self.data_cleaner.get_processing_job(job_id=job_id, token=token)
        quality_data = await self.data_cleaner.get_quality_report(job_id=job_id, token=token, offset=0, limit=25)
        stats_data = await self.data_cleaner.get_column_statistics(job_id=job_id, token=token)
        df, ml_summary = await self._load_ml_context(job_id=job_id, token=token)

        metrics = compute_health_metrics(job_data, quality_data, stats_data)
        self._merge_ml_signals(metrics, ml_summary)

        answer = answer_vietnamese_question(
            message=message,
            job_id=job_id,
            quality_data=quality_data,
            stats_data=stats_data,
            metrics=metrics,
            ml_summary=ml_summary,
            df=df,
        )
        tools_used = [
            ToolCallTrace(tool="get_quality_report", arguments={"limit": 25}),
            ToolCallTrace(tool="get_column_statistics", arguments={}),
        ]
        if ml_summary is not None:
            tools_used.append(ToolCallTrace(tool="run_ml_deep_analysis", arguments={}))

        return AnalysisResponse(
            job_id=job_id,
            answer=answer,
            model=LOCAL_MODEL_NAME,
            tools_used=tools_used,
        )

    async def analyze_quality(
        self, job_id: int, token: str, suspicious_limit: int = 25, focus: str | None = None
    ) -> AnalysisResponse:
        data = await self.data_cleaner.get_quality_report(
            job_id=job_id, token=token, offset=0, limit=suspicious_limit
        )
        answer = explain_quality_report(job_id, data)
        return AnalysisResponse(
            job_id=job_id,
            answer=answer,
            model=LOCAL_MODEL_NAME,
            tools_used=[ToolCallTrace(tool="get_quality_report", arguments={"limit": suspicious_limit})],
        )

    async def analyze_statistics(
        self, job_id: int, token: str, focus: str | None = None
    ) -> AnalysisResponse:
        data = await self.data_cleaner.get_column_statistics(job_id=job_id, token=token)
        _, ml_summary = await self._load_ml_context(job_id=job_id, token=token)
        answer = explain_column_statistics(job_id, data, ml_summary)
        tools_used = [ToolCallTrace(tool="get_column_statistics", arguments={})]
        if ml_summary is not None:
            tools_used.append(ToolCallTrace(tool="run_ml_deep_analysis", arguments={}))
        return AnalysisResponse(
            job_id=job_id,
            answer=answer,
            model=LOCAL_MODEL_NAME,
            tools_used=tools_used,
        )

    async def analyze_comparison(
        self, job_id: int, x_column_id: int, y_column_id: int, token: str, focus: str | None = None
    ) -> AnalysisResponse:
        data = await self.data_cleaner.get_column_comparison(
            job_id=job_id, x_column_id=x_column_id, y_column_id=y_column_id, token=token
        )
        answer = explain_column_comparison(job_id, x_column_id, y_column_id, data)
        return AnalysisResponse(
            job_id=job_id,
            answer=answer,
            model=LOCAL_MODEL_NAME,
            tools_used=[
                ToolCallTrace(
                    tool="compare_two_columns",
                    arguments={"x_column_id": x_column_id, "y_column_id": y_column_id},
                )
            ],
        )

    async def health_audit(
        self, job_id: int, token: str, suspicious_limit: int = 25
    ) -> HealthAuditResponse:
        job_data = await self.data_cleaner.get_processing_job(job_id=job_id, token=token)
        quality_data = await self.data_cleaner.get_quality_report(
            job_id=job_id, token=token, offset=0, limit=suspicious_limit
        )
        stats_data = await self.data_cleaner.get_column_statistics(job_id=job_id, token=token)
        metrics = compute_health_metrics(job_data, quality_data, stats_data)

        _, ml_summary = await self._load_ml_context(job_id=job_id, token=token)
        self._merge_ml_signals(metrics, ml_summary)

        findings = [AuditFinding(**s) for s in metrics["signals"]]
        summary, recommendations = generate_audit_synthesis(metrics, findings, ml_summary)
        snapshot = {k: v for k, v in metrics.items() if k != "signals"}

        return HealthAuditResponse(
            job_id=job_id,
            health_score=metrics["health_score"],
            health_grade=metrics["health_grade"],
            summary=summary,
            findings=findings,
            recommendations=recommendations,
            metrics_snapshot=snapshot,
            model=LOCAL_MODEL_NAME,
        )

    @staticmethod
    def _merge_ml_signals(metrics: dict[str, Any], ml_summary: dict[str, Any] | None) -> None:
        if not ml_summary:
            return
        ml_anom = ml_summary.get("ml_anomalies") or {}
        if ml_anom.get("enabled") and ml_anom.get("anomaly_count", 0) > 0:
            rate = float(ml_anom["anomaly_rate"])
            penalty = 12 if rate >= 0.05 else 6 if rate >= 0.02 else 3
            new_score = max(0, int(metrics["health_score"]) - penalty)
            metrics["health_score"] = new_score
            metrics["health_grade"] = (
                "Tốt" if new_score >= 85 else "Khá" if new_score >= 70 else "Trung bình" if new_score >= 50 else "Cần cải thiện"
            )
            metrics["signals"].insert(
                0,
                {
                    "severity": "high" if rate >= 0.05 else "medium",
                    "category": "ml_anomaly",
                    "column": ", ".join(ml_summary.get("numeric_columns", [])[:4]) or "Đa biến",
                    "title": "Phát hiện bất thường đa biến (IsolationForest)",
                    "detail": (
                        f"Mô hình ML IsolationForest phát hiện {ml_anom['anomaly_count']:,} dòng bất thường "
                        f"({rate * 100:.1f}% tổng số dòng)."
                    ),
                    "metric": f"{ml_anom['anomaly_count']:,} dòng ({rate * 100:.1f}%)",
                },
            )
        for corr in (ml_summary.get("strong_correlations") or [])[:2]:
            metrics["signals"].append(
                {
                    "severity": "low",
                    "category": "correlation",
                    "column": f"{corr['column_a']} ↔ {corr['column_b']}",
                    "title": f"Tương quan mạnh ({corr['direction']})",
                    "detail": f"Hai cột {corr['column_a']} và {corr['column_b']} có hệ số tương quan r = {corr['correlation']}.",
                    "metric": f"r = {corr['correlation']}",
                }
            )
