"""server_config.scnf: sections, limits and flags."""

import copy
import json
import re
from pathlib import Path

from .files import JsonFile, write_atomic

FILE_NAME = "server_config.scnf"
LOG_FILE = "server.log"  # when the file names none
FLAGS = (
    "leader enabled",
    "idle kicker disabled",
    "race end timer disabled",
    "event loop disabled",
    "hide default user liveries",
    "disable auto-admin",
    "cup auto rotate",
)
MAX_LENGTH = {"name": 47, "description": 511, "password": 31}  # bytes in UTF-8
COUNTDOWN = (30000, 500000)  # ms
VOTING = (10000, 30000)  # ms
BAN_DURATION = (1, 525600)  # min
REPORT_LIMIT = (0, 999)
BAN_KINDS = ("censor", "silence", "suspend")
REPORT_LIMITS = "auto ban report limits"
DURATIONS = ("server ban durations", "admin ban durations", "default ban durations")


_BANS = {"censor duration": 1440, "silence duration": 1440, "suspend duration": 525600}
# What build 385103 writes itself when there is no file, but with a log.
FIRST = {
    "net server config": [
        {
            "name": "Server",
            "description": "Welcome to my server!",
            "password": "",
            "log file name": LOG_FILE,
            "public address": "",
            "game port": 30100,
        }
    ],
    "game server config": [
        {
            "cup list": "",
            "event loop name": "default_loop",
            "countdown time": 100000,
            "voting time": 20000,
            "flags": "",
            REPORT_LIMITS: [
                {"censor report limit": 2, "silence report limit": 4, "suspend report limit": 8}
            ],
            **{key: [_BANS] for key in DURATIONS},
        }
    ],
}


def write_first(save_dir: Path) -> bool:
    """Make a missing file. Raises OSError.

    The server's own names no log, and after a reset it does not always write one.
    """
    path = save_dir / FILE_NAME
    if path.exists():
        return False
    write_atomic(path, json.dumps(FIRST, indent=4).encode())
    return True


class ServerConfig(JsonFile):
    """The server's settings: `net` and `game` are its two sections."""

    def __init__(self, save_dir: Path) -> None:
        super().__init__(save_dir / FILE_NAME)

    def bind(self) -> None:
        self.net = section(self.data, "net server config")
        self.game = section(self.data, "game server config")
        self.bans = {
            key: section(self.game, key, required=False) for key in (REPORT_LIMITS, *DURATIONS)
        }

    prefix = "Server settings, "

    def meaning(self, data: dict) -> dict:
        data = copy.deepcopy(data)
        game, net = section(data, "game server config"), section(data, "net server config")
        if isinstance(text := game.get("flags"), str):
            game["flags"] = flags_meaning(text)
        net.setdefault("public address", "")
        return data

    def errors(self) -> list[str]:
        return self._check()[0]

    def outside_limits(self) -> list[str]:
        return self._check()[1]

    def _check(self) -> tuple[list[str], list[str]]:
        """(errors, values outside the limits). Missing keys are left to the server."""
        found: list[str] = []
        outside: list[str] = []

        def number(values: dict, key: str, low: int, high: int) -> None:
            value = values.get(key, low)
            if type(value) is not int:
                found.append(f"{key}: must be a whole number")
            elif not low <= value <= high:
                fixed = key == "game port" or value < 0
                (found if fixed else outside).append(f"{key}: must be {low}-{high}")

        def text(values: dict, key: str) -> str:
            value = values.get(key, "")
            if isinstance(value, str):
                return value
            found.append(f"{key}: must be text")
            return ""

        for key, limit in MAX_LENGTH.items():
            if len(text(self.net, key).encode("utf-8", "replace")) > limit:
                outside.append(f"{key}: at most {limit} characters, and ä counts as two")
        if re.search(r"[\\/]", text(self.net, "log file name")):
            found.append("log file name: must be a file name without a folder")
        loop = text(self.game, "event loop name")
        if re.search(r"[\\/]", loop) or loop.lower().endswith(".becl"):
            found.append("event loop name: must have no folder or extension")
        text(self.game, "flags")
        address = text(self.net, "public address")
        port = re.fullmatch(r"\S+:(\d{1,5})", address)
        if address and not (port and 1 <= int(port[1]) <= 65535):
            outside.append("public address: must be host:port, like name.example.com:12345")
        number(self.net, "game port", 1, 65535)
        number(self.game, "countdown time", *COUNTDOWN)
        number(self.game, "voting time", *VOTING)
        for kind in BAN_KINDS:
            number(self.bans[REPORT_LIMITS], f"{kind} report limit", *REPORT_LIMIT)
            for key in DURATIONS:
                number(self.bans[key], f"{kind} duration", *BAN_DURATION)
        return found, outside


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


def flags_meaning(text: str, flags: tuple[str, ...] = FLAGS) -> tuple:
    """Their order does not count, but the server drops those that only spaces separate."""
    known, rest = split_flags(text, flags)
    return tuple(known), rest, spaces_between_flags(text, flags)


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
