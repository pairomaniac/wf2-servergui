"""tools/server_snapshot.py: what an update of the server changed. No server is needed."""

import base64
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))
import server_snapshot as snapshot  # noqa: E402

PROGRAM = b"\0disable tuning\0disable horns\0\x01Not One\0x\0"


def build(*words, **kinds):
    packed = b"".join(sorted(snapshot.short(word) for word in words))
    return {"words": base64.b64encode(packed).decode(), **kinds}


def test_new_gone_and_changed():
    old = build("disable tuning", cars={"car01": "Slayer", "car02": "Bus"}, config={"a": "1"},
                files={"guide": "12"}, roles={"vip": ""})
    new = build(cars={"car01": "Slayer X", "car03": "Van"}, config={"a": "", "b": "2"},
                files={"guide": "34"})
    assert snapshot.compare(old, new, PROGRAM) == [
        "new car: car03 (Van)",
        "car is gone: car02 (Bus)",
        "car car01: was Slayer, now Slayer X",
        "new setting: b (2)",
        "setting a: was 1, now empty",
        "changed: guide",
        "1 new texts in the server's program. Look for settings, flags and commands among them:",
        "    disable horns",
    ]  # the roles were not read this time


def test_nothing_new():
    same = build("disable tuning", "disable horns", cars={"car01": "Slayer"})
    assert snapshot.compare(same, same, PROGRAM) == []


def test_flat():
    data = {"bbmeta": "x", "a": [{"b": 1, "c": [{"d": "e"}]}, {"b": 2}], "f": []}
    assert snapshot.flat(data) == {"a > b": "1", "a > c > d": "e", "f": "[]"}


def test_many_lines_are_cut():
    new = build("disable tuning", "disable horns", cars={str(n): "" for n in range(100)})
    lines = snapshot.compare(build("disable tuning", "disable horns", cars={}), new, PROGRAM)
    assert len(lines) == snapshot.MOST + 1 and lines[-1] == "... and 40 more like these"


def test_the_committed_snapshot_is_of_the_tested_build():
    from wf2_servergui.core.steam import TESTED_BUILD

    data = json.loads(snapshot.FILE.read_text("utf-8"))
    assert data["build"] == TESTED_BUILD and data.keys() >= snapshot.KINDS.keys()


def test_guide(tmp_path, monkeypatch):
    old, new = tmp_path / "old.pdf", tmp_path / "new.pdf"
    old.write_bytes(b"a")
    new.write_bytes(b"a")
    monkeypatch.setattr(snapshot.shutil, "which", lambda _: None)
    assert snapshot.guide_changes(old, new) == snapshot.guide_changes(old, None) == []
    new.write_bytes(b"b")
    (line,) = snapshot.guide_changes(old, new)
    assert "has changed" in line and str(new) in line
