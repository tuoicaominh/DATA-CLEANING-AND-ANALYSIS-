import pytest

from app.modules.processing.actions import HANDLERS
from app.modules.processing.statistics import compare_columns, summarize_columns


def test_handle_outliers_small_dataset_noop():
    headers = ["x"]
    rows = [[1], [2], [100]]
    cleaned, affected = HANDLERS["handle_outliers"](headers, rows, {"column": "x", "strategy": "clip"})
    assert affected == 0
    assert cleaned == rows


def test_handle_outliers_ignores_non_numeric_values():
    headers = ["x"]
    rows = [[10], [11], [12], [13], ["N/A"], [None], [500]]
    cleaned, affected = HANDLERS["handle_outliers"](headers, rows, {"column": "x", "strategy": "drop"})
    assert affected == 1
    assert len(cleaned) == 6
    assert [500] not in cleaned


def test_handle_outliers_invalid_params():
    with pytest.raises(ValueError):
        HANDLERS["handle_outliers"](["x"], [[1], [2], [3], [4]], {"column": "missing"})
    with pytest.raises(ValueError):
        HANDLERS["handle_outliers"](["x"], [[1], [2], [3], [4]], {"column": "x", "strategy": "median"})
    with pytest.raises(ValueError):
        HANDLERS["handle_outliers"](["x"], [[1], [2], [3], [4]], {"column": "x", "factor": -1})


def test_standardize_text_all_columns_lower():
    headers = ["a", "b", "num"]
    rows = [["HELLO", "WORLD", 42], ["Test", None, 10]]
    cleaned, affected = HANDLERS["standardize_text"](headers, rows, {"case": "lower"})
    assert affected == 2
    assert cleaned[0] == ["hello", "world", 42]
    assert cleaned[1] == ["test", None, 10]


def test_summarize_columns_basic_numeric_and_text():
    headers = ["price", "item"]
    rows = [["10", "Coffee"], ["20", "Tea"], ["30", "Coffee"], ["", ""]]
    summary = list(summarize_columns(headers, rows, True))
    assert len(summary) == 2
    by_name = {name: stats for name, stats, _, _ in summary}
    assert by_name["price"]["row_count"] == 4
    assert by_name["price"]["missing_count"] == 1
    assert by_name["price"]["mean"] == 20.0
    assert by_name["item"]["distinct_count"] == 2


def test_compare_columns_numeric_scatter():
    pairs = [("10", "100"), ("20", "200"), ("30", "300")]
    result = compare_columns(pairs, True, names=("x", "y"))
    assert isinstance(result, dict)
    assert result.get("kind") == "scatter"
