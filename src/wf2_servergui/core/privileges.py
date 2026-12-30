"""server_privilege.sprv: roles and bans, by Steam ID."""

import re
import time
from pathlib import Path

from .files import JsonFile

FILE_NAME = "server_privilege.sprv"
ROLES = ("admin", "moderator", "vip")
NO_ROLE = "default"  # the server's word for it
BAN_TYPES = ("suspended", "silenced", "censored")
PERMANENT = 2**64 - 1
FIRST_STEAM_ID = 76561197960265728


class PrivilegeFile(JsonFile):
    """The roles and bans."""

    def __init__(self, save_dir: Path) -> None:
        super().__init__(
            save_dir / FILE_NAME, {"bbmeta": "sprv v0 n1", "roles": [], "bans": []}
        )

    def bind(self) -> None:
        self.roles = self._list("roles")
        self.bans = self._list("bans")

    def _list(self, key: str) -> list[dict]:
        value = self.data.setdefault(key, [])
        if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
            raise ValueError(f"{key}: not a list of objects")
        return value

    prefix = "Roles & Bans, "

    def meaning(self, data: dict) -> dict:
        """Without the numbers of entries."""
        lists = {
            key: [{k: v for k, v in entry.items() if k != "bbmeta"} for entry in data.get(key, [])]
            for key in ("roles", "bans")
        }
        return {**data, **lists}

    def outside_limits(self) -> list[str]:
        """The server does not start with a role that it does not know."""
        return [
            f"role {entry.get('role')} of {entry.get('platform id')} is not known to the server"
            for entry in self.roles
            if entry.get("role") not in (*ROLES, NO_ROLE)
        ]

    def set_role(self, steam_id: int, role: str) -> None:
        """Add a user, or change the role of one that is there."""
        for entry in self.roles:
            if entry.get("platform id") == steam_id:
                entry["role"] = role
                break
        else:
            self.roles.append({"platform id": steam_id, "role": role})
        self._tag()

    def remove_role(self, index: int) -> None:
        del self.roles[index]
        self._tag()

    def set_ban(self, steam_id: int, kind: str, minutes: int | None) -> None:
        """Ban a user, or change the ban. Without minutes it is permanent."""
        until = PERMANENT if minutes is None else int((time.time() + minutes * 60) * 1000)
        for entry in self.bans:
            if entry.get("banned id") == steam_id:
                entry.update({"unban time point": until, "ban type": kind})
                break
        else:
            self.bans.append(
                {
                    "banned id": steam_id,
                    "last moderator id": 0,
                    "unban time point": until,
                    "times banned": 1,
                    "ban type": kind,
                }
            )
        self._tag()

    def remove_ban(self, index: int) -> None:
        del self.bans[index]
        self._tag()

    def _tag(self) -> None:
        """After every change, for both lists: one without a tag makes the server hang."""
        tag(self.roles, "ssrl")
        tag(self.bans, "sban")


def tag(entries: list[dict], kind: str) -> None:
    """Only the first entry has a tag, which ends in the number of entries.

    The server hangs at start if it is missing. The version in an existing tag is kept.
    """
    old = [str(entry.pop("bbmeta")) for entry in entries if "bbmeta" in entry]
    version = re.match(rf"{kind} v\d+", old[0]) if old else None
    if entries:
        name = version.group() if version else f"{kind} v0"
        entries[0] = {"bbmeta": f"{name} n{len(entries)}", **entries[0]}


def minutes_left(until: object) -> int | None:
    """Whole minutes until a ban ends, rounded up. None if it is over or the time is not valid."""
    if type(until) is not int:
        return None
    left = -(-(until - int(time.time() * 1000)) // 60000)
    return left if left > 0 else None


def parse_steam_id(text: str) -> int:
    """Raises ValueError with a text for the user."""
    text = text.strip()
    if text.isascii() and text.isdecimal() and len(text) == 17 and int(text) > FIRST_STEAM_ID:
        return int(text)
    raise ValueError("A Steam ID has 17 digits and begins with 765611 or 765612.")
