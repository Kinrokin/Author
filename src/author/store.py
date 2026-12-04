from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .integrity import sha256_text


class Store:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        for name in ("objects", "assignments", "returns", "candidates", "decisions",
                     "decision-history", "canon-reviews", "working"):
            (self.root / name).mkdir(parents=True, exist_ok=True)

    @contextmanager
    def locked(self):
        """Serialize local room writers. The OS releases this lock on process exit."""
        with (self.root / "working" / ".writer.lock").open("a+b") as lock:
            if os.name == "nt":
                import msvcrt
                # Windows byte-range locks may extend beyond the end of the file.
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
                try:
                    yield
                finally:
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(lock, fcntl.LOCK_UN)

    @staticmethod
    def _replace(path: Path, content: bytes):
        with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temp = Path(handle.name)
            try:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            except BaseException:
                handle.close()
                temp.unlink(missing_ok=True)
                raise
        try:
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)

    def put_object(self, text: str, suffix: str = ".txt") -> str:
        digest = sha256_text(text)
        path = self.root / "objects" / f"{digest}{suffix}"
        if not path.exists():
            self._replace(path, text.encode("utf-8"))
        return digest

    def _json_path(self, area: str, name: str) -> Path:
        for part in (area, name):
            if not part or part in {".", ".."} or any(c in part for c in "/\\:\x00"):
                raise ValueError("invalid record identifier")
        return self.root / area / f"{name}.json"

    def write_json(self, area: str, name: str, value: dict) -> Path:
        path = self._json_path(area, name)
        self._replace(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8"))
        return path

    def read_json(self, area: str, name: str) -> dict:
        return json.loads(self._json_path(area, name).read_bytes())

    def find_json(self, area: str, name: str) -> dict | None:
        try:
            return self.read_json(area, name)
        except FileNotFoundError:
            return None
