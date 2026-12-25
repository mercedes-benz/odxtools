# SPDX-License-Identifier: MIT

import json
import shutil
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

import odxtools.cli.compare as compare

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class TestCompareFolder(unittest.TestCase):

    def test_folder_is_compared_alphabetically_and_exported_as_json(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "versions"
            folder.mkdir()
            shutil.copy(EXAMPLES / "somersault.pdx", folder / "b_modified.pdx")
            shutil.copy(EXAMPLES / "somersault_modified.pdx", folder / "a_base.pdx")
            shutil.copy(EXAMPLES / "somersault.pdx", folder / "c_again.pdx")
            report_path = Path(temporary) / "report.json"

            compare.run(
                Namespace(
                    pdx_file=None,
                    folder=str(folder),
                    recursive=False,
                    variants=None,
                    database=None,
                    verbose=False,
                    output_format="json",
                    output_file=str(report_path),
                    fail_on_diff=False,
                    profile=False,
                    ignore=None,
                ))

            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual([pair["older"] for pair in report["pairs"]], ["a_base.pdx", "b_modified.pdx"])
            self.assertEqual([pair["newer"] for pair in report["pairs"]], ["b_modified.pdx", "c_again.pdx"])
            summary = report["pairs"][0]["changes"]["summary"]
            self.assertIn("new_services", summary)
            self.assertIn("deleted_services", summary)
            self.assertIn("changed_services", summary)
            self.assertTrue(report["pairs"][0]["total_services"])

    def test_one_pdx_file_does_not_write_a_report(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "versions"
            folder.mkdir()
            shutil.copy(EXAMPLES / "somersault.pdx", folder / "only.pdx")
            report_path = Path(temporary) / "report.json"

            compare.run(
                Namespace(
                    pdx_file=None,
                    folder=str(folder),
                    recursive=False,
                    variants=None,
                    database=None,
                    verbose=False,
                    output_format="json",
                    output_file=str(report_path),
                    fail_on_diff=False,
                    profile=False,
                    ignore=None,
                ))

            self.assertFalse(report_path.exists())
