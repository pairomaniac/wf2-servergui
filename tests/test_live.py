import time
from dataclasses import replace

import pytest

from wf2_servergui.core import control, live

EVENT = """Event Type: 1
Level Settings: {
    "eventId": "track04_1",
    "eventIdHash": 1,
    "weather ref": "data/property/weather/default.weat",
    "resolved weather ref": "data/property/weather/track04_2.weat",
    "game mode ref": "data/property/gamemode/gauntlet.gmde"
}"""
RULES = """{
    "laps": 3,
    "max number of participants": 24,
    "team split (%)": 0,
    "vehicle damage id": "normal"
}"""
ANSWERS = {"event": EVENT, "rules": RULES, "bots": "Current bot count: 6"}
RACE = live.Race("track04_1", "track04_2", "normal", 3, 24, 6, "gauntlet", 0)


@pytest.fixture
def console(monkeypatch):
    """The answers by command, and what was typed."""
    answers, typed = dict(ANSWERS), []

    def send(folder, command):
        typed.append(command)
        return answers.get(command, "")

    monkeypatch.setattr(control, "send", send)
    return answers, typed


def test_read_race(console, tmp_path):
    answers, typed = console
    assert live.read_race(tmp_path) == RACE
    assert typed == ["event", "rules", "bots"]
    answers["event"] = EVENT.replace("default", "track04_3")
    assert live.read_race(tmp_path).weather == "track04_3"
    answers["rules"] = ""
    with pytest.raises(control.ControlError, match="not understood: no damage"):
        live.read_race(tmp_path)


def test_visible_console_cannot_be_read(console, tmp_path):
    console[0]["event"] = None
    with pytest.raises(control.ControlError, match="own console window"):
        live.read_race(tmp_path)


def test_only_changes_are_sent():
    assert live.changes(RACE, RACE) == {}
    wanted = live.changes(RACE, replace(RACE, weather="track04_4", cars=10, bots=0, runners=25))
    assert wanted == {"weather": "track04_4", "cars": 10, "bots": 0, "runners": 25}
    assert live.commands(wanted) == ["weather track04_4", "grid_size 10", "bots 0", "team_split 25"]


def test_change_reads_back_only_what_was_changed(console, tmp_path):
    answers, typed = console
    seen = []
    values = live.change(tmp_path, ["laps 9"], {"laps": 9}, lambda *one: seen.append(one))
    assert values == {"laps": 3}  # what the server has, not what was asked for
    assert typed == ["laps 9", "rules"]
    assert seen == [("laps 9", "")]


def test_change_that_is_refused(console, tmp_path):
    answers, typed = console
    answers["laps 9"] = "Command 'laps' can't be executed: Race started!"
    with pytest.raises(control.ControlError, match="Race started"):
        live.change(tmp_path, ["laps 9", "bots 3"], {"laps": 9, "bots": 3}, lambda *_: None)
    assert typed == ["laps 9"]


def test_change_with_a_visible_console(console, tmp_path):
    answers, typed = console
    answers["laps 9"] = None
    assert live.change(tmp_path, ["laps 9"], {"laps": 9}, lambda *_: None) is None
    assert typed == ["laps 9"]


def test_no_jump_during_a_race(console, tmp_path):
    answers, _typed = console
    answers["cup"] = "Cup is inactive. Cup commands:"
    answers["eventloop select 5"] = "Level change not currently allowed!"  # as build 385103 says
    with pytest.raises(control.ControlError, match="not currently allowed"):
        live.change(tmp_path, ["eventloop select 5"], {"track": "track04_1"}, lambda *_: None)


def test_no_jump_during_a_cup(console, tmp_path):
    answers, typed = console
    answers["cup"] = "Cup is active. Cup commands:"
    with pytest.raises(control.ControlError, match="cup is being played"):
        live.change(tmp_path, ["eventloop select 5"], {"track": "track04_1"}, lambda *_: None)
    assert typed == ["cup"]
    answers["cup"] = "Cup is inactive. Cup commands:"
    live.change(tmp_path, ["eventloop select 5"], {"track": "track04_1"}, lambda *_: None)
    assert typed[1:] == ["cup", "eventloop select 5", "event"]
    commands = [live.END_CUP, "eventloop select 5"]
    answers["cup"] = "Cup is inactive. Cup commands:"
    del typed[4:]
    live.change(tmp_path, commands, {"track": "track04_1"}, lambda *_: None)
    assert typed[4:] == [live.END_CUP, "cup", "eventloop select 5", "event"]


def test_after_a_cup_the_track_has_to_load_first(console, tmp_path, monkeypatch):
    """The jump was refused at the first try, and worked at the second."""
    typed, told = [], []
    jump = "eventloop select 5"
    waiting = {
        live.END_CUP: ["Cup abandoning is pending."],
        "cup": ["Cup is active.", "Cup is active.", "Cup is inactive."],
        jump: ["Level change not currently allowed!"] * 2 + ["Selected event 5: Oval"],
    }

    def send(folder, command):
        typed.append(command)
        return waiting[command].pop(0)

    monkeypatch.setattr(live, "PAUSE", 0)
    monkeypatch.setattr(control, "send", send)
    live.change(tmp_path, [live.END_CUP, jump], {}, lambda *each: told.append(each[0]))
    assert typed == [live.END_CUP, "cup", "cup", "cup", jump, jump, jump]
    assert told == [live.END_CUP, jump]  # the log has each only once
    monkeypatch.setattr(live, "LOAD_SECONDS", 0)
    waiting |= {live.END_CUP: ["Cup abandoned."], "cup": ["Cup is active."] * 2}
    with pytest.raises(control.ControlError, match="not ended yet"):
        live.change(tmp_path, [live.END_CUP, jump], {}, lambda *_: None)


@pytest.mark.parametrize("words", ["not currently", "currently not"])  # of select and of level
def test_after_a_start_the_track_has_to_load_first(console, tmp_path, monkeypatch, words):
    answers = [f"Level change {words} allowed!"] * 2 + ["Changing level"]
    monkeypatch.setattr(live, "PAUSE", 0)
    monkeypatch.setattr(control, "send", lambda *_: answers.pop(0))
    soon = time.monotonic() + 30
    live.change(tmp_path, ["level track04_1"], {}, lambda *_: None, soon)
    assert not answers
    answers += [f"Level change {words} allowed!"] * 2
    with pytest.raises(control.ControlError, match="allowed"):  # later it is said at once
        live.change(tmp_path, ["level track04_1"], {}, lambda *_: None, time.monotonic() - 1)
    assert len(answers) == 1


def test_refused_cups_name_the_cup():
    path = r"Z:\save\event_loop.becl"
    answer = (
        "Failed to load cup config.\n28-12-2026 23:04:43.034: Server Error: Cup config list "
        f"'save/server_cup_config.ccnl': Cup 7, event loop '{path}' has too many events!"
    )
    assert "Cup 7, event_loop.becl, has too many events!" in live.refused(answer)
    assert "Log tab" in live.refused("Failed to load cup config.")


def test_unknown_tracks_do_not_hide_the_reason():
    line = "Server Error: Cup config list 'x': Cup {}, event loop 'C:\\a\\Test.becl' {}!"
    unknown = line.format(660, "has invalid level x")
    too_many = line.format(3, "has too many events")
    failed = "Failed to load cup config."
    answer = "\n".join([failed, unknown, too_many])
    assert live.refused_cup(answer) == (2, "Test.becl", "has too many events!")
    assert live.refused_cup("\n".join([failed, unknown]))[:2] == (659, "Test.becl")
    assert live.refused_cup(failed) is None and live.refused_cup(too_many) is None
