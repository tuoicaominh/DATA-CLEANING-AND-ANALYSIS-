import importlib.util
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from app.modules.processing.actions import HANDLERS
from app.modules.processing.column_types import suggest_column_types, type_error
from app.modules.processing.data_io import profile_dataset, read_dataset, write_dataset
from app.modules.processing.quality import save_quality_report
from app.modules.processing.statistics import compare_columns, summarize_columns


class CleaningTests(unittest.TestCase):
    def test_missing_values_drop_or_fill_without_mutation(self):
        rows = [[0, False], [None, " "], ["ok", 1]]
        apply = HANDLERS["missing_values"]
        self.assertEqual(apply([], rows, {}), ([[0, False], ["ok", 1]], 1))
        self.assertEqual(apply([], rows, {"strategy": "fill_value", "value": 9}),
                         ([[0, False], [9, 9], ["ok", 1]], 1))
        self.assertEqual(rows[1], [None, " "])

    def test_deduplicate_preserves_first_row_and_value_types(self):
        rows = [[1, "a"], [1, "b"], ["1", "c"]]
        apply = HANDLERS["remove_duplicates"]
        self.assertEqual(apply(["id", "name"], rows, {"columns": ["id"]}),
                         ([rows[0], rows[2]], 1))
        self.assertEqual(apply(["id", "name"], rows, {}), (rows, 0))

    def test_normalization_only_changes_strings(self):
        apply = HANDLERS["normalize_format"]
        for mode, value in [("preserve", "Ab Cd"), ("upper", "AB CD"), ("lower", "ab cd")]:
            with self.subTest(mode=mode):
                self.assertEqual(apply([], [[" Ab\tCd ", 0], ["x", None]], {"case": mode}),
                                 ([[value, 0], ["X" if mode == "upper" else "x", None]],
                                  2 if mode == "upper" else 1))

    def test_invalid_cleaning_parameters(self):
        for action, parameters in [
            ("missing_values", {"strategy": "unknown"}),
            ("remove_duplicates", {"columns": ["unknown"]}),
            ("normalize_format", {"case": "unknown"}),
        ]:
            with self.subTest(action=action), self.assertRaises(ValueError):
                HANDLERS[action](["name"], [["a"]], parameters)


class DatasetTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_csv_normalizes_duplicate_and_empty_headers(self):
        path = self.root / "source.csv"
        path.write_text("Name,Name,\nLan,Hoa\n", encoding="utf-8-sig")
        self.assertEqual(read_dataset(path, ".CSV"),
                         (["Name", "Name_2", "column_3"], [["Lan", "Hoa", None]]))

    def test_csv_and_json_round_trip(self):
        for kind, rows in [("csv", [["Việt, Nam", "01"]]), ("json", [["Việt", 1], ["Nam", None]])]:
            with self.subTest(kind=kind):
                path = self.root / f"output.{kind}"
                self.assertEqual(write_dataset(path, kind, ["name", "code"], rows), kind)
                self.assertEqual(read_dataset(path, kind), (["name", "code"], rows))

    def test_json_merges_fields_and_rejects_mixed_records(self):
        path = self.root / "input.json"
        path.write_text('{"records":[{"a":1},{"b":2}]}', encoding="utf-8")
        self.assertEqual(read_dataset(path, "json"), (["a", "b"], [[1, None], [None, 2]]))
        path.write_text('[{"a":1}, [2]]', encoding="utf-8")
        with self.assertRaises(ValueError):
            read_dataset(path, "json")

    @unittest.skipUnless(importlib.util.find_spec("openpyxl"), "requires openpyxl")
    def test_xlsx_preserves_formula_like_text(self):
        from openpyxl import load_workbook

        path = self.root / "output.xlsx"
        rows = [["=1+1", 42, False]]
        write_dataset(path, "xlsx", ["name", "number", "flag"], rows)
        self.assertEqual(read_dataset(path, "xlsx"), (["name", "number", "flag"], rows))
        workbook = load_workbook(path)
        try:
            self.assertEqual(workbook.active["A2"].data_type, "s")
        finally:
            workbook.close()

    def test_profile_counts_blank_cells_and_distinct_values(self):
        self.assertEqual(profile_dataset(["amount"], [[1], [1], [0], [" "]]), [
            {"column_name": "amount", "inferred_type": "number", "missing_count": 1, "distinct_count": 2},
        ])

    def test_csv_type_inference_preserves_identifiers_with_leading_zero(self):
        self.assertEqual(suggest_column_types(
            ["code", "flag", "amount", "day", "empty"],
            [["001", "FALSE", "3.5", "29/02/2024", " "]], True,
        ), {"code": "VARCHAR", "flag": "BOOLEAN", "amount": "DECIMAL", "day": "DATE", "empty": "VARCHAR"})

    def test_type_validation_rejects_invalid_dates_nonfinite_and_boolean_numbers(self):
        for value, expected, csv_source in [
            ("29/02/2023", "DATE", True), ("1.0", "INTEGER", True),
            (float("inf"), "DECIMAL", False), (True, "INTEGER", False),
        ]:
            with self.subTest(value=value, expected=expected):
                self.assertIsNotNone(type_error(value, expected, csv_source))
        self.assertIsNone(type_error(None, "INTEGER", False))


class AnalysisTests(unittest.TestCase):
    def test_statistics_account_for_missing_values_and_histogram_edges(self):
        results = list(summarize_columns(["amount", "label"], [[0, "a"], [8, "a"], [None, "b"]], False))
        _, stats, kind, bins = results[0]
        self.assertEqual(stats, {"row_count": 3, "missing_count": 1, "distinct_count": 2,
                                 "min": 0.0, "max": 8.0, "mean": 4.0})
        self.assertEqual(kind, "histogram")
        self.assertEqual([bucket["count"] for bucket in bins], [1, 0, 0, 0, 0, 0, 0, 1])
        self.assertEqual(results[1][2:], ("frequency", [{"label": "a", "count": 2}, {"label": "b", "count": 1}]))

    def test_comparison_selects_chart_by_data_and_column_roles(self):
        for rows, names, kind, check in [
            ([(1, 2), (2, 4), (None, 5)], ("x", "y"), "scatter", {"complete": 2, "extent": [[1, 2], [2, 4]]}),
            ([(1, "a"), (3, "a")], ("amount", "group"), "average", {"points": [{"label": "a", "value": 2, "count": 2}]}),
            ([(1, "a"), (1, "a")], ("order_id", "group"), "distinct", {"points": [{"label": "a", "value": 1, "count": 2}]}),
            ([("2026-11-01 12:00 AM", "a")], ("timestamp", "group"), "hourly", {"hour_totals": [1] + [0] * 23}),
            ([("a", "b"), ("a", "b")], ("x", "y"), "pairs", {"points": [{"label": "a", "second_label": "b", "value": 2}]}),
            ([(None, "b")], ("x", "y"), "pairs", {"complete": 0, "points": []}),
        ]:
            with self.subTest(kind=kind, names=names):
                result = compare_columns(rows, False, names)
                self.assertEqual(result["kind"], kind)
                self.assertEqual({key: result[key] for key in check}, check)

    def test_quality_report_records_counts_and_source_row_numbers(self):
        db = Mock()
        save_quality_report(db, 5, ["amount"], [[" abc "], [" abc "], [None]], {"amount": 7},
                            expected_types={"amount": "INTEGER"}, csv_source=True)
        issues = {call.args[0].issue_type: call.args[0].issue_count for call in db.add.call_args_list}
        self.assertEqual(issues, {"MISSING_VALUE": 1, "EXTRA_WHITESPACE": 2, "TYPE_MISMATCH": 2, "DUPLICATE_ROW": 1})
        findings = db.execute.call_args.args[1]
        self.assertEqual([(row["source_row_number"], row["issue_type"]) for row in findings],
                         [(1, "TYPE_MISMATCH"), (2, "DUPLICATE_ROW"), (2, "TYPE_MISMATCH")])
