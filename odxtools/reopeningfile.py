# SPDX-License-Identifier: MIT
import os
from collections.abc import Callable
from io import SEEK_CUR, SEEK_SET, BufferedReader, BytesIO, RawIOBase
from pathlib import Path
from typing import IO, Any, Union
from zipfile import ZipFile

from .exceptions import OdxError

# files which are larger than this are not kept in memory
MAX_IN_MEMORY_SIZE = 1024 * 1024


class _ReopeningRawFile(RawIOBase):
    """Read-only file which only keeps its source open while it is being read

    The source is opened by the first read operation. It is closed
    when the end of the file is reached or when the position is changed.
    """

    def __init__(self, open_source: Callable[[], IO[bytes]]) -> None:
        super().__init__()
        self._open_source = open_source
        self._source: IO[bytes] | None = None
        self._pos = 0

    def _get_source(self) -> IO[bytes]:
        if self.closed:
            raise ValueError("I/O operation on closed file")
        if self._source is None:
            self._source = self._open_source()
            if self._pos:
                self._source.seek(self._pos)
        return self._source

    def _release_source(self) -> None:
        if self._source is not None:
            self._source.close()
            self._source = None

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._pos

    def readinto(self, buffer: Any) -> int:
        try:
            data = self._get_source().read(len(buffer))
        except Exception:
            self._release_source()
            raise
        buffer[:len(data)] = data
        self._pos += len(data)
        if not data:
            self._release_source()
        return len(data)

    def readall(self) -> bytes:
        try:
            data = self._get_source().read()
        finally:
            self._release_source()
        self._pos += len(data)
        return data

    def seek(self, offset: int, whence: int = SEEK_SET) -> int:
        try:
            if whence == SEEK_SET:
                pos = offset
            elif whence == SEEK_CUR:
                pos = self._pos + offset
            else:
                pos = self._get_source().seek(offset, whence)
        finally:
            self._release_source()
        if pos < 0:
            raise ValueError(f"negative seek position {pos}")
        self._pos = pos
        return pos

    def close(self) -> None:
        self._release_source()
        super().close()


def open_file(file_name: Union[str, "os.PathLike[Any]"]) -> IO[bytes]:
    """Return the content of a file without keeping that file open"""
    path = Path(file_name).absolute()
    if path.stat().st_size <= MAX_IN_MEMORY_SIZE:
        return BytesIO(path.read_bytes())

    return BufferedReader(_ReopeningRawFile(lambda: open(path, "rb")))


def open_zip_member(zip_path: Path | None, pdx_zip: ZipFile, member_name: str) -> IO[bytes]:
    """Return the content of an archive member without keeping the archive open

    `pdx_zip` is the already opened archive located at `zip_path`. If
    the path is not known, large members are read from `pdx_zip`.
    """
    zip_info = pdx_zip.getinfo(member_name)
    if zip_info.file_size <= MAX_IN_MEMORY_SIZE:
        return BytesIO(pdx_zip.read(member_name))

    if zip_path is None:
        return pdx_zip.open(member_name)

    expected = (zip_info.CRC, zip_info.file_size)
    zip_path = zip_path.absolute()

    def open_member() -> IO[bytes]:
        # the underlying file stays open until the returned object is closed
        with ZipFile(zip_path) as zf:
            info = zf.NameToInfo.get(member_name)
            if info is None or (info.CRC, info.file_size) != expected:
                raise OdxError(f"'{member_name}' has changed in '{zip_path}' since it was loaded")
            return zf.open(info)

    return BufferedReader(_ReopeningRawFile(open_member))
