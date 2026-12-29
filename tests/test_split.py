"""Cups from the races of an event loop."""

import json
import random

import pytest
from helpers import SERVER, backups, group, saved_cups, saved_loop
from PySide6.QtWidgets import QInputDialog, QMessageBox

from wf2_servergui.core.cars import ALL, EXCEPT, ONLY
from wf2_servergui.core.cups import MAX_CUPS
from wf2_servergui.core.split import LEFT_OVER, PICKS, SHORTER, SPREAD, sizes, split
from wf2_servergui.ui.split_dialog import SplitDialog


@pytest.mark.parametrize(
    "total, each, shorter, longer, spread",
    [
        (33, 5, [5] * 6 + [3], [5] * 5 + [8], [6, 6, 6, 5, 5, 5]),
        (10, 5, [5, 5], [5, 5], [5, 5]),
        (3, 5, [3], [3], [3]),
        (9, 5, [5, 4], [9], [9]),
        (0, 5, [], [], []),
    ],
)
def test_sizes(total, each, shorter, longer, spread):
    assert [sizes(total, each, left_over) for left_over in LEFT_OVER] == [shorter, longer, spread]


def test_every_race_is_in_one_cup():
    rng = random.Random(1)
    for _ in range(300):
        venues = [rng.choice("abcdefg") for _ in range(rng.randint(0, 40))]
        each, left_over = rng.randint(1, 12), rng.choice(list(LEFT_OVER))
        for pick in PICKS:
            cups = split(venues, each, pick, left_over, 7)
            assert [len(cup) for cup in cups] == sizes(len(venues), each, left_over)
            assert sorted(race for cup in cups for race in cup) == list(range(len(venues)))


def test_how_races_are_picked():
    venues = list("abacbbca")
    assert split(venues, 3, "order", SHORTER) == [[0, 1, 2], [3, 4, 5], [6, 7]]
    assert split(venues, 3, "venue", SHORTER) == [[0, 2, 7], [1, 4, 5], [3, 6]]
    assert split(venues, 3, "random", SHORTER, 1) == split(venues, 3, "random", SHORTER, 1)
    assert split(["a"] * 4 + ["b"], 3, "venue", SHORTER) == [[4, 0, 1], [2, 3]]


@pytest.fixture
def dialog(editing, monkeypatch):
    """What to do in the window, before it is accepted."""
    steps = []

    def run(self):
        steps[0](self)
        return self.make_button.isEnabled()

    monkeypatch.setattr(SplitDialog, "exec", run)
    return steps


def test_split_and_save(window, editing, dialog, save_dir):
    def use(split):
        split.each.setValue(2)
        assert split.heading.text() == "3 races in 2 cups"
        assert [line.text() for line in split.names[:2]] == ["Cup 1", "Cup 2"]
        assert split.tracks[0].text() == "2 races · Venue 1: Main · Venue 2: Oval"
        split.names[1].setText("")
        split.names[1].textEdited.emit("")
        split.names[0].setText("Turnip Cup!")
        split.names[0].textEdited.emit("Turnip Cup!")
        split.rest.setCurrentIndex(split.rest.findData(SPREAD))  # one cup, and the name stays
        assert split.make_button.text() == "Make 1 cup"
        split.rest.setCurrentIndex(0)
        assert [name for name, _ in split.cups()] == ["Turnip Cup!", "Cup 2"]

    dialog.append(use)
    before = saved_loop(save_dir)
    editing.loops_page.split_action.trigger()
    assert [item.text(0) for item in group(window, 1)] == ["Turnip Cup!", "Cup 2"]
    assert editing.page is editing.cups_page and editing.page.table.rowCount() == 2
    assert editing.cups_page.editor.loop.currentText() == "Turnip_Cup"
    assert not (save_dir / "Turnip_Cup.becl").exists()
    window.save_button.click()
    assert [cup["event loop"] for cup in saved_cups(save_dir)] == ["Turnip_Cup.becl", "Cup_2.becl"]
    new = json.loads((save_dir / "Turnip_Cup.becl").read_text("utf-8"))["events"]
    before[0].pop("bbmeta")  # it has the number of races
    assert new == before[:2]
    assert [each["level"] for each in saved_loop(save_dir)] == [each["level"] for each in before]


def test_revert_drops_the_new_cups(window, editing, dialog, monkeypatch):
    button = QMessageBox.StandardButton
    monkeypatch.setattr(QMessageBox, "question", lambda *a: a[3] & ~button.Cancel)
    dialog.append(lambda split: None)
    editing.cups_page.split_button.click()
    assert len(group(window, 1)) == 1 and "Cup_1" in editing.loop_items
    window.revert_button.click()
    assert not group(window, 1) and "Cup_1" not in editing.loop_items


def test_a_cup_from_selected_races(window, editing, monkeypatch):
    page = editing.loops_page
    assert page.cup_action.text() == "Make a cup from this race…"
    page.restructured(1, 2)
    assert page.cup_action.text() == "Make a cup from these 2 races…"
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("Finals", False))
    page.cup_action.trigger()
    assert not editing.cups.items
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("Finals", True))
    page.cup_action.trigger()
    assert [event.track for event in editing.loops["Finals"].rows()] == ["track02_1", "track03_1"]
    assert editing.cups.get(0, "name") == "Finals" and editing.cups.get(0, "loop") == "Finals.becl"
    editing.tree.setCurrentItem(editing.loop_items["default_loop"])
    page.cup_action.trigger()  # the name is taken
    assert editing.cups.get(1, "loop") == "Finals_2.becl"


def test_room_for_cups(window, editing, dialog):
    for _ in range(MAX_CUPS - 1):
        editing.cups.append_default()
    editing.fill_cups()

    def use(split):
        assert split.make_button.isEnabled()  # one cup of three races
        split.each.setValue(1)
        assert "there is room for 1" in split.problem.text() and not split.make_button.isEnabled()
        split.replace.setChecked(True)
        assert split.replace.text() == "Replace all current cups"
        assert split.make_button.isEnabled()

    dialog.append(use)
    editing.split_loop("default_loop")
    assert len(editing.cups.items) == 3
    for _ in range(MAX_CUPS - 3):
        editing.cups.append_default()
    editing.tree.setCurrentItem(editing.loop_items["default_loop"])
    page = editing.loops_page
    assert not page.cup_action.isEnabled() and "at most" in page.cup_action.toolTip()
    assert page.split_action.isEnabled()  # it can replace them


def test_cars_that_all_races_share_go_to_the_cup(window, editing, dialog):
    loop = editing.open("default_loop")
    for race in (0, 1):
        loop.set_cars(race, ONLY, {"car01"})
    loop.set_cars(2, EXCEPT, {"bus"})
    texts = []

    def use(split):
        texts.append(split.problem.text())  # the three do not agree
        split.pick.setCurrentIndex(split.pick.findData("order"))
        split.each.setValue(2)
        texts.append(split.problem.text())

    dialog.append(use)
    editing.split_loop("default_loop")
    assert "do not count in a cup" in texts[0] and "do not count" not in texts[1]
    assert [editing.cups.cars(cup) for cup in (0, 1)] == [(ONLY, {"car01"}), (EXCEPT, {"bus"})]
    editing.make_cups(loop, [("All", [0, 1, 2])])
    assert editing.cups.cars(2) == (ALL, set())


def test_an_event_loop_without_races_or_that_is_broken(window, editing, dialog, save_dir):
    (save_dir / "broken.becl").write_text("no", "utf-8")
    (save_dir / "empty.becl").write_text('{"events": []}', "utf-8")
    window.reload()
    texts = []
    dialog.append(lambda split: texts.append(split.problem.text()))
    for name in ("broken", "empty"):
        editing.split_loop(name)
    assert "cannot be read" in texts[0] and "no races" in texts[1]
    assert not editing.cups.items


def test_the_server_starts_while_the_window_is_open(window, editing, dialog, monkeypatch):
    shown = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: shown.append(a[1]))
    dialog.append(lambda split: editing.set_locked(True))
    editing.split_loop("default_loop")
    assert shown == ["Not made"] and not editing.cups.items


def test_new_cups_wait_for_apply(window, editing, dialog, processes):
    processes.append((5, [SERVER]))
    window.poll()
    dialog.append(lambda split: None)
    editing.split_loop("default_loop")
    window.save_button.click()
    assert "cups" in editing.unapplied and not window.apply_button.isHidden()


@pytest.fixture
def boxes(monkeypatch):
    """The questions and errors that were shown. Every question gets a yes."""
    found = []
    yes = QMessageBox.StandardButton.Yes
    monkeypatch.setattr(QMessageBox, "question", lambda *a: found.append(a[2]) or yes)
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: found.append(a[2]))
    return found


def test_delete_an_event_loop_with_its_cup(window, cups, save_dir, boxes):
    cups.tree.setCurrentItem(cups.loop_items["other"])
    cups.loops_page.delete_action.trigger()
    assert "used by the cup Two" in boxes[0] and "Delete other and that cup?" in boxes[0]
    assert not (save_dir / "other.becl").exists() and "other" not in cups.loop_items
    assert [cup["cup name"] for cup in saved_cups(save_dir)] == ["One"]
    assert [item.text(0) for item in group(window, 1)] == ["One"] and not window.dirty
    assert backups(save_dir, "other.becl") and backups(save_dir, "server_cup_config.ccnl")


def test_nothing_is_deleted_without_a_yes(window, cups, save_dir, boxes, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Cancel)
    cups.tree.setCurrentItem(cups.loop_items["other"])
    cups.loops_page.delete_action.trigger()
    assert (save_dir / "other.becl").exists() and len(saved_cups(save_dir)) == 2


@pytest.mark.parametrize("removed", [False, True])
def test_unsaved_cups_come_first(window, cups, save_dir, boxes, removed):
    """Also if the cup is gone here, but not in the file."""
    if removed:
        cups.tree.setCurrentItem(group(window, 1)[1])
        cups.cups_page.remove_action.trigger()
    else:
        cups.cups.set(0, "name", "Changed")
    cups.tree.setCurrentItem(cups.loop_items["other"])
    cups.loops_page.delete_action.trigger()
    assert len(boxes) == 1 and "Save or revert" in boxes[0]
    assert (save_dir / "other.becl").exists() and len(saved_cups(save_dir)) == 2


def test_the_cups_cannot_be_saved(window, cups, save_dir, boxes):
    path = save_dir / "server_cup_config.ccnl"
    path.write_text(path.read_text("utf-8") + " ", "utf-8")  # changed by something else
    cups.tree.setCurrentItem(cups.loop_items["other"])
    cups.loops_page.delete_action.trigger()
    assert "has changed on disk" in boxes[1] and (save_dir / "other.becl").exists()
    assert len(group(window, 1)) == 2
