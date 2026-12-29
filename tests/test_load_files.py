# SPDX-License-Identifier: MIT
import os
import pickle
import random
import shutil
import tempfile
import unittest
import zipfile
import zlib
from io import SEEK_CUR, SEEK_END, BytesIO
from pathlib import Path

from odxtools import loadfile
from odxtools.database import Database
from odxtools.writepdxfile import write_pdx_file

SOMERSAULT_PDX = "./examples/somersault.pdx"
# does not fit into the read buffer, even if it is compressed
CONTENT = random.Random(0).randbytes(200_000)


class TestLoadFiles(unittest.TestCase):
    """Loaded files are only open while data is read from them"""

    def setUp(self) -> None:
        tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(tmp_dir.cleanup)
        self.dir = Path(tmp_dir.name)
        self.pdx_path = self.dir / "somersault.pdx"
        self._write_pdx(CONTENT)
        self.loose_path = self.dir / "loose.bin"
        self.loose_path.write_bytes(CONTENT)

    def _write_pdx(self, content: bytes) -> None:
        shutil.copy(SOMERSAULT_PDX, self.pdx_path)
        with zipfile.ZipFile(self.pdx_path, "a", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("flash.bin", content)

    def _check_aux_file(self, db: Database, name: str, path: Path) -> None:
        aux_file = db.auxiliary_files[name]
        for _ in range(2):
            self.assertEqual(aux_file.read(), CONTENT)
            self.assertEqual(aux_file.read(), b"")
            aux_file.seek(0)
        self.assertEqual(aux_file.read(3), CONTENT[:3])

        # Windows refuses to delete files which are still open. On
        # other systems, reading them would still work.
        path.unlink()
        with self.assertRaises(FileNotFoundError):
            aux_file.read()

    def test_load_pdx_file(self) -> None:
        self._check_aux_file(loadfile.load_pdx_file(self.pdx_path), "flash.bin", self.pdx_path)

    def test_load_files(self) -> None:
        db = loadfile.load_files(self.pdx_path, self.loose_path)
        self._check_aux_file(db, "flash.bin", self.pdx_path)
        self._check_aux_file(db, str(self.loose_path), self.loose_path)

    def test_load_directory(self) -> None:
        db = loadfile.load_directory(self.dir)
        self._check_aux_file(db, "flash.bin", self.pdx_path)
        self._check_aux_file(db, "loose.bin", self.loose_path)

    def test_relative_paths(self) -> None:
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.dir)
        db = loadfile.load_files("somersault.pdx", "loose.bin")
        os.chdir(self.dir.parent)

        self.assertEqual(db.auxiliary_files["flash.bin"].read(), CONTENT)
        self.assertEqual(db.auxiliary_files["loose.bin"].read(), CONTENT)

    def test_missing_file(self) -> None:
        with self.assertRaises(FileNotFoundError):
            Database().add_auxiliary_file(self.dir / "missing.bin")

    def test_partial_reads(self) -> None:
        db = loadfile.load_files(self.pdx_path, self.loose_path)
        files = [db.auxiliary_files["flash.bin"], db.auxiliary_files[str(self.loose_path)]]
        code = db.auxiliary_files["jobs.py"].read()

        for pos in range(0, len(CONTENT), 70_000):
            for aux_file in files:
                self.assertEqual(aux_file.read(70_000), CONTENT[pos:pos + 70_000])
            db.auxiliary_files["jobs.py"].seek(pos // 10_000)
            self.assertEqual(db.auxiliary_files["jobs.py"].read(), code[pos // 10_000:])
        for aux_file in files:
            self.assertEqual(aux_file.read(), b"")
            aux_file.seek(-150_000, SEEK_END)
            self.assertEqual(aux_file.read(3), CONTENT[50_000:50_003])
            aux_file.seek(100_000, SEEK_CUR)
            self.assertEqual(aux_file.read(), CONTENT[150_003:])

    def test_not_a_pdx_file(self) -> None:
        # zipfile looks for data in front of the start of these files
        for content in (b"", b"not a PDX file"):
            self.pdx_path.write_bytes(content)
            with self.assertRaises(zipfile.BadZipFile):
                loadfile.load_pdx_file(self.pdx_path)

    def test_replaced_pdx_file(self) -> None:
        db = loadfile.load_pdx_file(self.pdx_path)
        self._write_pdx(CONTENT[::-1])
        with self.assertRaises((zipfile.BadZipFile, zlib.error)):
            db.auxiliary_files["flash.bin"].read()

    def test_file_objects(self) -> None:
        db = Database()
        db.add_pdx_file(BytesIO(self.pdx_path.read_bytes()))
        self.assertEqual(db.auxiliary_files["flash.bin"].read(), CONTENT)

        db = Database()
        with zipfile.ZipFile(self.pdx_path) as zf:
            db.add_pdx_file(zf)
            self.assertEqual(db.auxiliary_files["flash.bin"].read(), CONTENT)

    def test_write_pdx_file(self) -> None:
        out_path = self.dir / "out.pdx"
        write_pdx_file(str(out_path), loadfile.load_pdx_file(self.pdx_path))
        with zipfile.ZipFile(out_path) as zf:
            self.assertEqual(zf.read("flash.bin"), CONTENT)

    def test_pickle(self) -> None:
        db = pickle.loads(pickle.dumps(loadfile.load_pdx_file(self.pdx_path)))
        self.pdx_path.unlink()
        self.assertEqual(db.auxiliary_files["flash.bin"].read(), CONTENT)


if __name__ == "__main__":
    unittest.main()
