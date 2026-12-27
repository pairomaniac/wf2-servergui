from dataclasses import replace

import pytest

from wf2_servergui.core import control, live

EVENT = """Event Type: 1
Level Settings: {
    "eventId": "track04_1",
    "eventIdHash": 1,
    "weather ref": "data/property/weather/default.weat",
    "resolved weather ref": "data/property/weather/track04_2.weat"
}"""
RULES = """{
    "laps": 3,
    "max number of participants": 24,
    "vehicle damage id": "normal"
}"""
RACE = live.Race("track04_1", "track04_2", "normal", 3, 24, 6)


def test_parse():
    assert live.parse_race(EVENT, RULES, "Current bot count: 6") == RACE
    chosen = EVENT.replace("default", "track04_3")
    assert live.parse_race(chosen, RULES, "Current bot count: 6").weather == "track04_3"
    with pytest.raises(ValueError, match="vehicle damage id"):
        live.parse_race(EVENT, "", "Current bot count: 6")


def test_only_changes_are_sent():
    assert live.commands(RACE, RACE) == []
    new = replace(RACE, weather="track04_4", cars=10, bots=0)
    assert live.commands(RACE, new) == ["weather track04_4", "grid_size 10", "bots 0"]


def test_visible_console_cannot_be_read(monkeypatch, tmp_path):
    monkeypatch.setattr(live, "send", lambda folder, command: None)
    with pytest.raises(control.ControlError, match="window is open"):
        live.read_race(tmp_path)
