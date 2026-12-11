"""Private, temporary file storage for a single Streamlit session."""
from __future__ import annotations

import hashlib
import re
import tempfile
from pathlib import Path


class SessionUploads:
    """Store uploads outside the shared corpus, removing them when the session ends."""

    def __init__(self) -> None:
        # TemporaryDirectory creates a mode-0700 directory and cleans up on finalization.
        self._temporary = tempfile.TemporaryDirectory(prefix="rca-session-")
        self.directory = self._temporary.name
        self._paths: list[str] = []
        self._seen: dict[tuple[str, str], str] = {}

    def save(self, filename: str, data: bytes) -> tuple[str, bool]:
        basename = filename.replace("\\", "/").rsplit("/", 1)[-1]
        basename = re.sub(r"[^A-Za-z0-9._-]", "_", basename).strip(".") or "upload.log"
        digest = hashlib.sha256(data).hexdigest()
        key = (basename, digest)
        if key in self._seen:
            return self._seen[key], False
        # The digest distinguishes uploads with the same name, without trusting a path.
        path = Path(self.directory) / f"{digest}_{basename}"
        path.write_bytes(data)
        path.chmod(0o600)
        self._seen[key] = str(path)
        self._paths.append(str(path))
        return str(path), True

    def paths(self) -> list[str]:
        return list(self._paths)

    def close(self) -> None:
        self._temporary.cleanup()
