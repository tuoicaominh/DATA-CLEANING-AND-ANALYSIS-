VALID_CASES = {"lower", "upper", "title"}


def apply(headers: list[str], rows: list[list], parameters: dict) -> tuple[list[list], int]:
    case = parameters.get("case", "lower")
    if case not in VALID_CASES:
        raise ValueError("Kiểu chuẩn hóa chữ phải là 'lower', 'upper' hoặc 'title'.")

    column = parameters.get("column")
    if column is not None:
        if not isinstance(column, str) or column not in headers:
            raise ValueError("Cột cần chuẩn hóa chữ không tồn tại trong tệp.")
        target_indices = [headers.index(column)]
    else:
        target_indices = list(range(len(headers)))

    transform = getattr(str, case)
    result: list[list] = []
    affected = 0

    for row in rows:
        new_row = list(row)
        row_changed = False
        for idx in target_indices:
            if idx < len(new_row) and isinstance(new_row[idx], str):
                updated = transform(new_row[idx])
                if updated != new_row[idx]:
                    new_row[idx] = updated
                    row_changed = True
        if row_changed:
            affected += 1
        result.append(new_row)

    return result, affected
