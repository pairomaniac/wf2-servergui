"""Follows the server's log, and puts a large one aside."""

import re
from collections import Counter
from datetime import date
from pathlib import Path

FIRST_READ = 256 * 1024
MAX_SIZE = 10 * 1024 * 1024  # a larger log is put aside at the next start
KEPT = 5  # old logs

STARTING = "--- Server log started ---"  # one log holds many starts
STARTED = "Server Started"
LEVEL = re.compile(r"Level loaded: (.+) \(\w+\)$")
WEATHER = re.compile(r"Weather changed to (.+) \(\S+\)$")
# Only online servers log these, at their start. The first is missing if the server found itself
# not reachable. The time at the start of the line tells them from chat messages.
REACHABLE = re.compile(r"[\d-]+ [\d:.]+: Server (?:(is reachable)|address set to:)")
ERROR = re.compile(r"Server Error: (?:Validation Error: )?(.+)")
# The server makes this one itself.
NO_DEFAULT_LOOP = re.compile(r"Event loop '\S*default_loop\.becl' doesn't exist")
NOT_IN_PROTON = "(hr=0x80070078)"  # Windows' code for a function that is not implemented


def summary(errors: list[str]) -> str:
    """One line: the first error, with the number of races that have it, and how many others."""
    kinds = Counter(re.sub(r" for race \d+: .*", "", error) for error in errors)
    if not kinds:
        return ""
    first, count = next(iter(kinds.items()))
    text = errors[0] if count == 1 else f"{first} ({count} races)"
    return text + (f", and {len(kinds) - 1} more in the Log tab" if len(kinds) > 1 else "")


def put_aside(path: Path, today: date) -> Path | None:
    """Rename a large log and delete the oldest of those renamed before. Returns the new path.

    Only while the server is stopped: it keeps the file open. Raises OSError.
    """
    if not path.is_file() or path.stat().st_size <= MAX_SIZE:
        return None
    number = 1
    while (new := _old_log(path, today, number)).exists():
        number += 1
    path.rename(new)
    name = re.compile(
        rf"{re.escape(path.stem)}-(\d{{4}}-\d\d-\d\d)(?:_(\d+))?{re.escape(path.suffix)}"
    )
    old = [
        (match[1], int(match[2] or 1), file)
        for file in path.parent.iterdir()
        if (match := name.fullmatch(file.name)) and file.is_file()
    ]
    for *_, file in sorted(old)[:-KEPT]:
        file.unlink()
    return new


def _old_log(path: Path, today: date, number: int) -> Path:
    extra = f"_{number}" if number > 1 else ""
    return path.with_name(f"{path.stem}-{today.isoformat()}{extra}{path.suffix}")


class LogReader:
    """Reads what has been added to the server's log since the last time.

    `errors` holds what the server rejected at its last start, `track` and `weather` the names of
    the current ones, as far as the log tells. `reachable` is what the server found out about
    being reached from the internet, or None.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.position: int | None = None
        self.errors: list[str] = []
        self.track = self.weather = ""
        self.reachable: bool | None = None
        self._starting = False

    def read(self) -> tuple[str, bool]:
        """Return (new whole lines, whether the log began again). Raises OSError."""
        with self.path.open("rb") as file:
            size = file.seek(0, 2)
            restarted = self.position is not None and size < self.position
            first = self.position is None or restarted
            if first:
                self.position = max(0, size - FIRST_READ)
            file.seek(self.position)
            data = file.read()
        if first and self.position:  # the read began in the middle of a line
            start = data.find(b"\n") + 1
            self.position += start
            data = data[start:]
        data = data[: data.rfind(b"\n") + 1]
        self.position += len(data)
        text = data.decode("utf-8", "replace").replace("\r\n", "\n")
        self._follow(text)
        return text, restarted

    def _follow(self, text: str) -> None:
        """Remember what the lines tell. A new start forgets what was before it."""
        for line in text.splitlines():
            if match := LEVEL.search(line):
                self.track = match[1]
            elif match := WEATHER.search(line):
                self.weather = match[1]
            elif self._starting and (match := REACHABLE.match(line)):
                self.reachable = bool(self.reachable or match[1])
            if line.endswith(STARTING):
                self.errors = []
                self.track = self.weather = ""
                self.reachable = None
                self._starting = True
            elif line.endswith(STARTED):
                self._starting = False
            elif self._starting and (match := ERROR.search(line)):
                if NO_DEFAULT_LOOP.search(line):
                    continue
                # The server counts races from 0.
                error = re.sub(
                    r"\bfor event (\d+)", lambda m: f"for race {int(m[1]) + 1}", match[1]
                )
                if error.endswith(NOT_IN_PROTON):
                    error += ". Proton lacks this function. The server can start without it."
                if error not in self.errors:
                    self.errors.append(error)
