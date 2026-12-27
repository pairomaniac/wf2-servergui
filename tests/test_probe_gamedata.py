import struct

import probe_gamedata as probe
import pytest


def stored(body):
    """Encode as an LZ4 block that holds only literals."""
    size = len(body)
    if size < 15:
        return bytes([size << 4]) + body
    full, rest = divmod(size - 15, 255)
    return b"\xf0" + b"\xff" * full + bytes([rest]) + body


def packed(body):
    payload = stored(body)
    return struct.pack("<I4sIII", 7, b"esve", 0, len(payload), 0) + payload


def localised(key, text):
    raw = text.encode()
    return b"\x01\x02" + key.encode() + struct.pack("<I", len(raw)) + raw + b"\0\0"


@pytest.fixture
def install(tmp_path, monkeypatch):
    root = tmp_path / "steam"
    library = tmp_path / "Second library"
    folder = library / "steamapps/common/Wreckfest 2 Dedicated Server"
    events = folder / "data/property/event/track10"
    events.mkdir(parents=True)
    (root / "steamapps").mkdir(parents=True)
    escaped = str(library).replace("\\", "\\\\")
    (root / "steamapps/libraryfolders.vdf").write_text(f'"0" {{ "path" "{escaped}" }}', "utf-8")
    (library / "steamapps/appmanifest_3519390.acf").write_text(
        '"installdir" "Wreckfest 2 Dedicated Server"', "utf-8"
    )
    venue = localised("ENVIRONMENT_TITLE_1_2", "Crash Canyon")
    (events / "track10.envi").write_bytes(packed(venue))
    layout = localised("EVENT_TITLE_1_12", "Waypoint Race")
    (events / "track10_1.evse").write_bytes(packed(layout))
    (events / "track10_2.evse").write_bytes(b"not a game file" * 9)
    # 50 bytes: the length byte is the ASCII digit "2".
    (events / "track10_3.evse").write_bytes(packed(localised("EVENT_TITLE_1_12", "Ä" * 25)))
    monkeypatch.setattr(probe, "steam_roots", lambda: [root])
    return folder


def test_finds_install_in_second_library(install):
    assert probe.find_install("3519390") == install
    assert probe.find_install("1203190") is None


def test_names_with_fallback(install):
    names, problems = probe.track_names(install)
    assert names == {
        "track10_1": "Crash Canyon - Waypoint Race",
        "track10_2": "Crash Canyon",
        "track10_3": "Crash Canyon - " + "Ä" * 25,
    }
    assert len(problems) == 1


def test_empty_folder_gives_no_names(tmp_path):
    assert probe.track_names(tmp_path) == ({}, [])


@pytest.mark.parametrize("size", [0, 14, 15, 269, 270, 271, 5000])
def test_lz4_literals(size):
    body = bytes(i % 251 for i in range(size))
    assert probe.lz4_block(stored(body)) == body


def test_lz4_overlapping_match():
    # Literals "ab", then 8 bytes from 2 back, then the literal "!".
    assert probe.lz4_block(b"\x24ab\x02\x00\x10!") == b"abababababab"[:10] + b"!"


@pytest.mark.parametrize("data", [b"", b"\x50ab", b"\x14a\x05\x00\x10!", b"\xf0\xff"])
def test_lz4_damaged(data):
    with pytest.raises(ValueError):
        probe.lz4_block(data)
