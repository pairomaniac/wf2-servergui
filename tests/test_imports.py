import json
import random

import pytest

from wf2_servergui.core import imports
from wf2_servergui.core.cups import CupFile
from wf2_servergui.core.events import event_loops, read_events


def loop(*tracks):
    return json.dumps({"events": [{"level": [{"level id": track}]} for track in tracks]})


def cups(*loops):
    entries = [{"cup name": f"Cup {n}", "event loop": each} for n, each in enumerate(loops)]
    return json.dumps({"cups": [{"bbmeta": f"ccnf v2 n{len(loops)}", **entries[0]}, *entries[1:]]})


@pytest.fixture
def folders(tmp_path):
    save, other = tmp_path / "save", tmp_path / "other"
    save.mkdir()
    other.mkdir()
    return save, other


@pytest.mark.parametrize(
    "file, name",
    [("fast.becl", "fast"), ("My loop (1).becl", "My_loop_1"), ("ä.becl", "imported"),
     ("x" * 90 + ".becl", "x" * 60)],
)
def test_usual_name(tmp_path, file, name):
    assert imports.usual_name(tmp_path / file) == name


def test_free_name(folders):
    save, _ = folders
    assert imports.free_name(save, "fast", set()) == "fast"
    (save / "Fast.becl").write_text(loop())
    assert imports.free_name(save, "fast", {"fast_2"}) == "fast_3"
    assert imports.free_name(save, "con", set()) == "con_2"  # Windows has no such file


def test_import_loop(folders):
    save, other = folders
    source = other / "fast.becl"
    source.write_text(loop("track01_1", "nowhere"))
    assert imports.import_loop(save, source, "mine") == ["track01_1", "nowhere"]
    assert (save / "mine.becl").read_bytes() == source.read_bytes()


@pytest.mark.parametrize("text", ["", "no", "[]", "{}", '{"events": 3}', '{"events": [3]}', "\0\1"])
def test_bad_files_are_refused(folders, text):
    save, other = folders
    for name in ("a.becl", "a.ccnl"):
        (other / name).write_text(text)
    with pytest.raises(ValueError):
        imports.import_loop(save, other / "a.becl", "a")
    with pytest.raises(ValueError):
        imports.read_cups(other / "a.ccnl")
    with pytest.raises(OSError):
        imports.read_cups(other / "gone.ccnl")
    assert not list(save.iterdir())


def test_random_files_never_break_it(folders):
    save, other = folders
    good = (loop("track01_1") + cups("a.becl")).encode()
    for seed in range(300):
        rng = random.Random(seed)
        data = bytearray(rng.choice([loop("track01_1").encode(), cups("a.becl").encode(), good]))
        for _ in range(rng.randint(1, 6)):
            data[rng.randrange(len(data))] = rng.randrange(256)
        for name in ("a.becl", "a.ccnl"):
            (other / name).write_bytes(data)
        try:
            imports.import_loop(save, other / "a.becl", f"a{seed}")
        except (OSError, ValueError):
            assert f"a{seed}" not in event_loops(save)
        try:
            found = imports.read_cups(other / "a.ccnl")
            imports.bring_loops(save, found, set(), {})
        except (OSError, ValueError):
            pass


def test_loops_of_cups_come_along(folders):
    save, other = folders
    (save / "same.becl").write_text(loop("track01_1"))
    (save / "Other.becl").write_text(loop("track01_1"))
    (save / "here.becl").write_text(loop("track01_1"))
    for name, text in {"same": loop("track01_1"), "other": loop("track02_1"),
                       "new": loop("track03_1"), "broken": "no"}.items():
        (other / f"{name}.becl").write_text(text)
    loops = ("same.becl", "other.becl", "New.becl", "new.becl", "here.becl", "gone.becl",
             "broken.becl", "data/property/speed.becl", "../secret.becl", "old.becl", "")
    (other / "friend.ccnl").write_text(cups(*loops))
    found = imports.read_cups(other / "friend.ccnl")
    new, missing = imports.bring_loops(save, found, set(), {"old.becl": "chosen"})
    assert new == ["other_2", "new"] and missing == ["gone.becl", "broken.becl"]
    assert [found.get(cup, "loop") for cup in range(len(loops))] == [
        "same.becl", "other_2.becl", "new.becl", "new.becl", "here.becl", "gone.becl",
        "broken.becl", "data/property/speed.becl", "../secret.becl", "chosen.becl", "",
    ]
    assert read_events(save / "Other.becl")[0].track == "track01_1"  # not touched
    assert sorted(event_loops(save)) == ["Other", "here", "new", "other_2", "same"]


@pytest.mark.parametrize("replace, names", [(False, ["Own", "Cup 0", "Cup 1"]),
                                            (True, ["Cup 0", "Cup 1"])])
def test_put_cups(folders, replace, names):
    save, other = folders
    own = {"bbmeta": "ccnf v2 n1", "cup name": "Own", "event loop": "a.becl", "new key": 1}
    (save / "server_cup_config.ccnl").write_text(json.dumps({"cups": [own], "more": 2}))
    (other / "friend.ccnl").write_text(cups("a.becl", "b.becl"))
    mine = CupFile(save)
    assert imports.put_cups(mine, imports.read_cups(other / "friend.ccnl"), replace) == (
        0 if replace else 1
    )
    mine.save(lambda: True)
    data = json.loads((save / "server_cup_config.ccnl").read_text())
    assert [cup["cup name"] for cup in data["cups"]] == names and data["more"] == 2
    assert not any("bbmeta" in cup for cup in data["cups"])


def test_a_cup_file_is_known_by_its_contents(tmp_path):
    for name, text, found in (
        ("server_cup_config (1).ccnl", cups("a.becl"), True), ("cups.json", '{"cups": []}', True),
        ("cups.becl", cups("a.becl"), True), ("loop.json", loop("track01_1"), False),
        ("broken.ccnl", "no", True), ("list.json", "[]", False),
        ("bom.txt", "\ufeff" + cups("a"), True),
    ):
        (tmp_path / name).write_text(text, "utf-8")
        assert imports.has_cups(tmp_path / name) == found
