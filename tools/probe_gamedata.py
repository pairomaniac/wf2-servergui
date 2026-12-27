"""Read-only probe for Wreckfest 2 track names. Windows and Linux.

    python probe_gamedata.py [--server DIR] [--game DIR]

Finds the installs through Steam unless told where they are. Changes nothing.
"""

import argparse
import re
import struct
import sys
from pathlib import Path

from wf2_servergui.core.steam import GAME_APP, SERVER_APP, find_install

APPS = {"server": SERVER_APP, "game": GAME_APP}
HEADER = 20
MAX_UNPACKED = 64 * 1024 * 1024


def lz4_block(data):
    """Decode one raw LZ4 block. Raises ValueError on damaged input."""
    out = bytearray()
    end = len(data)
    pos = 0

    def full_length(nibble):
        nonlocal pos
        total = nibble
        while nibble == 15:
            extra = data[pos]
            pos += 1
            total += extra
            if extra < 255:
                break
        return total

    try:
        while True:
            token = data[pos]
            pos += 1
            count = full_length(token >> 4)
            if pos + count > end:
                raise ValueError("literals run past the end")
            out += data[pos : pos + count]
            pos += count
            if pos == end:
                return bytes(out)
            distance = int.from_bytes(data[pos : pos + 2], "little")
            pos += 2
            count = full_length(token & 15) + 4
            if not 0 < distance <= len(out):
                raise ValueError("bad match distance")
            if len(out) + count > MAX_UNPACKED:
                raise ValueError("unpacked data too large")
            # A match may overlap its own output, which repeats the last `distance` bytes.
            pattern = bytes(out[-distance:])
            out += (pattern * (count // distance + 1))[:count]
    except IndexError as error:
        raise ValueError("data ends too early") from error


def unpack(path):
    """Return the decoded payload of a game property file. Raises ValueError if it is not one."""
    raw = path.read_bytes()
    if len(raw) <= HEADER:
        raise ValueError("too short")
    size = struct.unpack_from("<I", raw, 12)[0]
    payload = raw[HEADER : HEADER + size]
    if not payload or len(payload) != size:
        raise ValueError("payload length does not match")
    return lz4_block(payload)


def localised(data, key):
    """Return the first text stored after `key`: key, uint32 length, UTF-8 text."""
    for match in re.finditer(re.escape(key.encode()) + rb"_\d+(?:_\d+)?", data):
        # A text of 48-57 bytes has a length byte that looks like a digit, so also try one back.
        for start in (match.end(), match.end() - 1):
            if start + 4 > len(data):
                continue
            length = struct.unpack_from("<I", data, start)[0]
            chunk = data[start + 4 : start + 4 + length]
            if not 0 < length <= 500 or len(chunk) != length:
                continue
            try:
                text = chunk.decode("utf-8").rstrip("\0").strip()
            except UnicodeDecodeError:
                continue
            if text and text.isprintable():
                return text
    return None


def read_text(path, key, problems):
    try:
        return localised(unpack(path), key)
    except (OSError, ValueError) as error:
        problems.append(f"{path.name}: {error}")
        return None


def track_names(install):
    """Return ({track id: display name or None}, problems). None means: show the id instead."""
    names, problems, venues = {}, [], {}
    for event in sorted((install / "data/property/event").glob("*/*.evse")):
        if event.stem == "menutrack":
            continue
        folder = event.parent
        if folder not in venues:
            venue_file = folder / f"{folder.name}.envi"
            venues[folder] = read_text(venue_file, "ENVIRONMENT_TITLE", problems)
        layout = read_text(event, "EVENT_TITLE", problems)
        names[event.stem] = " - ".join(part for part in (venues[folder], layout) if part) or None
    return names, problems


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--server", type=Path)
    parser.add_argument("--game", type=Path)
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    for label in ("server", "game"):
        install = getattr(args, label) or find_install(APPS[label])
        print(f"== {label}: {install or 'not found'}")
        if not install:
            continue
        names, problems = track_names(install)
        named = sum(name is not None for name in names.values())
        print(f"  Tracks: {len(names)}, with a name: {named}")
        for track, name in names.items():
            print(f"    {track:18} {name or '(no name, show the id)'}")
        for problem in problems[:10]:
            print(f"  Problem: {problem}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
