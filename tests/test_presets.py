import json

import pytest

from wf2_servergui.core import presets
from wf2_servergui.core.cars import ONLY


def test_saved_and_read_again():
    race = {"bots": 3, "flags": "disable tuning", "cars_allowed": (ONLY, {"b", "a"})}
    presets.save("race", "Bus day", race)
    presets.save("cars", "Buses", (ONLY, {"b", "a"}))
    presets.save("points", "ä", [3, 2, 1])
    assert presets.read("race") == {"Bus day": race}
    assert presets.read("cars") == {"Buses": (ONLY, {"b", "a"})}
    presets.delete("cars", "Buses")
    assert presets.read("cars") == {} and presets.read("points") == {"ä": [3, 2, 1]}


def test_what_does_not_fit_is_left_out_and_kept():
    presets.path().parent.mkdir(parents=True)
    odd = {"points": {"bad": ["x"], "empty": [], "good": [1]}, "cars": {"bad": 5}, "race": [],
           "later": {"new": 1}}
    presets.path().write_text(json.dumps(odd), "utf-8")
    assert presets.read("points") == {"good": [1]}
    assert presets.read("cars") == presets.read("race") == {}
    presets.save("points", "more", [2])
    kept = json.loads(presets.path().read_text("utf-8"))
    assert kept["later"] == {"new": 1} and kept["points"]["bad"] == ["x"]


@pytest.mark.parametrize("text", ["no", "[]"])
def test_a_damaged_file_is_not_overwritten(text):
    presets.path().parent.mkdir(parents=True)
    presets.path().write_text(text, "utf-8")
    assert presets.read("points") == {}
    with pytest.raises(ValueError, match="cannot be read"):
        presets.save("points", "a", [1])
    assert presets.path().read_text("utf-8") == text


@pytest.mark.parametrize("name", ["", "default", "x" * 65])
def test_names(name):
    with pytest.raises(ValueError):
        presets.save("points", name, [1])


def test_bring_from_another_file(tmp_path):
    presets.save("points", "Mine", [1])
    presets.save("points", "Same", [2, 1])
    other = tmp_path / "other.json"
    theirs = {
        "points": {"Mine": [9], "Same": [2, 1], "bad": ["x"], "default": [7]},
        "cars": {"Buses": {"rule": "only", "cars": ["bus"]}},
        "race": {"Long": {"laps": 50, "order": "Collecting Free"}},
        "later": {"new": 1},
    }
    other.write_text(json.dumps(theirs), "utf-8")
    assert presets.is_file(other)
    assert presets.bring(other) == ["Mine 2", "default 2", "Buses", "Long"]
    assert presets.read("points") == {
        "default 2": [7], "Mine": [1], "Mine 2": [9], "Same": [2, 1]
    }
    assert presets.read("race")["Long"] == {"laps": 50, "order": "Collecting Free"}
    assert presets.bring(other) == []  # again: all are there


def test_bring_a_long_name_that_is_taken(tmp_path):
    presets.save("points", "x" * 64, [1])
    other = tmp_path / "other.json"
    other.write_text(json.dumps({"points": {"x" * 90: [2]}}), "utf-8")
    assert presets.bring(other) == ["x" * 62 + " 2"]


@pytest.mark.parametrize("text", ["no", "[]", '{"events": []}', '{"cups": []}', '{"points": 3}'])
def test_other_files_are_not_presets(tmp_path, text):
    (tmp_path / "a.json").write_text(text, "utf-8")
    assert not presets.is_file(tmp_path / "a.json")


def test_a_race_preset_from_before_the_waypoint_order_still_fits():
    rules = dict(presets.RULES)
    old = {name: value for name, value in rules.items() if name != "order"} | {"laps": 9}
    assert presets.same("race", old, rules | {"laps": 9, "order": "Collecting Random"})


def test_rename():
    presets.save("points", "Old", [3, 1])
    presets.save("points", "Other", [5])
    presets.rename("points", "Old", "New")
    assert presets.read("points") == {"New": [3, 1], "Other": [5]}
    for name in ("Other", "Default", "", "x" * 65):
        with pytest.raises(ValueError):
            presets.rename("points", "New", name)
    assert presets.read("points") == {"New": [3, 1], "Other": [5]}
