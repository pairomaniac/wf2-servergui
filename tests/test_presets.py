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


def test_a_damaged_file_is_not_overwritten():
    presets.path().parent.mkdir(parents=True)
    presets.path().write_text("no", "utf-8")
    assert presets.read("points") == {}
    with pytest.raises(ValueError, match="cannot be read"):
        presets.save("points", "a", [1])
    assert presets.path().read_text("utf-8") == "no"


@pytest.mark.parametrize("name", ["", "default", "x" * 65])
def test_names(name):
    with pytest.raises(ValueError):
        presets.save("points", name, [1])
