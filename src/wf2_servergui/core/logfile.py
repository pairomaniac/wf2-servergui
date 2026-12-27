import re
from pathlib import Path

FIRST_READ = 256 * 1024


STARTING = "--- Server log started ---"  # one log holds many starts
STARTED = "Server Started"
ERROR = re.compile(r"Server Error: (?:Validation Error: )?(.+)")
# The server makes this one itself.
NO_DEFAULT_LOOP = re.compile(r"Event loop '\S*default_loop\.becl' doesn't exist")


class LogReader:
    """Reads what has been added to the server's log since the last time.

    `errors` holds what the server rejected at its last start.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.position: int | None = None
        self.errors: list[str] = []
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
        self._find_errors(text)
        return text, restarted

    def _find_errors(self, text: str) -> None:
        for line in text.splitlines():
            if line.endswith(STARTING):
                self.errors = []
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
                if error not in self.errors:
                    self.errors.append(error)
