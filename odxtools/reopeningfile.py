# SPDX-License-Identifier: MIT
import os
from collections.abc import Iterator
from contextlib import contextmanager
from io import DEFAULT_BUFFER_SIZE, SEEK_SET, BufferedReader, FileIO, RawIOBase
from pathlib import Path
from typing import IO, Any, Union
from zipfile import ZipFile


class _ReopeningRawFile(RawIOBase):
    """Read-only file which is only open during the operations on it"""

    def __init__(self, file_name: Union[str, "os.PathLike[Any]"]) -> None:
        super().__init__()
        self.name = os.fspath(file_name)
        self._path = Path(file_name).absolute()
        self._pos = 0

        # raise an exception now if the file cannot be opened
        with self._open():
            pass

    @contextmanager
    def _open(self) -> Iterator[FileIO]:
        with FileIO(self._path) as f:
            f.seek(self._pos)
            yield f
            self._pos = f.tell()

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def readinto(self, buffer: Any) -> int:
        with self._open() as f:
            return f.readinto(buffer)

    def readall(self) -> bytes:
        with self._open() as f:
            return f.readall()

    def seek(self, offset: int, whence: int = SEEK_SET) -> int:
        with self._open() as f:
            return f.seek(offset, whence)

    def tell(self) -> int:
        return self._pos


def open_on_demand(file_name: Union[str, "os.PathLike[Any]"],
                   buffer_size: int = DEFAULT_BUFFER_SIZE) -> IO[bytes]:
    """Open a file for reading, but close it after each operation

    The file must not be moved or changed as long as it is used.
    """
    return BufferedReader(_ReopeningRawFile(file_name), buffer_size)


def open_zip_on_demand(file_name: Union[str, "os.PathLike[Any]"]) -> ZipFile:
    """Open a ZIP archive for reading, but close the file after each operation

    The file must not be moved or changed as long as it is used.
    """
    # this buffer is shared by all files in the archive
    return ZipFile(open_on_demand(file_name, buffer_size=64 * 1024))
