from app.modules.processing.actions import (
    handle_outliers,
    missing_values,
    normalize_format,
    remove_duplicates,
    standardize_text,
)


HANDLERS = {
    "missing_values": missing_values.apply,
    "remove_duplicates": remove_duplicates.apply,
    "normalize_format": normalize_format.apply,
    "handle_outliers": handle_outliers.apply,
    "standardize_text": standardize_text.apply,
}
