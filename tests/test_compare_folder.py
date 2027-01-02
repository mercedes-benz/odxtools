# SPDX-License-Identifier: MIT

import csv
import json
import shutil
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest import mock

import odxtools.cli.compare as compare

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"

FULL_SERVICE_COUNTS = {
    "somersault_protocol": 0,
    "somersault_base_variant": 8,
    "somersault_lazy": 6,
    "somersault_assiduous": 9,
}

MODIFIED_SERVICE_COUNTS = {
    **FULL_SERVICE_COUNTS,
    "somersault_young": 8,
}


def _run_compare(**kwargs: object) -> None:
    defaults: dict[str, object] = {
        "pdx_file": None,
        "folder": None,
        "recursive": False,
        "variants": None,
        "database": None,
        "verbose": False,
        "output_format": "text",
        "output_file": None,
        "fail_on_diff": False,
        "profile": False,
        "ignore": None,
    }
    defaults.update(kwargs)
    compare.run(Namespace(**defaults))


class TestCompareFolder(unittest.TestCase):

    def test_folder_is_compared_alphabetically_and_exported_as_json(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "versions"
            folder.mkdir()
            shutil.copy(EXAMPLES / "somersault.pdx", folder / "b_modified.pdx")
            shutil.copy(EXAMPLES / "somersault_modified.pdx", folder / "a_base.pdx")
            shutil.copy(EXAMPLES / "somersault.pdx", folder / "c_again.pdx")
            report_path = Path(temporary) / "report.json"

            _run_compare(
                folder=str(folder),
                output_format="json",
                output_file=str(report_path),
            )

            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(
                [pair["older"] for pair in report["pairs"]],
                ["a_base.pdx", "b_modified.pdx"],
            )
            self.assertEqual(
                [pair["newer"] for pair in report["pairs"]],
                ["b_modified.pdx", "c_again.pdx"],
            )
            first_pair = report["pairs"][0]
            summary = first_pair["changes"]["summary"]
            self.assertIn("new_services", summary)
            self.assertIn("deleted_services", summary)
            self.assertIn("changed_services", summary)
            self.assertEqual(first_pair["total_services"], FULL_SERVICE_COUNTS)

    def test_one_pdx_file_does_not_write_a_report(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "versions"
            folder.mkdir()
            shutil.copy(EXAMPLES / "somersault.pdx", folder / "only.pdx")
            report_path = Path(temporary) / "report.json"

            _run_compare(
                folder=str(folder),
                output_format="json",
                output_file=str(report_path),
            )

            self.assertFalse(report_path.exists())

    def test_recursive_uses_relative_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "tree"
            (folder / "v1").mkdir(parents=True)
            (folder / "v2").mkdir(parents=True)
            shutil.copy(EXAMPLES / "somersault.pdx", folder / "v1" / "ecu.pdx")
            shutil.copy(EXAMPLES / "somersault_modified.pdx", folder / "v2" / "ecu.pdx")
            report_path = Path(temporary) / "report.json"

            _run_compare(
                folder=str(folder),
                recursive=True,
                output_format="json",
                output_file=str(report_path),
            )

            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(len(report["pairs"]), 1)
            self.assertEqual(report["pairs"][0]["older"], "v1/ecu.pdx")
            self.assertEqual(report["pairs"][0]["newer"], "v2/ecu.pdx")

    def test_variants_filter_total_services(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "versions"
            folder.mkdir()
            shutil.copy(EXAMPLES / "somersault.pdx", folder / "a.pdx")
            shutil.copy(EXAMPLES / "somersault_modified.pdx", folder / "b.pdx")
            report_path = Path(temporary) / "report.json"

            _run_compare(
                folder=str(folder),
                variants=["somersault_base_variant"],
                output_format="json",
                output_file=str(report_path),
            )

            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(
                report["pairs"][0]["total_services"],
                {"somersault_base_variant": 8},
            )

    def test_fail_on_diff_exits_when_differences_exist(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "versions"
            folder.mkdir()
            shutil.copy(EXAMPLES / "somersault.pdx", folder / "a.pdx")
            shutil.copy(EXAMPLES / "somersault_modified.pdx", folder / "b.pdx")

            with self.assertRaises(SystemExit) as caught:
                _run_compare(folder=str(folder), fail_on_diff=True)
            self.assertEqual(caught.exception.code, 1)

    def test_fail_on_diff_succeeds_when_files_match(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "versions"
            folder.mkdir()
            shutil.copy(EXAMPLES / "somersault.pdx", folder / "a.pdx")
            shutil.copy(EXAMPLES / "somersault.pdx", folder / "b.pdx")

            _run_compare(folder=str(folder), fail_on_diff=True)

    def test_yaml_and_csv_exports(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "versions"
            folder.mkdir()
            shutil.copy(EXAMPLES / "somersault.pdx", folder / "a.pdx")
            shutil.copy(EXAMPLES / "somersault_modified.pdx", folder / "b.pdx")
            yaml_path = Path(temporary) / "report.yaml"
            csv_path = Path(temporary) / "report.csv"

            _run_compare(
                folder=str(folder),
                output_format="yaml",
                output_file=str(yaml_path),
            )
            self.assertIn("folder:", yaml_path.read_text(encoding="utf-8"))

            _run_compare(
                folder=str(folder),
                output_format="csv",
                output_file=str(csv_path),
            )
            with csv_path.open(encoding="utf-8") as handle:
                rows = list(csv.reader(handle))
            self.assertEqual(rows[0][0], "older")
            self.assertEqual(len(rows), 2)

    def test_text_export_with_output_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "versions"
            folder.mkdir()
            shutil.copy(EXAMPLES / "somersault.pdx", folder / "a.pdx")
            shutil.copy(EXAMPLES / "somersault_modified.pdx", folder / "b.pdx")
            text_path = Path(temporary) / "report.txt"

            _run_compare(
                folder=str(folder),
                output_format="text",
                output_file=str(text_path),
            )
            content = text_path.read_text(encoding="utf-8")
            self.assertIn("Comparison report summary:", content)
            self.assertNotIn('"pairs"', content)

    def test_output_file_without_output_format_writes_text(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "versions"
            folder.mkdir()
            shutil.copy(EXAMPLES / "somersault.pdx", folder / "a.pdx")
            shutil.copy(EXAMPLES / "somersault_modified.pdx", folder / "b.pdx")
            text_path = Path(temporary) / "implicit.txt"

            _run_compare(
                folder=str(folder),
                output_file=str(text_path),
            )
            content = text_path.read_text(encoding="utf-8")
            self.assertIn("Comparison report summary:", content)

    def test_invalid_folder_exits(self) -> None:
        with self.assertRaises(SystemExit) as caught:
            _run_compare(folder="/no/such/folder/here")
        self.assertEqual(caught.exception.code, 1)

    def test_pdx_file_and_folder_together_exits(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "versions"
            folder.mkdir()
            shutil.copy(EXAMPLES / "somersault.pdx", folder / "a.pdx")

            with self.assertRaises(SystemExit) as caught:
                _run_compare(
                    pdx_file=str(EXAMPLES / "somersault.pdx"),
                    folder=str(folder),
                )
            self.assertEqual(caught.exception.code, 1)

    def test_yaml_export_without_pyyaml_exits(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "versions"
            folder.mkdir()
            shutil.copy(EXAMPLES / "somersault.pdx", folder / "a.pdx")
            shutil.copy(EXAMPLES / "somersault_modified.pdx", folder / "b.pdx")
            yaml_path = Path(temporary) / "report.yaml"

            with mock.patch.object(compare, "yaml", None):
                with self.assertRaises(SystemExit) as caught:
                    _run_compare(
                        folder=str(folder),
                        output_format="yaml",
                        output_file=str(yaml_path),
                    )
                self.assertEqual(caught.exception.code, 1)
                self.assertFalse(yaml_path.exists())

    def test_identical_pdx_pair_reports_zero_service_changes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "versions"
            folder.mkdir()
            shutil.copy(EXAMPLES / "somersault.pdx", folder / "a.pdx")
            shutil.copy(EXAMPLES / "somersault.pdx", folder / "b.pdx")
            report_path = Path(temporary) / "report.json"

            _run_compare(
                folder=str(folder),
                output_format="json",
                output_file=str(report_path),
            )

            report = json.loads(report_path.read_text(encoding="utf-8"))
            summary = report["pairs"][0]["changes"]["summary"]
            self.assertEqual(summary["new_services"], 0)
            self.assertEqual(summary["deleted_services"], 0)
            self.assertEqual(summary["changed_services"], 0)
            self.assertEqual(report["pairs"][0]["total_services"], FULL_SERVICE_COUNTS)
