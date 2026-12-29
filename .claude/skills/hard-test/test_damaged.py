"""Opens event loops and cups with one random value replaced by something odd. Nothing may crash."""

import copy
import json
import os
import random
import sys
import time

from wf2_servergui.core.tracks import Track

SEED = int(os.environ.get("SEED", 0))
SECONDS = 20
ODD = [
    None, True, -1, 0, 10**30, 1.5, "", "²", "x" * 300, [], {}, [1], [None], [{}], {"a": 1},
    "<b>x</b>", "\n", "\ud800", "../x", "//host/x",
]  # fmt: skip
RACE = {
    "level": [{
        "level id": "track10_1", "weather path": "", "ai set path": "",
        "game mode id": "bangerrace",
    }],
    "rules": [{
        "laps": 3, "time limit": 5, "max number of participants": 24, "flags": "",
        "collecting order": "Collecting Random", "car reset delay (seconds)": 2,
        "team split (%)": 0, "vehicle damage id": "",
    }],
    "car restriction": [{"allowed car type": "c", "flags": ""}],
    "bot count": 3,
}  # fmt: skip
CUP = {
    "cup name": "A", "cup description": "", "event loop": "f.becl",
    "race settings": [{
        "point distribution": "3;2", "flags": "", "start order": "random",
        "points for best lap time": 1, "points for highest score": 1, "last race multiplier": 1,
    }],
    "car restriction": [{"allowed car type": "c", "flags": ""}],
}  # fmt: skip
TRACK = Track("track10_1", "track10", "V", "L", "", "", "", ("bangerrace",))


def places(data, path=()):
    if path:
        yield path
    items = data.items() if isinstance(data, dict) else enumerate(data)
    for key, value in items:
        if isinstance(value, (dict, list)):
            yield from places(value, (*path, key))
        else:
            yield (*path, key)


def damage(data, dice):
    """Returns what was done, to do it again."""
    *way, last = dice.choice(list(places(data)))
    for key in way:
        data = data[key]
    data[last] = dice.choice(ODD)
    return [*way, last], data[last]


def test_damaged(window, save_dir, monkeypatch):
    raised = []
    monkeypatch.setattr(sys, "excepthook", lambda *error: raised.append(error))
    dice, count, end = random.Random(SEED), 0, time.monotonic() + SECONDS
    while time.monotonic() < end:
        count += 1
        races, cups = {"events": [copy.deepcopy(RACE)]}, {"cups": [copy.deepcopy(CUP)]}
        done = damage(races if count % 2 else cups, dice)
        (save_dir / "f.becl").write_text(json.dumps(races), "utf-8")
        (save_dir / "server_cup_config.ccnl").write_text(json.dumps(cups), "utf-8")
        try:
            open_all(window)
        except Exception as error:
            raise AssertionError(f"seed {SEED}, file {count}: {done}") from error
        assert not raised, f"seed {SEED}, file {count}: {done}: {raised[0][1]!r}"
    print(f"{count} damaged files opened")


def open_all(window):
    window.reload()
    events = window.events
    events.set_game_data(events.server_dir, [TRACK], {"x": "y"}, {"c": "Car"}, {"normal": "N"})
    cups = [events.cup_group.child(n) for n in range(events.cup_group.childCount())]
    for item in (events.loop_items["f"], *cups):
        events.tree.setCurrentItem(item)
        window.refresh()
        if events.page.table.rowCount():
            events.page.table.selectRow(0)
        events.show_preset_names()
