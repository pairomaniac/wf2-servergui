import struct

import pytest
from test_tracks import packed

from wf2_servergui.core import track_map, tracks

SQUARE = [(0, 0), (100, 0), (100, 100), (0, 100)]


def route(points, joins=(0, 0)):
    """Points with the edges 10 to each side in x."""
    body = b"".join(struct.pack("<6f40x", x - 10, 5, z, x + 10, 5, z) for x, z in points)
    return b"csia" + struct.pack("<II", 4, len(points)) + body + struct.pack("<II", *joins)


@pytest.fixture
def read(tmp_path):
    def read(data, modes=("bangerrace",), navigation=None):
        folder = tmp_path / "data/property/event/track10"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "track10_1.evse").write_bytes(packed(b"xxdata/a.tcat\0"))
        (tmp_path / "data/a.tcat").write_bytes(packed(data))
        if navigation:
            (tmp_path / "data/b.tnav").write_bytes(packed(navigation))
        track = tracks.Track("track10_1", "track10", "", "", "", "", "", modes)
        return track_map.read_map(tmp_path, track)

    return read


def test_routes(read):
    found = read(b"head" + route(SQUARE) + route([(50, 50)], (1, 3)))
    assert found.main == [(0, 0), (100, 0), (100, -100), (0, -100)]
    assert found.others == [[(100, 0), (50, -50), (0, -100)]]
    assert not found.is_arena


def test_route_in_the_navigation_file(read):
    assert len(read(b"xxdata/b.tnav\0", navigation=route(SQUARE)).main) == 4


def test_arena_is_its_outer_edge(read):
    points = [struct.pack("<6f40x", x, 0, z, 50, 0, 50) for x, z in SQUARE]
    data = b"csia" + struct.pack("<II", 4, 4) + b"".join(points)
    found = read(data, tracks.DERBIES)
    assert found.is_arena and found.main == [(0, 0), (100, 0), (100, -100), (0, -100)]


@pytest.mark.parametrize(
    "data", [b"nothing", route(SQUARE)[:-60], route(SQUARE[:2]), route(SQUARE) + route([], (9, 9))]
)
def test_no_map(read, data):
    assert read(data) is None
