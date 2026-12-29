"""Names from the installed game data. Read only."""

import re
import struct
from dataclasses import dataclass
from pathlib import Path

HEADER = 20
MAX_UNPACKED = 64 * 1024 * 1024
AI_SETS = "data/property/career/ai_sets"
SINGLES = f"{AI_SETS}/singles"  # sets of one car
ALL_CARS = "runtime/career/ai-class-all.aist"
# The server makes these itself, so there are no files with names.
BUILT_IN_AI_SETS = {ALL_CARS: "All Cars"} | {
    f"runtime/career/ai-class-{letter}.aist": f"Class {letter.upper()} Cars" for letter in "abcd"
}
DERBIES = ("deathmatch", "demolitionderby", "lastmanstanding")
# By the number at offset 8 of a layout's file. The server gives a race of another type the first.
MODES = {1: ("bangerrace", "gauntlet"), 2: DERBIES}
WEATHERS = "data/property/weather"
DAMAGE = "data/property/settings/damage_settings_list.vdsl"
MODE = re.compile(rb"data/property/gamemode/(\w+)\.gmde")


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


@dataclass
class Track:
    """One layout of a venue. A name that cannot be read is replaced by the id."""

    id: str
    venue_id: str
    venue: str
    layout: str
    country: str
    description: str
    venue_description: str
    modes: tuple[str, ...] = ()  # race types it allows, the usual one first


def read_tracks(install: Path) -> tuple[list[Track], list[str]]:
    """Return (tracks in the game's own order, problems)."""
    tracks: list[Track] = []
    problems: list[str] = []
    events = install / "data/property/event"
    order = _venue_order(events / "order.evol")
    folders = {file.parent for file in events.glob("*/*.evse")}
    for folder in sorted(folders, key=lambda path: (order.get(path.name, len(order)), path.name)):
        if folder.name == "menutrack":
            continue
        venue = _texts(
            folder / f"{folder.name}.envi",
            ("ENVIRONMENT_TITLE", "ENVIRONMENT_LOCATION", "ENVIRONMENT_DESCRIPTION"),
            problems,
        )
        for file in sorted(folder.glob("*.evse")):
            layout = _texts(file, ("EVENT_TITLE", "EVENT_DESCRIPTION"), problems)
            tracks.append(
                Track(
                    id=file.stem,
                    venue_id=folder.name,
                    venue=venue[0] or folder.name,
                    layout=_without(venue[0], layout[0]) or file.stem,
                    country=venue[1] or "",
                    description=layout[1] or "",
                    venue_description=venue[2] or "",
                    modes=_modes(file),
                )
            )
    return tracks, problems


def ai_sets(install: Path) -> dict[str, str]:
    """Names by the path that an event loop wants."""
    names = dict(BUILT_IN_AI_SETS)
    for file in sorted((install / AI_SETS).glob("*.aist")):
        path = f"{AI_SETS}/{file.name}"
        names[path] = _texts(file, ("VEHICLE_AI_SET_NAME",), [])[0] or file.stem
    singles = {
        f"{SINGLES}/{file.name}": _texts(file, ("VEHICLE_AI_SET_NAME",), [])[0] or file.stem
        for file in (install / SINGLES).glob("*.aist")
    }
    return names | dict(sorted(singles.items(), key=lambda item: item[1].lower()))


def weathers(install: Path, track: Track) -> dict[str, str]:
    """Names by the id that the console command `weather` takes. Empty if they cannot be read."""
    try:
        event = unpack(install / "data/property/event" / track.venue_id / f"{track.id}.evse")
        found = re.search(rb"data/property/weather/(\w+)\.weli", event)
        if not found:
            return {}
        listed = unpack(install / WEATHERS / f"{found[1].decode()}.weli")
    except (OSError, ValueError):
        return {}
    names = {}
    for match in re.finditer(rb"data/property/weather/(\w+)\.weat", listed):
        file = install / WEATHERS / f"{match[1].decode()}.weat"
        if file.is_file():  # some lists name weathers of the track editor
            names[file.stem] = _texts(file, ("WEATHER_NAME",), [])[0] or file.stem
    return names


def car_names(install: Path) -> dict[str, str]:
    """Names by car id, sorted by name."""
    names = {}
    for folder in (install / "data/vehicle").glob("*"):
        if folder.is_dir() and folder.name != "shared":
            file = folder / "career/default.cavs"
            names[folder.name] = _texts(file, ("VEHICLE_NAME",), [])[0] or folder.name
    return dict(sorted(names.items(), key=lambda item: item[1].lower()))


def damage_types(install: Path) -> dict[str, str]:
    """Names by the id that an event loop wants. Empty if they cannot be read."""
    try:
        data = unpack(install / DAMAGE)
    except (OSError, ValueError):
        return {}
    # Each entry is its id, the tag "nart" and its name.
    parts = re.split(rb"(\w+)nart", data)
    return {
        found.decode(): localised(text, "DAMAGE_SETTINGS_NAME") or found.decode()
        for found, text in zip(parts[1::2], parts[2::2], strict=True)
    }


def names_missing(
    tracks: list[Track], sets: dict[str, str], cars: dict[str, str], damage: dict[str, str]
) -> bool:
    """Whether some names were replaced by ids, or a whole list is empty."""
    return (
        not (tracks and sets.keys() - BUILT_IN_AI_SETS.keys() and cars and damage)
        or any(track.venue == track.venue_id or track.layout == track.id for track in tracks)
        or any(name == Path(path).stem for path, name in sets.items())
        or any(name == found for found, name in (cars | damage).items())
    )


def _modes(event: Path) -> tuple[str, ...]:
    """The file of a suicide or waypoint layout names its only race type."""
    try:
        data = unpack(event)
        only = MODE.search(data)
        return (only[1].decode(),) if only else MODES.get(struct.unpack_from("<I", data, 8)[0], ())
    except (OSError, ValueError, struct.error):
        return ()


def _texts(path: Path, keys: tuple[str, ...], problems: list[str]) -> list[str | None]:
    try:
        data = unpack(path)
    except (OSError, ValueError) as error:
        problems.append(f"{path.name}: {error}")
        return [None] * len(keys)
    return [localised(data, key) for key in keys]


def _without(venue: str | None, layout: str | None) -> str | None:
    """Scrapyard's waypoint layout repeats the name of the venue, which is always beside it."""
    rest = layout.removeprefix(venue).strip() if venue and layout else ""
    return rest or layout


def _venue_order(path: Path) -> dict[str, int]:
    """Tag, version and count, then the venue ids as uint32 length plus text."""
    try:
        data = unpack(path)
        count = struct.unpack_from("<I", data, 8)[0]
        order, position = {}, 12
        for index in range(count):
            length = struct.unpack_from("<I", data, position)[0]
            order[data[position + 4 : position + 4 + length].decode("ascii")] = index
            position += 4 + length
        return order
    except (OSError, ValueError, struct.error):
        return {}
