"""What a build of the server has, to see what an update adds, removes or changes.

check_server.py compares the installed server with server_snapshot.json. The file has names, ids,
the console's help and the default settings. Of the texts in the server's program it has only
short hashes: enough to tell which ones are new.
"""

import base64
import difflib
import hashlib
import re
import shutil
import subprocess
from pathlib import Path

from wf2_servergui.core import events
from wf2_servergui.core.process import EXECUTABLE
from wf2_servergui.core.tracks import ai_sets, car_names, damage_types, read_tracks, weathers

FILE = Path(__file__).with_name("server_snapshot.json")
HEADER = "telemetry/TelemetryDataFormatPino.h"
GUIDE = "SERVER_CONFIG_GUIDE.pdf"  # comes with the game, not with the server
HASH = 3  # bytes. One new text in 1600 is missed.
MOST = 60  # lines of one kind
# In the order of the report: the key in the file and what one entry is called.
KINDS = {
    "tracks": "track", "cars": "car", "weathers": "weather", "bot cars": "bot car set",
    "damage": "damage type", "roles": "role", "commands": "console command",
    "config": "setting", "event": "setting of a race", "cup": "setting of a cup",
    "files": "file",
}  # fmt: skip


def words(program: bytes) -> set[str]:
    """Texts that can be a setting, a flag or a command."""
    found = re.findall(rb"(?<![\x20-\x7e])[a-z][a-z0-9 ()%/_.:'-]{3,80}(?![\x20-\x7e])", program)
    return {text.decode() for text in found}


def short(text: str) -> bytes:
    return hashlib.sha256(text.encode()).digest()[:HASH]


def from_files(folder: Path, guide: Path | None) -> dict:
    """What can be read without starting the server."""
    tracks, _ = read_tracks(folder)
    by_track = {track.id: weathers(folder, track) for track in tracks}
    known = {ident: name for each in by_track.values() for ident, name in each.items()}
    return {
        "tracks": {
            track.id: f"{track.venue}: {track.layout}. Race types: {', '.join(track.modes)}. "
                      f"Weathers: {', '.join(sorted(by_track[track.id])) or 'none'}"
            for track in tracks
        },
        "cars": car_names(folder),
        "weathers": known,
        "bot cars": {**ai_sets(folder), **events.shipped_ai_sets(folder)},
        "damage": damage_types(folder),
        "files": {
            "telemetry header": digest(folder / HEADER),
            "Bugbear's server guide": digest(guide) if guide else "",
        },
        "words": base64.b64encode(
            b"".join(sorted({short(word) for word in words((folder / EXECUTABLE).read_bytes())}))
        ).decode(),
    }


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16] if path.is_file() else ""


def flat(data: object, path: str = "") -> dict[str, str]:
    """{"a": [{"b": 1}]} becomes {"a > b": "1"}. Of a list only the first entry counts."""
    if isinstance(data, list) and data and isinstance(data[0], dict):
        data = data[0]
    if isinstance(data, dict):
        found = {}
        for key, value in data.items():
            if key != "bbmeta":
                found |= flat(value, f"{path} > {key}" if path else key)
        return found
    return {path: str(data)}


def compare(old: dict, new: dict, program: bytes) -> list[str]:
    """Lines for the report. A kind that one of them lacks was not read, and is left out."""
    lines = []
    for kind, noun in KINDS.items():
        if kind not in old or kind not in new:
            continue
        was, now = old[kind], new[kind]
        part = [f"new {noun}: {key}{about(now[key])}" for key in now if key not in was]
        part += [f"{noun} is gone: {key}{about(was[key])}" for key in was if key not in now]
        if kind == "files":  # a hash says nothing
            part += [f"changed: {key}" for key in now if now[key] != was.get(key) and now[key]]
        else:
            part += [f"{noun} {key}: was {was[key] or 'empty'}, now {now[key] or 'empty'}"
                     for key in now if key in was and was[key] != now[key]]
        lines += cut(part)
    raw = base64.b64decode(old["words"])
    known = {raw[at : at + HASH] for at in range(0, len(raw), HASH)}
    texts = sorted(word for word in words(program) if short(word) not in known)
    if texts:
        lines.append(f"{len(texts)} new texts in the server's program. Look for settings, flags "
                     "and commands among them:")
        lines += [f"    {text}" for text in texts]
    return lines


def about(value: str) -> str:
    return f" ({value})" if value else ""


def cut(lines: list[str]) -> list[str]:
    more = len(lines) - MOST
    return [*lines[:MOST], f"... and {more} more like these"] if more > 0 else lines


def guide_changes(old: Path, new: Path | None) -> list[str]:
    """The lines of the guide that differ. It needs pdftotext and a copy of the old guide."""
    if not new or not new.is_file() or not old.is_file() or old.read_bytes() == new.read_bytes():
        return []
    if not (program := shutil.which("pdftotext")):
        return [f"Bugbear's guide has changed. Compare {new} with {old}."]
    texts = [
        subprocess.run([program, "-layout", path, "-"], capture_output=True, check=True)
        .stdout.decode("utf-8", "replace").splitlines()
        for path in (old, new)
    ]
    changed = [
        f"    {line[0]} {' '.join(line[1:].split())}"
        for line in difflib.unified_diff(*texts, lineterm="", n=0)
        if line[0] in "+-" and line[:3] not in ("+++", "---") and line[1:].strip()
    ]
    return ["Bugbear's guide has changed (- old, + new):", *cut(changed)]
