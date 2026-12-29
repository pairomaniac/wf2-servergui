import struct

import pytest

from wf2_servergui.core import events, tracks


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
def install(tmp_path):
    events = tmp_path / "data/property/event/track10"
    events.mkdir(parents=True)
    venue = localised("ENVIRONMENT_TITLE_1_2", "Crash Canyon")
    venue += localised("ENVIRONMENT_LOCATION_1_2", "USA")
    venue += localised("ENVIRONMENT_DESCRIPTION_1_2", "Hot.")
    (events / "track10.envi").write_bytes(packed(venue))
    layout = localised("EVENT_TITLE_1_12", "Waypoint Race")
    layout += localised("EVENT_DESCRIPTION_1_12", "Find them.")
    (events / "track10_1.evse").write_bytes(packed(layout))
    (events / "track10_2.evse").write_bytes(b"not a game file" * 9)
    # 50 bytes: the length byte is the ASCII digit "2".
    (events / "track10_3.evse").write_bytes(packed(localised("EVENT_TITLE_1_12", "Ä" * 25)))
    return tmp_path


def test_names_with_fallback(install):
    found, problems = tracks.read_tracks(install)
    assert [(track.id, track.venue, track.layout) for track in found] == [
        ("track10_1", "Crash Canyon", "Waypoint Race"),
        ("track10_2", "Crash Canyon", "track10_2"),
        ("track10_3", "Crash Canyon", "Ä" * 25),
    ]
    assert len(problems) == 1
    first = found[0]
    texts = (first.country, first.description, first.venue_description)
    assert texts == ("USA", "Find them.", "Hot.")


def test_a_cut_off_game_file(tmp_path):
    path = tmp_path / "a.evse"
    path.write_bytes(packed(b"x" * 50)[:-10])
    with pytest.raises(ValueError, match="length does not match"):
        tracks.unpack(path)


def test_venues_follow_the_game_order(install):
    events = install / "data/property/event"
    for venue in ("track01", "track20"):
        (events / venue).mkdir()
        (events / venue / f"{venue}_1.evse").write_bytes(b"")
    ids = b"".join(struct.pack("<I", 7) + venue for venue in (b"track10", b"track01"))
    (events / "order.evol").write_bytes(packed(b"rtsb" + struct.pack("<II", 0, 2) + ids))
    found = [track.venue for track in tracks.read_tracks(install)[0]]
    assert found == ["Crash Canyon"] * 3 + ["track01", "track20"]


def test_ai_sets(install):
    folder = install / "data/property/career/ai_sets"
    folder.mkdir(parents=True)
    (folder / "a.aist").write_bytes(packed(localised("VEHICLE_AI_SET_NAME_1_2", "Muscle Cars")))
    (folder / "b.aist").write_bytes(b"damaged")
    path = "data/property/career/ai_sets"
    assert tracks.ai_sets(install) == {
        **tracks.BUILT_IN_AI_SETS, f"{path}/a.aist": "Muscle Cars", f"{path}/b.aist": "b"
    }
    assert tracks.names_missing([], tracks.BUILT_IN_AI_SETS, {"car01": "Slayer"}, {})


def test_race_types(install):
    folder = install / "data/property/event/track10"
    kind = b"\x02\0\0\0" * 2
    suicide = b"edmg" + struct.pack("<I", 39) + b"data/property/gamemode/suiciderace.gmdenart"
    for name, body in {
        "track10_1": kind + struct.pack("<I", 1),
        "track10_2": kind + struct.pack("<I", 2),
        "track10_3": kind + struct.pack("<I", 1) + suicide,
        "track10_4": kind + struct.pack("<I", 9),
    }.items():
        (folder / f"{name}.evse").write_bytes(packed(body))
    assert [track.modes for track in tracks.read_tracks(install)[0]] == [
        ("bangerrace", "gauntlet"), tracks.DERBIES, ("suiciderace",), ()
    ]


def test_car_names(install):
    for car in ("car01", "bus", "shared"):
        (install / "data/vehicle" / car / "career").mkdir(parents=True)
    file = install / "data/vehicle/car01/career/default.cavs"
    file.write_bytes(packed(localised("VEHICLE_NAME_1_2", "Slayer")))
    assert list(tracks.car_names(install).items()) == [("bus", "bus"), ("car01", "Slayer")]


def test_empty_folder_gives_no_names(tmp_path):
    assert tracks.read_tracks(tmp_path) == ([], [])


@pytest.mark.parametrize("size", [0, 14, 15, 269, 270, 271, 5000])
def test_lz4_literals(size):
    body = bytes(i % 251 for i in range(size))
    assert tracks.lz4_block(stored(body)) == body


def test_lz4_overlapping_match():
    # Literals "ab", then 8 bytes from 2 back, then the literal "!".
    assert tracks.lz4_block(b"\x24ab\x02\x00\x10!") == b"abababababab"[:10] + b"!"
    assert tracks.lz4_block(b"\x14a\x01\x00\x10!") == b"a" * 9 + b"!"  # from 1 back


@pytest.mark.parametrize("data", [b"", b"\x50ab", b"\x14a\x05\x00\x10!", b"\xf0\xff"])
def test_lz4_damaged(data):
    with pytest.raises(ValueError):
        tracks.lz4_block(data)


def binary_event(track, laps, minutes):
    text = struct.pack("<I", len(track)) + track.encode() + bytes(16)
    return b"lvlm" + struct.pack("<II", 2, 1) + text + b"urve" + struct.pack(
        "<IIII", 6, 1, laps, minutes
    )


def test_shipped_event_loop(tmp_path):
    body = b"fnce" + struct.pack("<II", 1, 2) + binary_event("track09_2", 8, 3)
    path = tmp_path / "cup.becl"
    path.write_bytes(packed(body + binary_event("track05_1", 3, 5)))
    found = events.read_events(path)
    assert [(event.track, event.laps, event.minutes) for event in found] == [
        ("track09_2", "8", "3"),
        ("track05_1", "3", "5"),
    ]
    path.write_bytes(packed(body[:-10]))
    with pytest.raises(ValueError):
        events.read_events(path)


def shipped_event(flags):
    numbers = struct.pack("<9I", 1, 666, 1, 24, flags, 1, 2, 0, 0)
    start = binary_event("track10_1", 0, 0)[:-8]
    return start + numbers + b"ercc" + struct.pack("<3I", 0, 0, 8)


def test_copy_of_a_shipped_event_loop(tmp_path):
    source = tmp_path / "data.bin"
    source.write_bytes(packed(b"fnce" + struct.pack("<II", 1, 1) + shipped_event(2)))
    events.create_loop(tmp_path, "mine", source)
    loop = events.EventLoop(tmp_path / "mine.becl")
    assert loop.items[0]["level"][0]["level id"] == "track10_1"
    assert loop.get(0, "flags") == "disable wrong way limiter"
    assert [loop.get(0, field) for field in ("laps", "minutes", "cars", "bots")] == [1, 666, 24, 8]
    assert loop.get(0, "reset_delay") == 2 and not loop.problems()
    source.write_bytes(packed(b"fnce" + struct.pack("<II", 1, 1) + shipped_event(64)))
    with pytest.raises(ValueError):  # an unknown flag is not dropped silently
        events.create_loop(tmp_path, "other", source)
    assert not (tmp_path / "other.becl").exists()


def test_bot_cars_of_the_shipped_cups(tmp_path):
    folder = tmp_path / events.SHIPPED
    folder.mkdir(parents=True)
    texts = [b"track06_2", b"", b"", b"data/sets/qc_derby.aist", b""]
    body = b"".join(struct.pack("<I", len(text)) + text for text in texts)
    event = b"lvlm" + struct.pack("<II", 2, 1) + body + b"urve" + struct.pack("<4I", 6, 1, 3, 5)
    (folder / "derby.becl").write_bytes(packed(b"fnce" + struct.pack("<II", 1, 1) + event))
    (folder / "bad.becl").write_bytes(b"damaged")
    assert events.shipped_ai_sets(tmp_path) == {"data/sets/qc_derby.aist": "Derby Cars"}


def test_damage_types(install):
    assert tracks.damage_types(install) == {}
    path = install / tracks.DAMAGE
    path.parent.mkdir(parents=True)
    entries = [
        struct.pack("<I", len(key)) + key + b"nart\x02\0\0\0" + name
        for key, name in (
            (b"normal", localised("DAMAGE_SETTINGS_NAME_14_6", "Normal")),
            (b"wrecker", localised("DAMAGE_SETTINGS_NAME_34_7", "Wrecker")),
            (b"new", b""),
        )
    ]
    path.write_bytes(packed(b"gmdv" + struct.pack("<II", 5, 3) + b"".join(entries)))
    assert tracks.damage_types(install) == {"normal": "Normal", "wrecker": "Wrecker", "new": "new"}


def test_names_missing():
    def track(venue, layout):
        return tracks.Track("track01_1", "track01", venue, layout, "", "", "")

    good, sets, cars = [track("Venue", "Oval")], {"a/fwd.aist": "FWD Cars"}, {"car01": "Slayer"}
    damage = {"normal": "Normal"}
    assert not tracks.names_missing(good, sets, cars, damage)
    assert tracks.names_missing(good, sets, cars, {})
    assert tracks.names_missing(good, sets, cars, {"normal": "normal"})
    assert tracks.names_missing([track("track01", "Oval")], sets, cars, damage)
    assert tracks.names_missing([track("Venue", "track01_1")], sets, cars, damage)
    assert tracks.names_missing(good, {"a/fwd.aist": "fwd"}, cars, damage)
    assert tracks.names_missing(good, sets, {"car01": "car01"}, damage)
    assert tracks.names_missing([], sets, cars, damage)


def test_single_car_sets(install):
    folder = install / "data/property/career/ai_sets/singles"
    folder.mkdir(parents=True)
    for car, name in (("car01", "Slayer"), ("car02", "Blade")):
        (folder / f"{car}.aist").write_bytes(packed(localised("VEHICLE_AI_SET_NAME_1_2", name)))
    path = "data/property/career/ai_sets/singles"
    assert list(tracks.ai_sets(install).items())[-2:] == [
        (f"{path}/car02.aist", "Blade"), (f"{path}/car01.aist", "Slayer")
    ]


def test_weathers(install):
    folder = install / "data/property/weather"
    folder.mkdir()
    event = install / "data/property/event/track10/track10_1.evse"
    event.write_bytes(packed(b"..data/property/weather/track10.weli.."))
    listed = b"".join(
        b"data/property/weather/" + name + b".weat" for name in (b"dry", b"wet", b"editor_x")
    )
    (folder / "track10.weli").write_bytes(packed(listed))
    (folder / "dry.weat").write_bytes(packed(localised("WEATHER_NAME_1_2", "Bright Day")))
    (folder / "wet.weat").write_bytes(b"damaged")
    first, second, _ = tracks.read_tracks(install)[0]
    assert tracks.weathers(install, first) == {"dry": "Bright Day", "wet": "wet"}
    assert tracks.weathers(install, second) == {}


@pytest.mark.parametrize(
    "layout, shown",
    [
        ("Scrapyard Waypoint Race", "Waypoint Race"),
        ("Scrapyard", "Scrapyard"),
        ("Main Route", "Main Route"),
        (None, None),
    ],
)
def test_the_layout_does_not_repeat_the_venue(layout, shown):
    assert tracks._without("Scrapyard", layout) == shown
