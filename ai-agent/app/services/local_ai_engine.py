from typing import Any
import unicodedata

from app.schemas.agent import AuditFinding, AuditRecommendation
from app.services.ml_analyzer import explain_anomaly_root_cause, query_dataframe


def _norm(text: str) -> str:
    """Lowercase and strip Vietnamese diacritics for robust keyword matching."""
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).replace("đ", "d")


def explain_quality_report(job_id: int, quality_data: dict[str, Any]) -> str:
    issues = quality_data.get("quality_issues") or []
    records = quality_data.get("suspicious_records") or []
    total_suspicious = int(quality_data.get("suspicious_total") or 0)

    if not issues and total_suspicious == 0:
        return (
            f"### Báo cáo chất lượng dữ liệu (Job #{job_id})\n\n"
            "Tệp nguồn **không ghi nhận lỗi chất lượng nào** (không có giá trị thiếu, dòng trùng hay sai kiểu dữ liệu). "
            "Dữ liệu đầu vào rất sạch và sẵn sàng cho phân tích."
        )

    sorted_issues = sorted(issues, key=lambda x: float(x.get("issue_rate") or 0), reverse=True)
    lines = [
        f"### Phân tích Báo cáo chất lượng dữ liệu (Job #{job_id})",
        f"- **Tổng số nhóm vấn đề phát hiện:** {len(issues)} nhóm.",
        f"- **Tổng số bản ghi đáng ngờ:** {total_suspicious:,} bản ghi.",
        "",
        "#### 1. Chi tiết các vấn đề chính (xếp theo mức độ ảnh hưởng):",
    ]
    for item in sorted_issues[:8]:
        col = item.get("column_name") or "Toàn bộ tệp"
        itype = item.get("issue_type") or "UNKNOWN"
        count = int(item.get("issue_count") or 0)
        rate = float(item.get("issue_rate") or 0) * 100
        level = "Nghiêm trọng" if rate >= 20 else "Cảnh báo" if rate >= 5 else "Nhẹ"
        lines.append(f"- **[{level}] {col}** — `{itype}`: **{count:,}** lỗi ({rate:.1f}%).")

    if records:
        lines.append("")
        lines.append("#### 2. Một số bản ghi đáng ngờ tiêu biểu:")
        for rec in records[:5]:
            row_no = rec.get("source_row_number")
            col = rec.get("column_name") or "-"
            val = rec.get("original_value")
            reason = rec.get("reason") or rec.get("issue_type")
            lines.append(f"- Dòng **{row_no}** | Cột `{col}` | Giá trị gốc: `{val}` → {reason}.")

    lines.append("")
    lines.append("#### 3. Đề xuất xử lý:")
    issue_types = {i.get("issue_type") for i in issues}
    if "MISSING_VALUE" in issue_types:
        lines.append("- Áp dụng quy tắc `missing_values` (điền trung vị/mode hoặc loại bỏ dòng thiếu quá nhiều).")
    if "DUPLICATE_ROW" in issue_types:
        lines.append("- Áp dụng quy tắc `remove_duplicates` để loại bỏ các bản ghi trùng lặp.")
    if "TYPE_MISMATCH" in issue_types:
        lines.append("- Rà soát các dòng sai kiểu dữ liệu trong danh sách bản ghi đáng ngờ trước khi tính toán thống kê.")
    if "EXTRA_WHITESPACE" in issue_types:
        lines.append("- Áp dụng `normalize_format` và `standardize_text` để đồng nhất văn bản.")

    return "\n".join(lines)


def explain_column_statistics(
    job_id: int,
    stats_data: dict[str, Any],
    ml_summary: dict[str, Any] | None = None,
) -> str:
    columns = stats_data.get("columns") or []
    if not columns:
        return f"Không tìm thấy dữ liệu thống kê cột cho Job #{job_id}."

    numeric_cols = []
    categorical_cols = []
    missing_cols = []
    volatile_cols = []

    for col in columns:
        name = col.get("column_name", "Unknown")
        st = col.get("statistics") or {}
        miss = int(st.get("missing_count") or 0)
        if miss > 0:
            missing_cols.append((name, miss))
        if isinstance(st.get("mean"), (int, float)):
            mean_v = float(st["mean"])
            std_v = st.get("std") or st.get("std_dev")
            numeric_cols.append((name, mean_v, st.get("min"), st.get("max"), std_v))
            if isinstance(std_v, (int, float)) and abs(mean_v) > 1e-9:
                cv = abs(float(std_v) / mean_v)
                if cv >= 0.5:
                    volatile_cols.append((name, cv))
        else:
            categorical_cols.append((name, st.get("distinct_count")))

    lines = [
        f"### Phân tích Thống kê từng cột (Job #{job_id})",
        f"- **Tổng số cột:** {len(columns)} cột ({len(numeric_cols)} cột số, {len(categorical_cols)} cột phân loại/văn bản).",
    ]
    if ml_summary:
        lines.append(f"- **Tổng số dòng đã làm sạch:** {ml_summary.get('total_rows', 0):,} dòng.")

    if numeric_cols:
        lines.append("")
        lines.append("#### 1. Điểm nổi bật các cột số:")
        for name, mean_v, min_v, max_v, std_v in numeric_cols[:6]:
            std_txt = f", std = {std_v:.2f}" if isinstance(std_v, (int, float)) else ""
            lines.append(f"- **`{name}`**: trung bình = **{mean_v:,.2f}**{std_txt} (min = {min_v}, max = {max_v}).")

    if volatile_cols:
        volatile_cols.sort(key=lambda x: x[1], reverse=True)
        lines.append("")
        lines.append("#### 2. Cột có mức biến động cao (hệ số biến thiên CV >= 0.5):")
        for name, cv in volatile_cols[:5]:
            lines.append(f"- **`{name}`**: CV = **{cv:.2f}** (phân tán rộng hoặc có giá trị ngoại lai lớn).")

    if missing_cols:
        missing_cols.sort(key=lambda x: x[1], reverse=True)
        lines.append("")
        lines.append("#### 3. Cột vẫn còn giá trị thiếu sau làm sạch:")
        for name, miss in missing_cols[:5]:
            lines.append(f"- **`{name}`**: còn **{miss:,}** giá trị thiếu.")

    corrs = (ml_summary or {}).get("strong_correlations") or []
    if corrs:
        lines.append("")
        lines.append("#### 4. Gợi ý cặp cột đáng khám phá (tương quan mạnh):")
        for c in corrs[:3]:
            lines.append(f"- **`{c['column_a']}` ↔ `{c['column_b']}`**: r = **{c['correlation']}** ({c['direction']}).")
    elif len(numeric_cols) >= 2:
        lines.append("")
        lines.append(
            f"#### 4. Gợi ý khám phá:\n- Bạn có thể so sánh cặp cột số **`{numeric_cols[0][0]}`** và **`{numeric_cols[1][0]}`** ở trang Phân tích."
        )

    return "\n".join(lines)


def explain_column_comparison(
    job_id: int,
    x_column_id: int,
    y_column_id: int,
    comparison_data: dict[str, Any],
) -> str:
    kind = comparison_data.get("kind") or comparison_data.get("chart_type") or "unknown"
    total = comparison_data.get("total", 0)
    complete = comparison_data.get("complete", 0)
    lines = [
        f"### Phân tích Biểu đồ so sánh 2 cột (Job #{job_id}, X=#{x_column_id}, Y=#{y_column_id})",
        f"- **Loại biểu đồ:** `{kind}`.",
        f"- **Số bản ghi hợp lệ đủ cả 2 cột:** {complete:,} / {total:,} dòng.",
    ]
    points = comparison_data.get("points") or []
    if points:
        xs = [p["x"] for p in points if isinstance(p.get("x"), (int, float))]
        ys = [p["y"] for p in points if isinstance(p.get("y"), (int, float))]
        if xs and ys:
            lines.append(f"- **Phạm vi trục X:** {min(xs):,.2f} → {max(xs):,.2f}.")
            lines.append(f"- **Phạm vi trục Y:** {min(ys):,.2f} → {max(ys):,.2f}.")
    return "\n".join(lines)


def generate_audit_synthesis(
    metrics: dict[str, Any],
    findings: list[AuditFinding],
    ml_summary: dict[str, Any] | None = None,
) -> tuple[str, list[AuditRecommendation]]:
    score = metrics["health_score"]
    grade = metrics["health_grade"]
    high_count = sum(1 for f in findings if f.severity == "high")
    ml_anom = (ml_summary or {}).get("ml_anomalies") or {}

    summary_parts = [
        f"Dữ liệu đạt điểm sức khỏe **{score}/100 ({grade})** trên {metrics['total_columns']} cột."
    ]
    if high_count > 0:
        summary_parts.append(f"Có **{high_count} cảnh báo mức nghiêm trọng** cần ưu tiên xử lý.")
    elif findings:
        summary_parts.append(f"Phát hiện {len(findings)} điểm cần lưu ý ở mức nhẹ/trung bình.")
    else:
        summary_parts.append("Không phát hiện điểm bất ổn đáng kể; dữ liệu sẵn sàng cho báo cáo và mô hình hóa.")

    if ml_anom.get("enabled") and ml_anom.get("anomaly_count", 0) > 0:
        summary_parts.append(
            f"Mô hình ML IsolationForest phát hiện {ml_anom['anomaly_count']:,} dòng bất thường đa biến ({ml_anom['anomaly_rate'] * 100:.1f}%)."
        )

    recommendations: list[AuditRecommendation] = []
    categories = {f.category for f in findings}

    if "ml_anomaly" in categories or "volatility" in categories:
        recommendations.append(
            AuditRecommendation(
                priority="high",
                title="Xử lý giá trị ngoại lai & giảm biến động mạnh",
                action_detail="Áp dụng phương pháp cắt ngưỡng IQR (handle_outliers) cho các cột số có biến động mạnh hoặc dòng bất thường đa biến.",
                suggested_rule="handle_outliers",
            )
        )
    if "completeness" in categories or any("MISSING_VALUE" in f.title for f in findings):
        recommendations.append(
            AuditRecommendation(
                priority="high",
                title="Xử lý triệt để giá trị bị thiếu",
                action_detail="Áp dụng quy tắc missing_values để điền trung vị/giá trị phổ biến hoặc loại bỏ dòng khuyết dữ liệu.",
                suggested_rule="missing_values",
            )
        )
    if any("DUPLICATE" in f.title for f in findings):
        recommendations.append(
            AuditRecommendation(
                priority="medium",
                title="Loại bỏ bản ghi trùng lặp",
                action_detail="Chạy quy tắc remove_duplicates để tránh sai lệch khi tính tổng và trung bình.",
                suggested_rule="remove_duplicates",
            )
        )
    if not recommendations:
        recommendations.append(
            AuditRecommendation(
                priority="low",
                title="Chuẩn hóa đồng nhất định dạng văn bản",
                action_detail="Có thể chạy thêm standardize_text hoặc normalize_format nếu cần đồng bộ chữ hoa/thường cho báo cáo.",
                suggested_rule="standardize_text",
            )
        )

    return " ".join(summary_parts), recommendations


def answer_vietnamese_question(
    *,
    message: str,
    job_id: int,
    quality_data: dict[str, Any],
    stats_data: dict[str, Any],
    metrics: dict[str, Any],
    ml_summary: dict[str, Any] | None = None,
    df: Any = None,
) -> str:
    q = _norm(message)
    columns = stats_data.get("columns") or []

    # 1. Check if user asks about a specific column by name
    matched_col = None
    for col in columns:
        cname = col.get("column_name", "")
        if cname and len(cname) >= 2 and _norm(cname) in q:
            matched_col = col
            break

    if matched_col is not None:
        cname = matched_col["column_name"]
        st = matched_col.get("statistics") or {}
        lines = [f"### Chi tiết cột `{cname}` (Job #{job_id})"]
        for k, v in st.items():
            lines.append(f"- **{k}:** {v}")
        if df is not None and cname in df.columns:
            top_q = query_dataframe(df, group_by=cname, agg="count", limit=5)
            if top_q.get("results"):
                lines.append("- **Top 5 giá trị xuất hiện nhiều nhất:**")
                for r in top_q["results"]:
                    lines.append(f"  - `{r['group']}`: {r['value']:,} dòng")
        return "\n".join(lines)

    # 1b. Root-cause / "tại sao" / "dựa vào cột nào" / "cột nào làm ảnh hưởng" intent
    if any(k in q for k in ("tai sao", "vi sao", "nguyen nhan", "dua vao cot", "anh huong", "tac dong", "yeu to nao")):
        if df is not None:
            rc = explain_anomaly_root_cause(df, target_column=matched_col["column_name"] if matched_col else None)
            lines = [f"### Phân tích Nguyên nhân & Cột gây ảnh hưởng (Job #{job_id})"]
            if rc["anomaly_drivers"]:
                lines.append("#### 1. Các cột số gây ra bất thường mạnh nhất (so sánh nhóm bất thường vs nhóm bình thường):")
                for d in rc["anomaly_drivers"]:
                    lines.append(
                        f"- **`{d['column']}`**: trung bình nhóm bất thường là **{d['anomaly_mean']:,.2f}** "
                        f"({d['direction']} so với mức bình thường **{d['normal_mean']:,.2f}**, độ lệch **{d['z_shift']}σ**)."
                    )
            if rc["feature_influences"] and rc["target_column"]:
                lines.append("")
                lines.append(f"#### 2. Mức độ ảnh hưởng của các cột khác lên `{rc['target_column']}` (mô hình RandomForest):")
                for inf in rc["feature_influences"]:
                    lines.append(
                        f"- **`{inf['column']}`**: đóng góp **{inf['importance_pct']}%** mức biến động "
                        f"(tương quan Pearson r = **{inf['correlation']}**)."
                    )
            if rc["categorical_drivers"]:
                lines.append("")
                lines.append("#### 3. Nhóm phân loại tập trung nhiều bất thường nhất:")
                for cd in rc["categorical_drivers"]:
                    lines.append(
                        f"- **`{cd['column']} = {cd['value']}`**: chiếm **{cd['anomaly_share']}%** trong nhóm bất thường "
                        f"(gấp **{cd['lift']}x** tỷ lệ chung {cd['overall_share']}%)."
                    )
            if len(lines) > 1:
                return "\n".join(lines)

    # 2. Missing values / quality intent
    if any(k in q for k in ("thieu", "missing", "rong", "chat luong", "loi", "dang ngo", "trung")):
        return explain_quality_report(job_id, quality_data)

    # 3. Volatility / outliers / anomalies intent
    if any(k in q for k in ("bien dong", "ngoai lai", "outlier", "bat thuong", "bat on", "anomaly", "lech")):
        lines = [f"### Phân tích Biến động & Bất thường (Job #{job_id})"]
        ml_anom = (ml_summary or {}).get("ml_anomalies") or {}
        if ml_anom.get("enabled"):
            lines.append(
                f"- **Mô hình ML IsolationForest:** phát hiện **{ml_anom['anomaly_count']:,}** dòng bất thường đa biến "
                f"({ml_anom['anomaly_rate'] * 100:.1f}% tổng số dòng)."
            )
            for sample in (ml_anom.get("sample_rows") or [])[:3]:
                lines.append(f"  - Dòng **{sample['row_number']}** (score = {sample['anomaly_score']}): `{sample['values']}`")
        vol_signals = [s for s in metrics.get("signals", []) if s["category"] == "volatility"]
        if vol_signals:
            lines.append("- **Các cột biến động mạnh (CV):**")
            for s in vol_signals:
                lines.append(f"  - **{s['column']}**: {s['detail']}")
        skewed = (ml_summary or {}).get("skewed_columns") or []
        if skewed:
            lines.append("- **Các cột lệch phân bố mạnh (Skewness):**")
            for sk in skewed[:4]:
                lines.append(f"  - **`{sk['column']}`**: skewness = {sk['skewness']} ({sk['direction']}).")
        if len(lines) == 1:
            lines.append("Không phát hiện cột nào có biến động hay bất thường nghiêm trọng.")
        return "\n".join(lines)

    # 4. Correlation / comparison intent
    if any(k in q for k in ("tuong quan", "so sanh", "cap cot", "lien he", "anh huong")):
        corrs = (ml_summary or {}).get("strong_correlations") or []
        if corrs:
            lines = [f"### Các cặp cột có tương quan mạnh (Job #{job_id})"]
            for c in corrs:
                lines.append(
                    f"- **`{c['column_a']}` ↔ `{c['column_b']}`**: r = **{c['correlation']}** ({c['direction']})."
                )
            return "\n".join(lines)
        return explain_column_statistics(job_id, stats_data, ml_summary)

    # 5. Follow-up / deeper insights intent ("còn điều gì khác không", "thêm", "sâu hơn", "chi tiết hơn")
    if any(k in q for k in ("con dieu gi", "con gi nua", "con gi khac", "sau hon", "them thong tin", "chi tiet hon", "khac khong", "gi nua")):
        lines = [f"### Phân tích sâu hơn các điểm đáng chú ý khác (Job #{job_id})"]
        added = False

        ml_anom = (ml_summary or {}).get("ml_anomalies") or {}
        samples = ml_anom.get("sample_rows") or []
        if samples:
            added = True
            lines.append("#### 1. Các dòng cụ thể bị ML IsolationForest đánh dấu bất thường nhất:")
            for s in samples[:3]:
                preview_vals = ", ".join(f"{k}={v}" for k, v in list(s["values"].items())[:4])
                lines.append(f"- **Dòng #{s['row_number']}** (điểm bất thường `{s['anomaly_score']}`): {preview_vals}.")

        corrs = (ml_summary or {}).get("strong_correlations") or []
        if corrs:
            added = True
            lines.append("")
            lines.append("#### 2. Mối quan hệ tương quan mạnh giữa các cột số:")
            for c in corrs[:4]:
                lines.append(f"- **`{c['column_a']}` ↔ `{c['column_b']}`**: r = **{c['correlation']}** ({c['direction']}).")

        skewed = (ml_summary or {}).get("skewed_columns") or []
        if skewed:
            added = True
            lines.append("")
            lines.append("#### 3. Các cột có phân bố lệch mạnh (Skewness):")
            for sk in skewed[:4]:
                lines.append(f"- **`{sk['column']}`**: skewness = **{sk['skewness']}** ({sk['direction']}).")

        issues = quality_data.get("quality_issues") or []
        if issues:
            added = True
            lines.append("")
            lines.append("#### 4. Lỗi chất lượng ở tệp nguồn trước khi làm sạch:")
            for iss in issues[:4]:
                col = iss.get("column_name") or "Toàn bộ tệp"
                lines.append(
                    f"- **`{col}`** (`{iss.get('issue_type')}`): **{iss.get('issue_count', 0):,}** lỗi "
                    f"({float(iss.get('issue_rate') or 0) * 100:.1f}%)."
                )

        if not added:
            lines.append("Dữ liệu hiện tại khá đồng đều, không phát hiện thêm tương quan cực đoan hay độ lệch phân bố lớn.")
        return "\n".join(lines)

    # 6. Statistics / overview / recommendations
    if any(k in q for k in ("thong ke", "cot", "phan bo")):
        return explain_column_statistics(job_id, stats_data, ml_summary)

    # Default executive overview
    findings = [AuditFinding(**s) for s in metrics["signals"]]
    summary, recs = generate_audit_synthesis(metrics, findings, ml_summary)
    lines = [
        f"### Tổng quan dữ liệu (Job #{job_id})",
        summary,
        "",
        "**Đề xuất cải thiện nhanh:**",
    ]
    for r in recs:
        lines.append(f"- **{r.title}:** {r.action_detail}")
    lines.append("")
    lines.append(
        "*Gợi ý câu hỏi bạn có thể hỏi tiếp: \"Cột nào thiếu nhiều nhất?\", \"Cột nào biến động mạnh nhất?\", "
        "\"Gợi ý cặp cột tương quan\", hoặc hỏi trực tiếp tên một cột cụ thể (ví dụ: \"Chi tiết cột Sales\").*"
    )
    return "\n".join(lines)
