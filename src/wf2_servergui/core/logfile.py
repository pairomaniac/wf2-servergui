from pathlib import Path

FIRST_READ = 256 * 1024


class LogReader:
    """Reads what has been added to the server's log since the last time."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.position: int | None = None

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
        return data.decode("utf-8", "replace").replace("\r\n", "\n"), restarted
