"""Ask GitHub for the newest release of this app."""

import re
from http.client import HTTPException
from importlib.metadata import version
from urllib.request import Request, urlopen

NAME = "Wreckfest 2 ServerGUI"
VERSION = version("wf2-servergui")
PROJECT = "https://github.com/pairomaniac/wf2-servergui"
LATEST = f"{PROJECT}/releases/latest"


def newer_release() -> str | None:
    """The version of a newer release. Empty if there is none, None if GitHub does not answer."""
    try:
        # The page forwards to the newest release, whose address ends in its tag.
        with urlopen(Request(LATEST, method="HEAD"), timeout=10) as answer:
            tag = answer.url.rpartition("/")[2]
    except (OSError, HTTPException, ValueError):
        return None
    return tag.removeprefix("v") if numbers(tag) > numbers(VERSION) else ""


def numbers(text: str) -> list[int]:
    """0.1 and v0.1.0 are the same. Empty if it is not a version."""
    if not re.fullmatch(r"v?\d+(\.\d+)*", text):
        return []
    found = [int(part) for part in text.removeprefix("v").split(".")]
    while found and found[-1] == 0:
        found.pop()
    return found
