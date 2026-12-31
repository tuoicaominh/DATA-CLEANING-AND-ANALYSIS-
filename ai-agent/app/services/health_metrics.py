from typing import Any


def compute_health_metrics(
    job_data: dict[str, Any] | None,
    quality_data: dict[str, Any],
    stats_data: dict[str, Any],
) -> dict[str, Any]:
    """Deterministically compute Data Health Score, volatility, and anomaly signals."""
    columns = stats_data.get("columns", []) if isinstance(stats_data, dict) else []
    quality_issues = quality_data.get("quality_issues", []) if isinstance(quality_data, dict) else []
    suspicious_total = int(quality_data.get("suspicious_total", 0) or 0) if isinstance(quality_data, dict) else 0

    signals: list[dict[str, Any]] = []
    penalties = 0.0

    # 1. Analyze source quality issues
    for issue in quality_issues:
        rate = float(issue.get("issue_rate") or 0.0)
        count = int(issue.get("issue_count") or 0)
        col_name = issue.get("column_name") or "Toàn bộ tệp"
        issue_type = issue.get("issue_type") or "UNKNOWN"

        if rate >= 0.2:
            severity = "high"
            penalties += 12.0
        elif rate >= 0.05:
            severity = "medium"
            penalties += 6.0
        else:
            severity = "low"
            penalties += 2.0

        signals.append(
            {
                "severity": severity,
                "category": "quality",
                "column": col_name,
                "title": f"Vấn đề {issue_type} ở tệp nguồn",
                "detail": f"Phát hiện {count} lỗi ({rate * 100:.1f}%) tại cột {col_name}.",
                "metric": f"{count} lỗi ({rate * 100:.1f}%)",
            }
        )

    # 2. Analyze cleaned column statistics (remaining missing values & volatility via CV)
    numeric_cols_checked = 0
    high_volatility_cols = 0

    for col in columns:
        col_name = col.get("column_name", "Unknown")
        stats = col.get("statistics") or {}
        valid_count = int(stats.get("valid_count") or 0)
        missing_count = int(stats.get("missing_count") or 0)
        total_count = valid_count + missing_count

        if total_count > 0 and missing_count > 0:
            miss_rate = missing_count / total_count
            severity = "high" if miss_rate >= 0.15 else "medium" if miss_rate >= 0.05 else "low"
            penalties += 10.0 if severity == "high" else 5.0 if severity == "medium" else 2.0
            signals.append(
                {
                    "severity": severity,
                    "category": "completeness",
                    "column": col_name,
                    "title": f"Còn giá trị thiếu sau khi làm sạch ({col_name})",
                    "detail": f"Cột {col_name} vẫn còn {missing_count}/{total_count} giá trị thiếu ({miss_rate * 100:.1f}%).",
                    "metric": f"{missing_count} thiếu ({miss_rate * 100:.1f}%)",
                }
            )

        mean_val = stats.get("mean")
        std_val = stats.get("std") or stats.get("std_dev")
        min_val = stats.get("min")
        max_val = stats.get("max")

        if isinstance(mean_val, (int, float)) and isinstance(std_val, (int, float)):
            numeric_cols_checked += 1
            if abs(mean_val) > 1e-9:
                cv = abs(std_val / mean_val)
                if cv >= 1.0:
                    high_volatility_cols += 1
                    penalties += 8.0
                    signals.append(
                        {
                            "severity": "high",
                            "category": "volatility",
                            "column": col_name,
                            "title": f"Biến động rất mạnh ở cột {col_name}",
                            "detail": (
                                f"Hệ số biến thiên CV = {cv:.2f} (mean={mean_val:.2f}, std={std_val:.2f}, "
                                f"min={min_val}, max={max_val}). Dữ liệu phân tán lớn hoặc có ngoại lai mạnh."
                            ),
                            "metric": f"CV = {cv:.2f}",
                        }
                    )
                elif cv >= 0.5:
                    high_volatility_cols += 1
                    penalties += 4.0
                    signals.append(
                        {
                            "severity": "medium",
                            "category": "volatility",
                            "column": col_name,
                            "title": f"Biến động đáng chú ý ở cột {col_name}",
                            "detail": (
                                f"Hệ số biến thiên CV = {cv:.2f} (mean={mean_val:.2f}, std={std_val:.2f}). "
                                "Nên kiểm tra phân bố và các giá trị cực trị."
                            ),
                            "metric": f"CV = {cv:.2f}",
                        }
                    )

    # 3. Check cleaning job impact (e.g. heavy row removal)
    actions = (job_data or {}).get("actions", []) if isinstance(job_data, dict) else []
    total_affected = sum(int(a.get("affected_rows") or 0) for a in actions)

    health_score = max(0, min(100, round(100 - min(penalties, 85))))
    if health_score >= 85:
        grade = "Tốt"
    elif health_score >= 70:
        grade = "Khá"
    elif health_score >= 50:
        grade = "Trung bình"
    else:
        grade = "Cần cải thiện"

    # Sort signals by severity (high -> medium -> low)
    order = {"high": 0, "medium": 1, "low": 2}
    signals.sort(key=lambda item: order.get(item["severity"], 3))

    return {
        "health_score": health_score,
        "health_grade": grade,
        "total_columns": len(columns),
        "numeric_columns_checked": numeric_cols_checked,
        "high_volatility_columns": high_volatility_cols,
        "source_quality_issues_count": len(quality_issues),
        "suspicious_records_total": suspicious_total,
        "cleaning_actions_count": len(actions),
        "cleaning_affected_rows": total_affected,
        "signals": signals[:12],
    }
