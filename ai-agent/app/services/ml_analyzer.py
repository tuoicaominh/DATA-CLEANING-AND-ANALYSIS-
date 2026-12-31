import io
from typing import Any

import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestRegressor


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


def explain_anomaly_root_cause(df: pd.DataFrame, target_column: str | None = None) -> dict[str, Any]:
    """Compute ML Root Cause: which numeric & categorical columns drive anomalies and volatility."""
    numeric_df = df.select_dtypes(include="number").dropna(axis=1, how="all")
    numeric_cols = [c for c in numeric_df.columns if "id" not in c.lower() and "postal" not in c.lower()]
    if not numeric_cols:
        numeric_cols = list(numeric_df.columns)

    result: dict[str, Any] = {
        "target_column": target_column,
        "anomaly_drivers": [],
        "feature_influences": [],
        "categorical_drivers": [],
    }
    if len(df) < 10 or not numeric_cols:
        return result

    filled = numeric_df[numeric_cols].fillna(numeric_df[numeric_cols].median(numeric_only=True))

    # 1. Which numeric columns differ most between anomalous rows and normal rows?
    try:
        iso = IsolationForest(n_estimators=100, contamination=0.05, random_state=42)
        preds = iso.fit_predict(filled)
        anom_mask = preds == -1
        norm_mask = ~anom_mask

        drivers = []
        for col in numeric_cols:
            norm_mean = float(filled.loc[norm_mask, col].mean())
            norm_std = float(filled.loc[norm_mask, col].std() or 0.0)
            anom_mean = float(filled.loc[anom_mask, col].mean())
            if norm_std > 1e-9:
                z_diff = abs(anom_mean - norm_mean) / norm_std
                drivers.append(
                    {
                        "column": col,
                        "normal_mean": round(norm_mean, 2),
                        "anomaly_mean": round(anom_mean, 2),
                        "z_shift": round(z_diff, 2),
                        "direction": "cao hơn nhiều" if anom_mean > norm_mean else "thấp hơn nhiều",
                    }
                )
        drivers.sort(key=lambda d: d["z_shift"], reverse=True)
        result["anomaly_drivers"] = drivers[:4]

        # 2. Which categorical values appear disproportionately in anomalous rows?
        cat_cols = [
            c for c in df.select_dtypes(exclude="number").columns
            if 2 <= df[c].nunique(dropna=True) <= 20
        ]
        cat_drivers = []
        for col in cat_cols[:5]:
            overall_dist = df[col].value_counts(normalize=True)
            anom_dist = df.loc[anom_mask, col].value_counts(normalize=True)
            for val, anom_share in anom_dist.head(3).items():
                overall_share = float(overall_dist.get(val, 0.0))
                if overall_share > 0.02 and anom_share / overall_share >= 1.35:
                    cat_drivers.append(
                        {
                            "column": col,
                            "value": str(val),
                            "anomaly_share": round(float(anom_share) * 100, 1),
                            "overall_share": round(overall_share * 100, 1),
                            "lift": round(float(anom_share) / overall_share, 2),
                        }
                    )
        cat_drivers.sort(key=lambda x: x["lift"], reverse=True)
        result["categorical_drivers"] = cat_drivers[:4]
    except Exception:
        pass

    # 3. Feature importance (RandomForest) on the most volatile/skewed numeric column
    if len(numeric_cols) >= 2:
        chosen = target_column if target_column in numeric_cols else None
        if chosen is None:
            skews = {c: abs(float(filled[c].skew())) for c in numeric_cols if filled[c].nunique() > 2}
            chosen = max(skews, key=skews.get) if skews else numeric_cols[0]
        result["target_column"] = chosen
        feature_cols = [c for c in numeric_cols if c != chosen]
        try:
            sample_df = filled.sample(n=min(len(filled), 1500), random_state=42)
            rf = RandomForestRegressor(n_estimators=50, max_depth=8, random_state=42)
            rf.fit(sample_df[feature_cols], sample_df[chosen])
            corrs = filled[feature_cols].corrwith(filled[chosen])
            influences = []
            for col, imp in zip(feature_cols, rf.feature_importances_):
                r_val = float(corrs[col]) if pd.notna(corrs[col]) else 0.0
                influences.append(
                    {
                        "column": col,
                        "importance_pct": round(float(imp) * 100, 1),
                        "correlation": round(r_val, 3),
                    }
                )
            influences.sort(key=lambda x: x["importance_pct"], reverse=True)
            result["feature_influences"] = influences[:5]
        except Exception:
            pass

    return result
