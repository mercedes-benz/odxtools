# SPDX-License-Identifier: MIT
import pickle
import shutil
import tempfile
import unittest
import zipfile
from collections.abc import Callable
from io import SEEK_CUR, SEEK_END, BytesIO
from pathlib import Path

from odxtools import loadfile
from odxtools.database import Database
from odxtools.exceptions import OdxError
from odxtools.reopeningfile import MAX_IN_MEMORY_SIZE
from odxtools.writepdxfile import write_pdx_file

SOMERSAULT_PDX = "./examples/somersault.pdx"
LARGE_CONTENT = bytes(range(256)) * (MAX_IN_MEMORY_SIZE // 256) + b"the end"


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


class TestLargeAuxiliaryFiles(unittest.TestCase):
    """Large auxiliary files are read from disk whenever they are accessed"""

    def setUp(self) -> None:
        tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(tmp_dir.cleanup)
        self.dir = Path(tmp_dir.name)
        self.pdx_path = self.dir / "large.pdx"
        self._write_pdx(LARGE_CONTENT)

    def _write_pdx(self, content: bytes) -> None:
        shutil.copy(SOMERSAULT_PDX, self.pdx_path)
        with zipfile.ZipFile(self.pdx_path, "a", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("flash.bin", content)

    def _check_content(self, db: Database, name: str) -> None:
        aux_file = db.auxiliary_files[name]
        self.assertNotIsInstance(aux_file, BytesIO)

        for _ in range(2):
            self.assertEqual(aux_file.read(), LARGE_CONTENT)
            aux_file.seek(0)

        self.assertEqual(aux_file.read(3), LARGE_CONTENT[:3])
        self.assertEqual(aux_file.read(), LARGE_CONTENT[3:])
        self.assertEqual(aux_file.read(), b"")
        aux_file.seek(-7, SEEK_END)
        self.assertEqual(aux_file.read(), b"the end")
        aux_file.seek(0)

    def test_pdx_file(self) -> None:
        db = loadfile.load_pdx_file(self.pdx_path)
        self._check_content(db, "flash.bin")

        out_path = self.dir / "out.pdx"
        write_pdx_file(str(out_path), db)
        with zipfile.ZipFile(out_path) as zf:
            self.assertEqual(zf.read("flash.bin"), LARGE_CONTENT)

        # Windows refuses to delete files which are still open
        self.pdx_path.unlink()
        with self.assertRaises(FileNotFoundError):
            db.auxiliary_files["flash.bin"].read()

    def test_loose_file(self) -> None:
        self.pdx_path.unlink()
        path = self.dir / "flash.bin"
        path.write_bytes(LARGE_CONTENT)

        self._check_content(loadfile.load_files(SOMERSAULT_PDX, path), str(path))
        self._check_content(loadfile.load_directory(self.dir), "flash.bin")
        path.unlink()

    def test_changed_pdx_file(self) -> None:
        db = loadfile.load_pdx_file(self.pdx_path)

        self._write_pdx(LARGE_CONTENT[::-1])
        with self.assertRaises(OdxError):
            db.auxiliary_files["flash.bin"].read()

        shutil.copy(SOMERSAULT_PDX, self.pdx_path)
        with self.assertRaises(OdxError):
            db.auxiliary_files["flash.bin"].read()

    def test_file_objects(self) -> None:
        db = Database()
        db.add_pdx_file(BytesIO(self.pdx_path.read_bytes()))
        self._check_content(db, "flash.bin")

        db = Database()
        with zipfile.ZipFile(self.pdx_path) as zf:
            db.add_pdx_file(zf)
        self._check_content(db, "flash.bin")
        self.assertIsInstance(db.auxiliary_files["jobs.py"], BytesIO)
        db.auxiliary_files["flash.bin"].close()

    def test_seek_before_start(self) -> None:
        db = loadfile.load_pdx_file(self.pdx_path)
        aux_file = db.auxiliary_files["flash.bin"]
        self.assertEqual(aux_file.read(3), LARGE_CONTENT[:3])
        with self.assertRaises(ValueError):
            aux_file.seek(-10, SEEK_CUR)
        aux_file.seek(0)
        self.assertEqual(aux_file.read(), LARGE_CONTENT)

    def test_pickle(self) -> None:
        db = pickle.loads(pickle.dumps(loadfile.load_pdx_file(self.pdx_path)))
        self.pdx_path.unlink()
        self.assertEqual(db.auxiliary_files["flash.bin"].read(), LARGE_CONTENT)

    def test_size_limit(self) -> None:
        self._write_pdx(LARGE_CONTENT[:MAX_IN_MEMORY_SIZE])
        db = loadfile.load_pdx_file(self.pdx_path)
        self.assertIsInstance(db.auxiliary_files["flash.bin"], BytesIO)


if __name__ == "__main__":
    unittest.main()
