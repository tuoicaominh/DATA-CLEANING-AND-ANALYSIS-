from typing import Any
import unicodedata

from app.schemas.agent import AuditFinding, AuditRecommendation
from app.services.ml_analyzer import explain_anomaly_root_cause, query_dataframe


def _norm(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).replace("đ", "d")


def _detect_domain(columns: list[dict[str, Any]]) -> str:
    names = {_norm(c.get("column_name", "")) for c in columns}
    joined = " ".join(names)
    if any(k in joined for k in ("sales", "profit", "order", "discount", "doanh thu", "loi nhuan", "don hang")):
        return "kinh doanh / bán hàng"
    if any(k in joined for k in ("salary", "employee", "department", "luong", "nhan vien", "phong ban")):
        return "nhân sự"
    if any(k in joined for k in ("patient", "diagnosis", "benh nhan", "y te", "huyet ap")):
        return "y tế"
    if any(k in joined for k in ("student", "score", "grade", "sinh vien", "diem")):
        return "giáo dục"
    return "dữ liệu bảng tổng hợp"


def _discover_business_insights(df: Any) -> list[str]:
    """Automatically surface practical, human-like insights directly from the DataFrame."""
    if df is None or len(df) == 0:
        return []
    insights: list[str] = []
    total = len(df)

    # 1. Negative values in profit / revenue / numeric columns
    for col in df.select_dtypes(include="number").columns:
        low_name = _norm(col)
        if any(k in low_name for k in ("profit", "loi nhuan", "margin", "net")):
            neg_count = int((df[col] < 0).sum())
            if neg_count > 0:
                pct = neg_count / total * 100
                min_val = float(df[col].min())
                insights.append(
                    f"Cột **`{col}`** có **{neg_count:,} dòng bị âm** ({pct:.1f}% tổng số dòng, mức thấp nhất là **{min_val:,.2f}**) — đây là nhóm đơn hàng/bản ghi đang thua lỗ cần đặc biệt rà soát."
                )

    # 2. Dominant category / Pareto concentration
    for col in df.select_dtypes(exclude="number").columns:
        nunique = int(df[col].nunique(dropna=True))
        if 2 <= nunique <= 15:
            vc = df[col].value_counts(normalize=True)
            top_val = str(vc.index[0])
            top_pct = float(vc.iloc[0]) * 100
            if top_pct >= 45.0:
                insights.append(
                    f"Ở cột **`{col}`**, riêng nhóm **`{top_val}`** đã chiếm tới **{top_pct:.1f}%** toàn bộ dữ liệu (mức tập trung rất cao)."
                )
                if len(insights) >= 3:
                    break

    return insights


def explain_quality_report(job_id: int, quality_data: dict[str, Any]) -> str:
    issues = quality_data.get("quality_issues") or []
    records = quality_data.get("suspicious_records") or []
    total_suspicious = int(quality_data.get("suspicious_total") or 0)

    if not issues and total_suspicious == 0:
        return (
            "Nhìn vào báo cáo kiểm tra tệp nguồn, bộ dữ liệu này **khá sạch ngay từ đầu** — không ghi nhận lỗi thiếu dữ liệu, dòng trùng lặp hay sai kiểu. "
            "Bạn có thể yên tâm chuyển sang bước phân tích xu hướng và tìm điểm bất thường."
        )

    sorted_issues = sorted(issues, key=lambda x: float(x.get("issue_rate") or 0), reverse=True)
    top_issue = sorted_issues[0]
    top_col = top_issue.get("column_name") or "toàn bộ tệp"
    top_rate = float(top_issue.get("issue_rate") or 0) * 100

    lines = [
        f"Mình đã xem qua báo cáo chất lượng tệp nguồn. Điểm đáng chú ý nhất là cột **`{top_col}`** gặp vấn đề `{top_issue.get('issue_type')}` với tỷ lệ **{top_rate:.1f}%** ({int(top_issue.get('issue_count') or 0):,} lỗi).",
        f"Tổng cộng hệ thống ghi nhận **{len(issues)} nhóm lỗi** và **{total_suspicious:,} bản ghi đáng ngờ**.",
        "",
        "**Chi tiết các lỗi nổi bật:**",
    ]
    for item in sorted_issues[:6]:
        col = item.get("column_name") or "Toàn bộ tệp"
        itype = item.get("issue_type") or "UNKNOWN"
        count = int(item.get("issue_count") or 0)
        rate = float(item.get("issue_rate") or 0) * 100
        lines.append(f"- **`{col}`** (`{itype}`): **{count:,}** lỗi ({rate:.1f}%).")

    if records:
        lines.append("")
        lines.append("**Ví dụ thực tế trong tệp nguồn:**")
        for rec in records[:3]:
            lines.append(
                f"- Dòng **{rec.get('source_row_number')}** ở cột `{rec.get('column_name')}` có giá trị `{rec.get('original_value')}` ({rec.get('reason') or rec.get('issue_type')})."
            )

    lines.append("")
    lines.append("Nếu bạn muốn, mình có thể kiểm tra tiếp xem sau khi làm sạch thì các cột số có còn ngoại lai hay biến động bất thường không.")
    return "\n".join(lines)


def explain_column_statistics(
    job_id: int,
    stats_data: dict[str, Any],
    ml_summary: dict[str, Any] | None = None,
) -> str:
    columns = stats_data.get("columns") or []
    if not columns:
        return "Hiện chưa có dữ liệu thống kê cột cho tệp này."

    domain = _detect_domain(columns)
    numeric_cols = []
    categorical_cols = []
    missing_cols = []

    for col in columns:
        name = col.get("column_name", "Unknown")
        st = col.get("statistics") or {}
        if int(st.get("missing_count") or 0) > 0:
            missing_cols.append((name, int(st["missing_count"])))
        if isinstance(st.get("mean"), (int, float)):
            numeric_cols.append((name, float(st["mean"]), st.get("min"), st.get("max")))
        else:
            categorical_cols.append((name, st.get("distinct_count")))

    total_rows = (ml_summary or {}).get("total_rows")
    row_txt = f" với **{total_rows:,} dòng**" if total_rows else ""
    lines = [
        f"Nhìn vào cấu trúc cột, đây là bộ **{domain}** gồm **{len(columns)} cột** ({len(numeric_cols)} cột số, {len(categorical_cols)} cột phân loại/văn bản){row_txt}.",
        "",
        "**Một vài con số đáng chú ý ở các cột chính:**",
    ]
    for name, mean_v, min_v, max_v in numeric_cols[:5]:
        lines.append(f"- **`{name}`**: trung bình đạt **{mean_v:,.2f}**, dao động từ **{min_v}** đến **{max_v}**.")

    skewed = (ml_summary or {}).get("skewed_columns") or []
    if skewed:
        lines.append("")
        lines.append("**Về hình dạng phân bố dữ liệu:**")
        for sk in skewed[:3]:
            meaning = (
                "phần lớn giá trị nằm ở mức thấp, nhưng có một nhóm ít giá trị cực lớn kéo trung bình lên"
                if sk["skewness"] > 0
                else "phần lớn giá trị ở mức cao, kèm một số ít giá trị rất thấp"
            )
            lines.append(f"- Cột **`{sk['column']}`** lệch mạnh (skewness = {sk['skewness']}) — nghĩa là {meaning}.")

    if missing_cols:
        lines.append("")
        lines.append("**Lưu ý dữ liệu thiếu còn sót:** " + ", ".join(f"`{n}` ({c:,})" for n, c in missing_cols[:4]) + ".")

    corrs = (ml_summary or {}).get("strong_correlations") or []
    if corrs:
        lines.append("")
        lines.append("**Gợi ý cặp cột rất đáng vẽ biểu đồ so sánh:**")
        for c in corrs[:3]:
            lines.append(f"- **`{c['column_a']}`** và **`{c['column_b']}`** ({c['direction']}, r = **{c['correlation']}**).")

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
    return (
        f"Biểu đồ so sánh 2 cột này đang dùng dạng `{kind}`, tính trên **{complete:,}/{total:,}** dòng có đủ giá trị. "
        "Bạn có thể bấm trực tiếp vào từng điểm hoặc cột trên biểu đồ để xem chi tiết nhóm dữ liệu tương ứng."
    )


def generate_audit_synthesis(
    metrics: dict[str, Any],
    findings: list[AuditFinding],
    ml_summary: dict[str, Any] | None = None,
) -> tuple[str, list[AuditRecommendation]]:
    score = metrics["health_score"]
    grade = metrics["health_grade"]
    ml_anom = (ml_summary or {}).get("ml_anomalies") or {}

    parts = [f"Tổng thể dữ liệu đạt mức {grade} ({score}/100) trên {metrics['total_columns']} cột."]
    if ml_anom.get("enabled") and ml_anom.get("anomaly_count", 0) > 0:
        parts.append(
            f"Mô hình IsolationForest phát hiện {ml_anom['anomaly_count']:,} dòng bất thường đa biến ({ml_anom['anomaly_rate'] * 100:.1f}%) — nên kiểm tra nguyên nhân hoặc cắt ngưỡng ngoại lai trước khi lập báo cáo."
        )
    elif not findings:
        parts.append("Dữ liệu rất ổn định, chưa thấy dấu hiệu bất thường nghiêm trọng.")

    recommendations: list[AuditRecommendation] = []
    categories = {f.category for f in findings}

    if "ml_anomaly" in categories or "volatility" in categories:
        recommendations.append(
            AuditRecommendation(
                priority="high",
                title="Xử lý giá trị ngoại lai & giảm biến động mạnh",
                action_detail="Áp dụng cắt ngưỡng IQR (handle_outliers) để hạn chế các điểm cực trị làm méo trung bình và biểu đồ.",
                suggested_rule="handle_outliers",
            )
        )
    if "completeness" in categories or any("MISSING_VALUE" in f.title for f in findings):
        recommendations.append(
            AuditRecommendation(
                priority="high",
                title="Xử lý triệt để giá trị bị thiếu",
                action_detail="Dùng quy tắc missing_values để điền trung vị/mode hoặc loại bỏ các dòng khuyết nhiều thông tin.",
                suggested_rule="missing_values",
            )
        )
    if any("DUPLICATE" in f.title for f in findings):
        recommendations.append(
            AuditRecommendation(
                priority="medium",
                title="Loại bỏ bản ghi trùng lặp",
                action_detail="Chạy remove_duplicates để tránh cộng dồn sai số liệu tổng hợp.",
                suggested_rule="remove_duplicates",
            )
        )
    if not recommendations:
        recommendations.append(
            AuditRecommendation(
                priority="low",
                title="Chuẩn hóa đồng nhất văn bản",
                action_detail="Có thể chạy thêm standardize_text nếu muốn đồng bộ chữ hoa/thường cho đẹp báo cáo.",
                suggested_rule="standardize_text",
            )
        )

    return " ".join(parts), recommendations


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
    domain = _detect_domain(columns)

    # Check if user mentions a specific column
    matched_col = None
    for col in columns:
        cname = col.get("column_name", "")
        if cname and len(cname) >= 2 and _norm(cname) in q:
            matched_col = col
            break

    # 1. Root-cause / "tại sao" / "cột nào ảnh hưởng" intent
    if any(k in q for k in ("tai sao", "vi sao", "nguyen nhan", "dua vao cot", "anh huong", "tac dong", "yeu to nao")):
        if df is not None:
            rc = explain_anomaly_root_cause(df, target_column=matched_col["column_name"] if matched_col else None)
            lines = [
                f"Mình vừa chạy mô hình **RandomForest** và đối chiếu nhóm dòng bất thường với nhóm bình thường trong bộ {domain} này. Đây là những nguyên nhân rõ nhất:"
            ]
            if rc["anomaly_drivers"]:
                lines.append("")
                lines.append("**1. Cột số kéo dữ liệu lệch khỏi mức bình thường:**")
                for d in rc["anomaly_drivers"]:
                    lines.append(
                        f"- **`{d['column']}`**: ở nhóm bất thường trung bình đạt **{d['anomaly_mean']:,.2f}**, {d['direction']} so với mức bình thường **{d['normal_mean']:,.2f}** (lệch **{d['z_shift']}σ**)."
                    )
            if rc["feature_influences"] and rc["target_column"]:
                lines.append("")
                lines.append(f"**2. Yếu tố ảnh hưởng mạnh nhất lên `{rc['target_column']}`:**")
                for inf in rc["feature_influences"]:
                    lines.append(
                        f"- **`{inf['column']}`** giải thích tới **{inf['importance_pct']}%** mức biến động (tương quan r = **{inf['correlation']}**)."
                    )
            if rc["categorical_drivers"]:
                lines.append("")
                lines.append("**3. Nhóm phân loại tập trung nhiều bất thường nhất:**")
                for cd in rc["categorical_drivers"]:
                    lines.append(
                        f"- Nhóm **`{cd['column']} = {cd['value']}`** chiếm **{cd['anomaly_share']}%** số dòng bất thường (cao gấp **{cd['lift']} lần** tỷ lệ chung {cd['overall_share']}%)."
                    )
            if len(lines) > 1:
                lines.append("")
                lines.append("Tóm lại, nếu bạn muốn ổn định dữ liệu, nên tập trung kiểm tra các cột đứng đầu ở mục 1 và 2 trước.")
                return "\n".join(lines)

    # 2. Specific column deep dive
    if matched_col is not None:
        cname = matched_col["column_name"]
        st = matched_col.get("statistics") or {}
        lines = [f"Mình đã xem kỹ cột **`{cname}`** cho bạn:"]
        if isinstance(st.get("mean"), (int, float)):
            lines.append(
                f"- Đây là cột số có trung bình **{st['mean']:,.2f}**, giá trị nhỏ nhất **{st.get('min')}** và lớn nhất **{st.get('max')}**."
            )
        if st.get("missing_count"):
            lines.append(f"- Hiện vẫn còn **{st['missing_count']:,}** giá trị thiếu.")
        else:
            lines.append("- Cột này không còn giá trị thiếu.")
        if df is not None and cname in df.columns:
            top_q = query_dataframe(df, group_by=cname, agg="count", limit=5)
            if top_q.get("results"):
                lines.append("- **5 giá trị xuất hiện nhiều nhất:** " + ", ".join(f"`{r['group']}` ({r['value']:,})" for r in top_q["results"]) + ".")
        return "\n".join(lines)

    # 3. Missing values / quality intent
    if any(k in q for k in ("thieu", "missing", "rong", "chat luong", "loi", "dang ngo", "trung")):
        return explain_quality_report(job_id, quality_data)

    # 4. Volatility / outliers / anomalies intent
    if any(k in q for k in ("bien dong", "ngoai lai", "outlier", "bat thuong", "bat on", "anomaly", "lech")):
        lines = ["Về mức độ biến động và các điểm bất thường trong tệp này:"]
        ml_anom = (ml_summary or {}).get("ml_anomalies") or {}
        if ml_anom.get("enabled"):
            lines.append(
                f"- Mô hình **IsolationForest** phát hiện **{ml_anom['anomaly_count']:,} dòng bất thường đa biến** ({ml_anom['anomaly_rate'] * 100:.1f}% dữ liệu)."
            )
        skewed = (ml_summary or {}).get("skewed_columns") or []
        if skewed:
            for sk in skewed[:3]:
                lines.append(f"- Cột **`{sk['column']}`** bị **{sk['direction']}** (skewness = {sk['skewness']}), cho thấy có một nhóm giá trị cực trị kéo lệch phân bố.")
        vol_signals = [s for s in metrics.get("signals", []) if s["category"] == "volatility"]
        for s in vol_signals:
            lines.append(f"- **`{s['column']}`**: {s['detail']}")
        lines.append("")
        lines.append("Nếu bạn muốn biết **cột nào gây ra các bất thường này**, cứ hỏi mình: *\"Tại sao lại bất thường và cột nào làm ảnh hưởng?\"* nhé.")
        return "\n".join(lines)

    # 5. Correlation / comparison intent
    if any(k in q for k in ("tuong quan", "so sanh", "cap cot", "lien he")):
        corrs = (ml_summary or {}).get("strong_correlations") or []
        if corrs:
            lines = ["Mình tìm thấy các cặp cột có mối liên hệ mạnh nhất trong bộ dữ liệu này:"]
            for c in corrs:
                lines.append(f"- **`{c['column_a']}` ↔ `{c['column_b']}`**: {c['direction']} với hệ số r = **{c['correlation']}**.")
            return "\n".join(lines)
        return "Các cột số trong tệp này không có cặp nào đạt tương quan tuyến tính mạnh (|r| >= 0.6) — tức là các biến khá độc lập nhau."

    # 6. Follow-up / deeper insights intent
    if any(k in q for k in ("con dieu gi", "con gi nua", "con gi khac", "sau hon", "them thong tin", "chi tiet hon", "khac khong", "gi nua")):
        lines = ["Ngoài tổng quan ban đầu, mình soi sâu thêm vào từng dòng dữ liệu và thấy vài điểm khá thú vị:"]
        biz = _discover_business_insights(df)
        for insight in biz:
            lines.append(f"- {insight}")
        skewed = (ml_summary or {}).get("skewed_columns") or []
        for sk in skewed[:2]:
            lines.append(f"- Cột **`{sk['column']}`** có phân bố {sk['direction']} (skewness = **{sk['skewness']}**).")
        corrs = (ml_summary or {}).get("strong_correlations") or []
        for c in corrs[:2]:
            lines.append(f"- Cặp **`{c['column_a']}` ↔ `{c['column_b']}`** có {c['direction']} (r = **{c['correlation']}**).")
        if len(lines) == 1:
            lines.append("- Dữ liệu phân bố khá cân đối, không có thêm điểm lệch hay tập trung cực đoan nào đáng lo.")
        lines.append("")
        lines.append("Bạn muốn mình đào sâu vào nguyên nhân bất thường hay soi riêng một cột cụ thể nào không?")
        return "\n".join(lines)

    # 7. Statistics intent
    if any(k in q for k in ("thong ke", "phan bo")):
        return explain_column_statistics(job_id, stats_data, ml_summary)

    # 8. Natural analyst overview (default)
    biz = _discover_business_insights(df)
    total_rows = (ml_summary or {}).get("total_rows")
    row_txt = f" ({total_rows:,} dòng, {metrics['total_columns']} cột)" if total_rows else f" ({metrics['total_columns']} cột)"
    lines = [
        f"Nhìn chung, đây là một bộ **{domain}**{row_txt} có sức khỏe dữ liệu ở mức **{metrics['health_grade']} ({metrics['health_score']}/100)**.",
    ]
    ml_anom = (ml_summary or {}).get("ml_anomalies") or {}
    if ml_anom.get("enabled") and ml_anom.get("anomaly_count", 0) > 0:
        lines.append(
            f"Điểm cần lưu ý nhất là mô hình **IsolationForest** phát hiện **{ml_anom['anomaly_count']:,} dòng bất thường đa biến** ({ml_anom['anomaly_rate'] * 100:.1f}%) — nếu dùng để tính trung bình hay dự báo thì nhóm này sẽ làm lệch kết quả."
        )
    if biz:
        lines.append("")
        lines.append("**Một vài phát hiện thực tế từ dữ liệu:**")
        for insight in biz:
            lines.append(f"- {insight}")
    lines.append("")
    lines.append(
        "Bạn có thể hỏi mình tự nhiên như đang trao đổi trực tiếp, ví dụ: *\"Tại sao lại bất thường và cột nào ảnh hưởng?\"*, *\"Còn điều gì đáng chú ý nữa không?\"*, hoặc hỏi thẳng tên cột như *\"Xem kỹ cột Profit\"*."
    )
    return "\n".join(lines)
