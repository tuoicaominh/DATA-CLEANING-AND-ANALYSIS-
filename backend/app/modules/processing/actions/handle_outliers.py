from math import floor


def _to_float(value) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _percentile(sorted_values: list[float], p: float) -> float:
    if len(sorted_values) == 1:
        return sorted_values[0]
    k = (len(sorted_values) - 1) * p
    f = floor(k)
    c = min(f + 1, len(sorted_values) - 1)
    if f == c:
        return sorted_values[f]
    return sorted_values[f] + (sorted_values[c] - sorted_values[f]) * (k - f)


def apply(headers: list[str], rows: list[list], parameters: dict) -> tuple[list[list], int]:
    strategy = parameters.get("strategy", "clip")
    if strategy not in {"clip", "drop"}:
        raise ValueError("Chiến lược xử lý ngoại lai phải là 'clip' hoặc 'drop'.")

    try:
        factor = float(parameters.get("factor", 1.5))
    except (TypeError, ValueError) as exc:
        raise ValueError("Hệ số IQR không hợp lệ.") from exc
    if factor <= 0:
        raise ValueError("Hệ số IQR phải lớn hơn 0.")

    column = parameters.get("column")
    if column is not None:
        if not isinstance(column, str) or column not in headers:
            raise ValueError("Hãy chọn một cột số hợp lệ để xử lý ngoại lai.")
        target_indices = [headers.index(column)]
    else:
        target_indices = list(range(len(headers)))

    bounds: dict[int, tuple[float, float]] = {}
    for idx in target_indices:
        numeric_values = sorted(
            val for row in rows if idx < len(row) and (val := _to_float(row[idx])) is not None
        )
        if len(numeric_values) >= 4:
            q1 = _percentile(numeric_values, 0.25)
            q3 = _percentile(numeric_values, 0.75)
            iqr = q3 - q1
            bounds[idx] = (q1 - factor * iqr, q3 + factor * iqr)

    if not bounds:
        return [list(row) for row in rows], 0

    result: list[list] = []
    affected = 0
    for row in rows:
        new_row = list(row)
        drop_row = False
        row_affected = False
        for idx, (lower, upper) in bounds.items():
            val = _to_float(new_row[idx]) if idx < len(new_row) else None
            if val is not None and (val < lower or val > upper):
                row_affected = True
                if strategy == "drop":
                    drop_row = True
                    break
                clipped = lower if val < lower else upper
                new_row[idx] = str(round(clipped, 6)) if isinstance(new_row[idx], str) else round(clipped, 6)
        if row_affected:
            affected += 1
        if not drop_row:
            result.append(new_row)

    return result, affected
