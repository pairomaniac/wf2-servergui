"""The backups of the server's files: list them and put one back."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .events import BINARY
from .files import BACKUP, BACKUPS, STAMP, SaveRefused, back_up, write_atomic

COUNTED = {"events": "race", "cups": "cup", "roles": "role", "bans": "ban"}


@dataclass(frozen=True)
class Backup:
    """An older version of a file, and when a newer one took its place."""

    path: Path
    name: str  # of the file that it is a backup of
    replaced: datetime

    @property
    def target(self) -> Path:
        return self.path.parent.parent / self.name


def gather(save_dir: Path) -> None:
    """Move the ones that older versions of the app left beside the files to their folder."""
    folder = save_dir / BACKUPS
    try:
        for path in list(save_dir.iterdir()):
            if BACKUP.fullmatch(path.name) and path.is_file():
                folder.mkdir(exist_ok=True)
                if not (folder / path.name).exists():
                    path.rename(folder / path.name)
    except OSError:  # they do no harm where they are, and the next start tries again
        pass


def find(save_dir: Path) -> dict[str, list[Backup]]:
    """By file name, the newest first. Raises OSError."""
    found: dict[str, list[Backup]] = {}
    folder = save_dir / BACKUPS
    for path in sorted(folder.iterdir(), reverse=True) if folder.is_dir() else ():
        match = BACKUP.fullmatch(path.name)
        if not match:
            continue
        try:
            replaced = datetime.strptime(match[2], STAMP)
        except ValueError:
            continue
        found.setdefault(match[1], []).append(Backup(path, match[1], replaced))
    return dict(sorted(found.items(), key=lambda entry: entry[0].lower()))


def contents(backup: Backup) -> str:
    """What is in it, to tell them apart. Never the password."""
    try:
        raw = backup.path.read_bytes()
        same = backup.target.is_file() and backup.target.read_bytes() == raw
        text = _describe(raw)
    except (OSError, ValueError):
        return "Cannot be read"
    return f"{text}, same as now" if same else text


def restore(backup: Backup, is_running: Callable[[], bool]) -> None:
    """Put it back. The file that is there now becomes a backup. Raises SaveRefused or OSError."""
    if is_running():
        raise SaveRefused("The server is running. Stop it first.")
    raw = backup.path.read_bytes()  # first: a new backup can push this one out
    try:
        _describe(raw)
    except ValueError as error:
        raise SaveRefused(f"{backup.path.name} cannot be read: {error}") from error
    if backup.target.exists():
        back_up(backup.target)
    write_atomic(backup.target, raw)


def _describe(raw: bytes) -> str:
    """Raises ValueError if it is not one of the server's files."""
    if raw.startswith(BINARY):
        return "The server's own format"
    data = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    counts = [
        f"{len(data[key])} {word}{'' if len(data[key]) == 1 else 's'}"
        for key, word in COUNTED.items()
        if isinstance(data.get(key), list)
    ]
    if counts:
        return ", ".join(counts)
    net = data.get("net server config")
    name = net[0].get("name") if isinstance(net, list) and net and isinstance(net[0], dict) else ""
    return f"Server name: {name}" if name else "Settings"
