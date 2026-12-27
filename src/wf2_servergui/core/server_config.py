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
COUNTDOWN = (30000, 500000)  # ms
VOTING = (10000, 30000)  # ms
BAN_DURATION = (1, 525600)  # min
BAN_KINDS = ("censor", "silence", "suspend")
REPORT_LIMITS = "auto ban report limits"
DURATIONS = ("server ban durations", "admin ban durations", "default ban durations")


class ServerConfig(JsonFile):
    def __init__(self, save_dir: Path) -> None:
        super().__init__(save_dir / FILE_NAME)
        self.net = section(self.data, "net server config")
        self.game = section(self.data, "game server config")
        self.bans = {
            key: section(self.game, key, required=False) for key in (REPORT_LIMITS, *DURATIONS)
        }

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
        number(self.game, "countdown time", *COUNTDOWN)
        number(self.game, "voting time", *VOTING)
        for kind in BAN_KINDS:
            number(self.bans[REPORT_LIMITS], f"{kind} report limit", 0)
            for key in DURATIONS:
                number(self.bans[key], f"{kind} duration", *BAN_DURATION)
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


def split_flags(text: str, flags: tuple[str, ...] = FLAGS) -> tuple[list[str], str]:
    """Return (known flags, unknown rest). Also reads flags separated by spaces."""
    known = []
    for flag in flags:
        text, count = re.subn(rf"(?<![^\s|]){re.escape(flag)}(?![^\s|])", "|", text)
        if count:
            known.append(flag)
    return known, " ".join(re.split(r"[\s|]+", text)).strip()


def set_flag(text: str, flag: str, on: bool, flags: tuple[str, ...] = FLAGS) -> str:
    """Add or remove one flag and leave the rest of the text alone.

    The server drops every flag when several are separated by spaces, so that is corrected.
    """
    known, rest = split_flags(text, flags)
    if on == (flag in known):
        return text
    if spaces_between_flags(text, flags):
        text = " | ".join([*known, rest] if rest else known)
    if on:
        return f"{text} | {flag}" if text.strip() else flag
    return re.sub(rf"[\s|]*(?<![^\s|]){re.escape(flag)}(?![^\s|])", "", text).lstrip(" |")


def spaces_between_flags(text: str, flags: tuple[str, ...] = FLAGS) -> bool:
    return "|" not in text and len(split_flags(text, flags)[0]) > 1
