"""Stores uploaded files on a disk shared by the API and the workers."""

import hashlib
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

_CHUNK_SIZE = 1024 * 1024


class FileTooLargeError(Exception):
    pass


@dataclass(frozen=True)
class IncomingFile:
    path: Path
    size_bytes: int
    sha256: str


class FileStorage:
    def __init__(self, root: Path) -> None:
        self._root = root
        # On the same disk as the final place, so the last step is an instant rename.
        self._incoming = root / "incoming"

    @contextmanager
    def receive(self, source: BinaryIO, max_bytes: int) -> Iterator[IncomingFile]:
        """Copy an upload to a temporary file, which is removed unless keep() moves it."""
        self._incoming.mkdir(parents=True, exist_ok=True)
        path = self._incoming / uuid.uuid4().hex
        digest = hashlib.sha256()
        size = 0
        try:
            with path.open("xb") as target:
                while chunk := source.read(_CHUNK_SIZE):
                    size += len(chunk)
                    if size > max_bytes:
                        raise FileTooLargeError
                    digest.update(chunk)
                    target.write(chunk)
            yield IncomingFile(path=path, size_bytes=size, sha256=digest.hexdigest())
        finally:
            path.unlink(missing_ok=True)

    def keep(self, incoming: IncomingFile, extension: str) -> str:
        """Move a received file to its permanent place and return its storage key."""
        name = uuid.uuid4().hex
        key = f"documents/{name[:2]}/{name}{extension}"
        target = self.path_for(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        incoming.path.rename(target)
        return key

    def delete(self, key: str) -> None:
        self.path_for(key).unlink(missing_ok=True)

    def path_for(self, key: str) -> Path:
        return self._root / key
