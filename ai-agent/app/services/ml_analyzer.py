import io
from typing import Any

import pandas as pd
from sklearn.ensemble import IsolationForest


def load_dataframe(content: bytes, filename: str) -> pd.DataFrame:
    """Load CSV, XLSX/XLS, or JSON bytes into a pandas DataFrame."""
    lower = filename.lower()
    buffer = io.BytesIO(content)
    if lower.endswith(".json"):
        return pd.read_json(buffer)
    if lower.endswith(".xlsx") or lower.endswith(".xls"):
        return pd.read_excel(buffer)
    return pd.read_csv(buffer)


def run_ml_deep_analysis(df: pd.DataFrame, contamination: float = 0.05) -> dict[str, Any]:
    """Run multivariate ML anomaly detection (IsolationForest) and correlation analysis."""
    total_rows = int(len(df))
    total_cols = int(len(df.columns))
    numeric_df = df.select_dtypes(include="number").dropna(axis=1, how="all")
    numeric_cols = list(numeric_df.columns)

    result: dict[str, Any] = {
        "total_rows": total_rows,
        "total_columns": total_cols,
        "numeric_columns": numeric_cols,
        "ml_anomalies": {
            "enabled": False,
            "anomaly_count": 0,
            "anomaly_rate": 0.0,
            "sample_rows": [],
        },
        "strong_correlations": [],
        "skewed_columns": [],
    }

    if total_rows < 10 or not numeric_cols:
        return result

    # Fill remaining NaNs with median for ML model input
    filled = numeric_df.fillna(numeric_df.median(numeric_only=True))

    # 1. Multivariate anomaly detection with IsolationForest
    try:
        model = IsolationForest(
            n_estimators=100,
            contamination=min(max(contamination, 0.01), 0.2),
            random_state=42,
        )
        preds = model.fit_predict(filled)
        scores = model.decision_function(filled)
        anomaly_indices = [int(i) for i, p in enumerate(preds) if p == -1]
        # Sort by most anomalous (lowest decision_function score)
        anomaly_indices.sort(key=lambda idx: float(scores[idx]))

        sample_rows = []
        for idx in anomaly_indices[:5]:
            row_dict = {col: _safe_val(df.iloc[idx][col]) for col in df.columns[:8]}
            sample_rows.append(
                {
                    "row_number": idx + 1,
                    "anomaly_score": round(float(scores[idx]), 4),
                    "values": row_dict,
                }
            )

        result["ml_anomalies"] = {
            "enabled": True,
            "algorithm": "IsolationForest",
            "anomaly_count": len(anomaly_indices),
            "anomaly_rate": round(len(anomaly_indices) / total_rows, 4),
            "sample_rows": sample_rows,
        }
    except Exception as exc:
        result["ml_anomalies"]["error"] = str(exc)

    # 2. Pearson correlation matrix (strong correlations |r| >= 0.6)
    if len(numeric_cols) >= 2:
        corr = filled.corr(method="pearson")
        strong = []
        for i, col_a in enumerate(numeric_cols):
            for col_b in numeric_cols[i + 1:]:
                val = corr.loc[col_a, col_b]
                if pd.notna(val) and abs(float(val)) >= 0.6:
                    strong.append(
                        {
                            "column_a": col_a,
                            "column_b": col_b,
                            "correlation": round(float(val), 4),
                            "direction": "tương quan thuận" if float(val) > 0 else "tương quan nghịch",
                        }
                    )
        strong.sort(key=lambda item: abs(item["correlation"]), reverse=True)
        result["strong_correlations"] = strong[:8]

    # 3. Distribution skewness
    skewed = []
    for col in numeric_cols:
        series = filled[col]
        if series.nunique() > 2:
            skew_val = float(series.skew())
            if pd.notna(skew_val) and abs(skew_val) >= 1.0:
                skewed.append(
                    {
                        "column": col,
                        "skewness": round(skew_val, 3),
                        "direction": "lệch phải (đuôi dài giá trị lớn)" if skew_val > 0 else "lệch trái (đuôi dài giá trị nhỏ)",
                    }
                )
    result["skewed_columns"] = skewed[:8]
    return result


def query_dataframe(
    df: pd.DataFrame,
    *,
    group_by: str | None = None,
    metric_column: str | None = None,
    agg: str = "count",
    filter_column: str | None = None,
    filter_value: str | None = None,
    sort_desc: bool = True,
    limit: int = 10,
) -> dict[str, Any]:
    """Safe structured query on the cleaned DataFrame (filter, groupby, agg, top-N)."""
    working = df
    if filter_column:
        if filter_column not in working.columns:
            return {"error": f"Cột lọc '{filter_column}' không tồn tại."}
        if filter_value is not None:
            working = working[working[filter_column].astype(str).str.lower() == str(filter_value).lower()]

    limit = max(1, min(50, int(limit)))
    valid_aggs = {"count", "sum", "mean", "min", "max", "median"}
    if agg not in valid_aggs:
        return {"error": f"Hàm tổng hợp phải thuộc {sorted(valid_aggs)}."}

    if group_by:
        if group_by not in working.columns:
            return {"error": f"Cột nhóm '{group_by}' không tồn tại."}
        if agg == "count" and not metric_column:
            series = working.groupby(group_by, dropna=False).size()
        else:
            target = metric_column or group_by
            if target not in working.columns:
                return {"error": f"Cột tính toán '{target}' không tồn tại."}
            series = getattr(working.groupby(group_by, dropna=False)[target], agg)()
        series = series.sort_values(ascending=not sort_desc).head(limit)
        return {
            "group_by": group_by,
            "metric_column": metric_column,
            "agg": agg,
            "matched_rows": int(len(working)),
            "results": [
                {"group": _safe_val(k), "value": _safe_val(v)} for k, v in series.items()
            ],
        }

    # No group_by: return top rows or single metric
    if metric_column:
        if metric_column not in working.columns:
            return {"error": f"Cột '{metric_column}' không tồn tại."}
        val = getattr(working[metric_column], agg)()
        return {
            "metric_column": metric_column,
            "agg": agg,
            "matched_rows": int(len(working)),
            "value": _safe_val(val),
        }

    sample = working.head(limit)
    return {
        "matched_rows": int(len(working)),
        "columns": list(sample.columns),
        "rows": [{col: _safe_val(row[col]) for col in sample.columns} for _, row in sample.iterrows()],
    }


def _safe_val(value: Any) -> Any:
    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        return value.item()
    return value
