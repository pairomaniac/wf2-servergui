"""Read-only probe for Wreckfest 2 track names and possible thumbnails. Windows and Linux.

    python probe_gamedata.py [--server DIR] [--game DIR]

Finds the installs through Steam unless told where they are. Changes nothing.
Standard library only.
"""

import argparse
import os
import re
import struct
import sys
from collections import Counter
from pathlib import Path

APPS = {"server": "3519390", "game": "1203190"}
HEADER = 20
MAX_UNPACKED = 64 * 1024 * 1024
ASSET_PATH = re.compile(rb"data/[A-Za-z0-9_\-./]+\.[A-Za-z0-9]{2,5}")
IMAGE_HINT = re.compile(r"thumb|preview|loading|minimap|track_?map|screenshot", re.I)
IMAGE_MAGIC = {b"\x89PNG": "png", b"\xff\xd8\xff": "jpeg", b"DDS ": "dds", b"RIFF": "webp?"}


def steam_roots():
    if sys.platform == "win32":
        import winreg

        roots = []
        for hive, key, value in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
        ):
            try:
                with winreg.OpenKey(hive, key) as handle:
                    roots.append(Path(winreg.QueryValueEx(handle, value)[0]))
            except OSError:
                pass
        return roots
    home = Path.home()
    return [
        home / ".local/share/Steam",
        home / ".steam/steam",
        home / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
        home / "snap/steam/common/.local/share/Steam",
    ]


def steam_libraries():
    found = {}
    for root in steam_roots():
        candidates = [root]
        try:
            text = (root / "steamapps/libraryfolders.vdf").read_text("utf-8", "replace")
        except OSError:
            continue
        for raw in re.findall(r'"path"\s+"([^"]+)"', text):
            candidates.append(Path(raw.replace("\\\\", "\\")))
        for path in candidates:
            if (path / "steamapps").is_dir():
                found[os.path.realpath(path)] = path
    return list(found.values())


def find_install(app_id):
    for library in steam_libraries():
        manifest = library / "steamapps" / f"appmanifest_{app_id}.acf"
        try:
            text = manifest.read_text("utf-8", "replace")
        except OSError:
            continue
        match = re.search(r'"installdir"\s+"([^"]+)"', text)
        if match:
            folder = library / "steamapps/common" / match.group(1)
            if folder.is_dir():
                return folder
    return None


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


def describe(path):
    with path.open("rb") as handle:
        head = handle.read(16)
    kind = next((name for magic, name in IMAGE_MAGIC.items() if head.startswith(magic)), "other")
    return f"{kind}, {path.stat().st_size} bytes, starts {head.hex(' ')}"


def report_images(install):
    print("  Paths referenced by the first three tracks:")
    for event in sorted((install / "data/property/event").glob("*/*.evse"))[:3]:
        for source in (event, event.parent / f"{event.parent.name}.envi"):
            try:
                paths = sorted({p.decode() for p in ASSET_PATH.findall(unpack(source))})
            except (OSError, ValueError):
                continue
            print(f"    {source.name}")
            for name in paths[:25]:
                print(f"      {'on disk ' if (install / name).is_file() else 'missing '} {name}")

    hits, types = [], Counter()
    for folder, _, files in os.walk(install / "data"):
        for name in files:
            path = Path(folder, name)
            types[path.suffix.lower() or "(none)"] += 1
            if IMAGE_HINT.search(path.relative_to(install).as_posix()):
                hits.append(path)
    print(f"  Files with image-like names: {len(hits)}")
    for path in hits[:40]:
        print(f"    {path.relative_to(install).as_posix()}  ({describe(path)})")
    print("  File types:", ", ".join(f"{ext} {count}" for ext, count in types.most_common(25)))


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
        report_images(install)
    return 0


if __name__ == "__main__":
    sys.exit(main())
