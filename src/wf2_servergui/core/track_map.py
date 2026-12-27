"""The shape of a track from the server's own route files. Read only."""

import re
import struct
from dataclasses import dataclass, field
from pathlib import Path

from .tracks import DERBIES, Track, unpack

ROUTE = b"csia" + struct.pack("<I", 4)  # tag and version, then the number of points
ROUTE_FILE = re.compile(rb"data/[\w/.-]+\.tcat")
NAVIGATION_FILE = re.compile(rb"data/[\w/.-]+\.tnav")  # holds the route if the route file does not
POINT = struct.Struct("<6f40x")  # left and right edge of the track: x, height, z
JOINS = struct.Struct("<2I")  # the points where another route leaves the main one and rejoins it

Line = list[tuple[float, float]]


@dataclass
class TrackMap:
    """Seen from above, with y down. An arena has an outline instead of a line to drive."""

    main: Line = field(default_factory=list)  # closed
    others: list[Line] = field(default_factory=list)
    is_arena: bool = False


def read_map(install: Path, track: Track) -> TrackMap | None:
    """None if there is no map or it cannot be read."""
    try:
        event = unpack(install / f"data/property/event/{track.venue_id}/{track.id}.evse")
        data = _named(install, ROUTE_FILE, event)
        if ROUTE not in data:
            data = _named(install, NAVIGATION_FILE, data)
        return _parse(data, bool(track.modes) and track.modes[0] in DERBIES)
    except (OSError, ValueError, struct.error, IndexError):
        return None


def _named(install: Path, pattern: re.Pattern, data: bytes) -> bytes:
    """The first file that `data` names."""
    match = pattern.search(data)
    if not match:
        raise ValueError("no route file")
    return unpack(install / match[0].decode())


def _area(line: Line) -> float:
    pairs = zip(line, line[1:] + line[:1], strict=True)
    return abs(sum(a * d - b * c for (a, b), (c, d) in pairs)) / 2


def _parse(data: bytes, is_arena: bool) -> TrackMap | None:
    result = TrackMap(is_arena=is_arena)
    for match in re.finditer(re.escape(ROUTE), data):
        count = struct.unpack_from("<I", data, match.end())[0]
        start = match.end() + 4
        end = start + count * POINT.size
        points = list(POINT.iter_unpack(data[start:end]))
        if len(points) != count:
            raise ValueError("route ends too early")
        left = [(x, -z) for x, _, z, *_ in points]
        right = [(x, -z) for *_, x, _, z in points]
        middle = [((a + c) / 2, (b + d) / 2) for (a, b), (c, d) in zip(left, right, strict=True)]
        if is_arena:
            result.main = max(left, right, key=_area)  # the other edge is near the middle
            break
        if not result.main:
            result.main = middle
        else:
            leaves, rejoins = JOINS.unpack_from(data, end)
            result.others.append([result.main[leaves], *middle, result.main[rejoins]])
    return result if len(result.main) > 2 else None
