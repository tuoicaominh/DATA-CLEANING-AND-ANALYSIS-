import pytest

from app.modules.processing.actions import HANDLERS


def test_handle_outliers_clip():
    headers = ["id", "score"]
    rows = [
        [1, 10],
        [2, 12],
        [3, 11],
        [4, 13],
        [5, 12],
        [6, 100],
    ]
    cleaned, affected = HANDLERS["handle_outliers"](
        headers, rows, {"column": "score", "strategy": "clip", "factor": 1.5}
    )
    assert affected == 1
    assert len(cleaned) == 6
    assert cleaned[-1][1] < 100


def test_handle_outliers_drop():
    headers = ["id", "score"]
    rows = [
        [1, 10],
        [2, 12],
        [3, 11],
        [4, 13],
        [5, 12],
        [6, 100],
    ]
    cleaned, affected = HANDLERS["handle_outliers"](
        headers, rows, {"column": "score", "strategy": "drop", "factor": 1.5}
    )
    assert affected == 1
    assert len(cleaned) == 5


def test_standardize_text_title_case():
    headers = ["name", "city"]
    rows = [["nguyen van a", "ha noi"], ["TRAN THI B", "da nang"]]
    cleaned, affected = HANDLERS["standardize_text"](
        headers, rows, {"column": "name", "case": "title"}
    )
    assert affected == 2
    assert cleaned[0][0] == "Nguyen Van A"
    assert cleaned[1][0] == "Tran Thi B"
    assert cleaned[0][1] == "ha noi"


def test_standardize_text_invalid_case():
    with pytest.raises(ValueError):
        HANDLERS["standardize_text"](["name"], [["abc"]], {"case": "camel"})
