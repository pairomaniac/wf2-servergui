"""Load and save the server's JSON files without losing anything."""

import copy
import json
import os
import re
import shutil
import tempfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

BOM = b"\xef\xbb\xbf"


class SaveRefused(Exception):
    """Nothing was written."""


def write_atomic(path: Path, raw: bytes) -> None:
    """Write a temp file in the same folder, then swap it in. Keeps the old file's permissions."""
    handle, temp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(raw)
            file.flush()
            os.fsync(file.fileno())
        if path.exists():
            shutil.copymode(path, temp)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


class JsonFile:
    """Edit `data` in place, then save. Unknown keys and key order stay as they were."""

    def __init__(self, path: Path) -> None:
        """Raises OSError, or ValueError if the file is not a JSON object in UTF-8."""
        self.path = path.resolve()
        self._raw = self.path.read_bytes()
        self.data = json.loads(self._raw.decode("utf-8-sig"))
        if not isinstance(self.data, dict):
            raise ValueError("not a JSON object")
        self._loaded = copy.deepcopy(self.data)

    @property
    def changed(self) -> bool:
        return self.data != self._loaded

    def _encode(self) -> bytes:
        """Follow the loaded file's indent, line endings, BOM and final newline."""
        body = self._raw.removeprefix(BOM)
        indent = re.match(rb"\s*\{\r?\n([ \t]+)", body)
        text = json.dumps(
            self.data,
            ensure_ascii=False,
            allow_nan=False,
            indent=indent.group(1).decode() if indent else None,
        )
        if body.endswith(b"\n"):
            text += "\n"
        if b"\r\n" in body:
            text = text.replace("\n", "\r\n")
        return (BOM if self._raw.startswith(BOM) else b"") + text.encode("utf-8")

    def save(self, is_running: Callable[[], bool]) -> Path:
        """Back up the old file, write the new one and return the backup's path.

        Raises SaveRefused if the server runs or the file has changed since it was loaded.
        """
        raw = self._encode()
        if is_running():
            raise SaveRefused("The server is running and would overwrite the file on shutdown.")
        if not self.path.exists() or self.path.read_bytes() != self._raw:
            raise SaveRefused("The file has changed on disk since it was loaded.")
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        backup = self.path.with_name(f"{self.path.name}.{stamp}.bak")
        shutil.copy2(self.path, backup)
        write_atomic(self.path, raw)
        self._raw = raw
        self._loaded = copy.deepcopy(self.data)
        return backup
