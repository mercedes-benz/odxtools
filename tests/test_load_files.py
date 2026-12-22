# SPDX-License-Identifier: MIT
import shutil
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path

from odxtools import loadfile
from odxtools.database import Database

SOMERSAULT_PDX = "./examples/somersault.pdx"


class TestLoadFiles(unittest.TestCase):

    def _check_files_are_released(self, load: Callable[[Path, Path], Database],
                                  aux_name: Callable[[Path], str]) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            pdx_path = Path(tmp_dir) / "somersault.pdx"
            aux_path = Path(tmp_dir) / "notes.txt"
            shutil.copy(SOMERSAULT_PDX, pdx_path)
            aux_path.write_bytes(b"some notes")

            db = load(pdx_path, aux_path)

            # Windows refuses to delete files which are still open
            pdx_path.unlink()
            aux_path.unlink()

        self.assertGreater(len(db.auxiliary_files["jobs.py"].read()), 0)
        name = aux_name(aux_path)
        if name:
            self.assertEqual(db.auxiliary_files[name].read(), b"some notes")

    def test_load_pdx_file(self) -> None:
        self._check_files_are_released(lambda pdx, aux: loadfile.load_pdx_file(pdx), lambda aux: "")

    def test_load_files(self) -> None:
        self._check_files_are_released(lambda pdx, aux: loadfile.load_files(pdx, aux), str)

    def test_load_directory(self) -> None:
        self._check_files_are_released(lambda pdx, aux: loadfile.load_directory(pdx.parent),
                                       lambda aux: aux.name)


if __name__ == "__main__":
    unittest.main()
