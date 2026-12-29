"""Save, Undo, Redo and Revert after every two kinds of change, and after long random orders.

Changes are made on one tab, then other tabs and entries are looked at, then the next is made.
"""

import os
import random

import pytest
from PySide6.QtWidgets import QMessageBox
from unsaved import Changes, check, on_disk, state, wander

NAMES = sorted(name.removeprefix("do_") for name in dir(Changes) if name.startswith("do_"))
PART, OF = int(os.environ.get("PART", "0")), int(os.environ.get("OF", "1"))
SEED = int(os.environ.get("SEED", "0"))


@pytest.fixture
def ready(window, editing, save_dir, monkeypatch):  # noqa: F811
    button = QMessageBox.StandardButton
    monkeypatch.setattr(QMessageBox, "question", lambda *_: button.Discard)
    return Changes(window, save_dir, monkeypatch)


def change(window, ready, kind):
    """One step, or none if it takes back the last one. Returns whether there is one more."""
    before, steps = state(window), len(window.history.steps)
    ready.all[kind]()
    one = len(window.history.steps) > steps
    assert one or state(window) == before, f"{kind} is no step"
    check(window, steps + one)
    return one


def undo_rest(window):
    """A change that is made and taken back by hand is nothing to revert, but still two steps."""
    while window.foot.undo_button.isEnabled():
        window.foot.undo_button.click()


@pytest.mark.parametrize("first", NAMES[PART::OF])
def test_pairs(window, ready, save_dir, first):  # noqa: F811
    chance = random.Random(f"{SEED} {first}")
    disk = {path: path.read_bytes() for path in save_dir.iterdir() if path.is_file()}
    for second in NAMES:
        for end in ("undo", "revert", "save"):
            made = change(window, ready, first)
            middle = state(window)
            wander(window, chance)
            more = change(window, ready, second)
            made += more
            last = state(window)
            wander(window, chance)
            if end == "undo":
                if more:
                    window.foot.undo_button.click()
                assert state(window) == middle, (first, second)
                check(window, made - more)
                window.foot.undo_button.click()
                if more:  # and forward again
                    window.foot.redo_button.click()
                    assert state(window) == middle, (first, second)
                    window.foot.redo_button.click()
                    assert state(window) == last, (first, second)
                    check(window, made)
                    window.foot.undo_button.click()
                    window.foot.undo_button.click()
            elif end == "revert":
                ready.press(window.foot.revert_button)
                undo_rest(window)
            elif window.foot.save_button.isEnabled():
                ready.press(window.foot.save_button)
                on_disk(window, save_dir)
            else:
                ready.press(window.foot.revert_button)
                undo_rest(window)
            assert not state(window), (first, second, end)
            check(window, 0)
        for path in save_dir.iterdir():
            if path.is_file() and path not in disk:
                path.unlink()
        for path, raw in disk.items():
            path.write_bytes(raw)
        window.reload()
        ready.give_names()
        window.settings.extra.setText("")
        if window.settings_changed():
            ready.press(window.foot.save_button)


@pytest.mark.parametrize("seed", range(SEED + PART * 1000, SEED + PART * 1000 + 6))
def test_random_orders(window, ready, save_dir, seed):  # noqa: F811
    """A list of the states before each step says where Undo must lead."""
    chance, done = random.Random(seed), []
    past, ahead = [], []
    for _ in range(90):
        kind = chance.choice(
            ["change"] * 5 + ["undo"] * 4 + ["redo"] * 2 + ["wander", "save", "revert"]
        )
        if kind in ("save", "revert") and chance.random() < 0.6:
            continue
        done.append(kind)
        where = f"seed {seed}: {done[-12:]}"
        if kind == "change":
            races = len(window.events.open("default_loop").items)
            cups = len(window.events.cups.items)
            names = [
                name for name in NAMES
                if (races > 3 or not name.startswith(("race", "cup_of", "cups_")))
                and (cups or not name.startswith("cup_") or name in ("cup_new", "cup_of_races"))
                and (cups > 1 or name != "cup_move")
                and (cups < 7 or name not in ("cup_new", "cup_of_races", "cup_duplicate"))
                and (window.roles.file.roles or name != "role_remove")
            ]
            done[-1] = chance.choice(names)
            before = state(window)
            if change(window, ready, done[-1]):
                past.append(before)
                ahead = []
        elif kind == "redo" and ahead:
            past.append(state(window))
            window.foot.redo_button.click()
            assert state(window) == ahead.pop(), where
        elif kind == "undo" and past:
            ahead.append(state(window))
            window.foot.undo_button.click()
            assert state(window) == past.pop(), where
        elif kind == "wander":
            wander(window, chance)
        elif kind == "save" and window.foot.save_button.isEnabled():
            ready.press(window.foot.save_button)
            on_disk(window, save_dir)
            past, ahead = [], []
        elif kind == "revert" and window.foot.revert_button.isEnabled():
            ready.press(window.foot.revert_button)
            assert not state(window), where
            past, ahead = [], []
        check(window, len(past))
