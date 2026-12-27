"""server_config.scnf: sections, limits and flags. Limits are from the official guide."""

import re
from collections.abc import Callable
from pathlib import Path

from .files import JsonFile, SaveRefused

FILE_NAME = "server_config.scnf"
FLAGS = (
    "leader enabled",
    "idle kicker disabled",
    "race end timer disabled",
    "event loop disabled",
    "hide default user liveries",
    "disable auto-admin",
    "cup auto rotate",
)
MAX_LENGTH = {"name": 48, "description": 512, "password": 32}
MAX_DURATION = 525600


class ServerConfig(JsonFile):
    def __init__(self, save_dir: Path) -> None:
        super().__init__(save_dir / FILE_NAME)
        self.net = section(self.data, "net server config")
        self.game = section(self.data, "game server config")

    def problems(self) -> list[str]:
        """Values the server does not accept. Missing keys are left to the server."""
        found = []

        def number(values: dict, key: str, low: int, high: int | None = None) -> None:
            value = values.get(key, low)
            if type(value) is not int:
                found.append(f"{key}: must be a whole number")
            elif value < low or (high is not None and value > high):
                limits = f"{low}-{high}" if high is not None else f"{low} or more"
                found.append(f"{key}: must be {limits}")

        def text(values: dict, key: str) -> str:
            value = values.get(key, "")
            if isinstance(value, str):
                return value
            found.append(f"{key}: must be text")
            return ""

        for key, limit in MAX_LENGTH.items():
            if len(text(self.net, key)) > limit:
                found.append(f"{key}: at most {limit} characters")
        if re.search(r"[\\/]", text(self.net, "log file name")):
            found.append("log file name: must be a file name without a folder")
        loop = text(self.game, "event loop name")
        if re.search(r"[\\/]", loop) or loop.lower().endswith(".becl"):
            found.append("event loop name: must have no folder or extension")
        text(self.game, "flags")
        number(self.net, "game port", 1, 65535)
        number(self.game, "countdown time", 30000, 500000)
        number(self.game, "voting time", 10000, 30000)
        limits = section(self.game, "auto ban report limits", required=False)
        durations = section(self.game, "server ban durations", required=False)
        for kind in ("censor", "silence", "suspend"):
            number(limits, f"{kind} report limit", 0)
            number(durations, f"{kind} duration", 1, MAX_DURATION)
        return found

    def save(self, is_running: Callable[[], bool]) -> Path:
        problems = self.problems()
        if problems:
            raise SaveRefused("\n".join(problems))
        return super().save(is_running)


def section(parent: dict, key: str, required: bool = True) -> dict:
    """A nested section is a list holding one object. Raises ValueError if it is not."""
    if key not in parent and not required:
        return {}
    value = parent.get(key)
    if isinstance(value, list) and len(value) == 1 and isinstance(value[0], dict):
        return value[0]
    raise ValueError(f"{key}: not a list holding one object")


def split_flags(text: str) -> tuple[list[str], str]:
    """Return (known flags, unknown rest). The separator is disputed, so spaces and | both work."""
    known = []
    for flag in FLAGS:
        text, count = re.subn(rf"(?<![^\s|]){re.escape(flag)}(?![^\s|])", "|", text)
        if count:
            known.append(flag)
    return known, " ".join(re.split(r"[\s|]+", text)).strip()
