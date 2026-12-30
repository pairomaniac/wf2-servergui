import copy
import json
import time
from dataclasses import replace
from pathlib import Path

import pytest
from helpers import (
    FIXTURE,
    SERVER,
    add_to,
    cells,
    drag,
    group,
    group_item,
    key,
    order,
    press,
    saved_loop,
    show_tracks,
    shown,
    stored,
    wait_until,
)
from helpers import choose as pick
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QInputDialog,
    QMessageBox,
)

from wf2_servergui.core.events import FLAGS, Event, create_loop
from wf2_servergui.core.tracks import ALL_CARS, Track
from wf2_servergui.ui.car_rules import CarsDialog
from wf2_servergui.ui.race_table import LAYOUT, RULES, TRACK, rules_text
from wf2_servergui.ui.section import Dropdown


def test_event_loops(window, save_dir):
    track = Track("track10_1", "track10", "Crash Canyon", "Waypoint Race", "", "", "")
    window.events.set_game_data(None, [track], {}, {}, {})
    window.events.load(window.config, save_dir)
    default, other = group(window, 0)
    assert default.text(0) == "default_loop (in use)"
    assert cells(window, 0) == ["1", "Crash Canyon", "", "", ""]
    assert window.events.page.table.item(0, 1).data(LAYOUT) == "Waypoint Race"
    assert window.events.loops_page.use_button.isHidden()
    assert not window.events.loops_page.badge.isHidden()
    window.events.tree.setCurrentItem(other)
    assert "cannot be read" in window.events.page.text.text()
    window.events.loops_page.use_button.click()
    assert other.text(0) == "other (in use)"
    window.foot.save_button.click()
    assert stored(save_dir)["game server config"][0]["event loop name"] == "other"


def test_event_loop_is_locked_while_running(window, processes):
    window.events.tree.setCurrentItem(group(window, 0)[1])
    processes.append((5, [SERVER]))
    window.poll()
    assert not window.events.loops_page.use_button.isEnabled()


def test_edit_race(window, editing, save_dir):
    expected = saved_loop(save_dir)
    editing.page.table.selectRow(1)
    editor = editing.loops_page.editor
    assert editor.heading.text() == "Race 2"
    editor.numbers["laps"].setValue(9)
    editor.flags["disable tuning"].setChecked(False)
    editor.flags["disable upgrades"].setChecked(False)
    editor.car_set.setCurrentIndex(editor.car_set.findData("good.aist"))
    assert cells(window, 1)[3] == "9"
    assert window.events.page.table.item(1, 1).data(RULES) == "No upgrades, No tuning"
    assert editing.page.table.currentRow() == 1
    assert editing.loop_items["default_loop"].text(0) == "default_loop (in use) *"
    window.foot.save_button.click()
    expected[1]["rules"][0].update({"laps": 9, "flags": "disable tuning | disable upgrades"})
    expected[1]["level"][0]["ai set path"] = "good.aist"
    assert saved_loop(save_dir) == expected
    assert not window.dirty


def test_runners_only_in_chase(editing):
    editing.page.table.selectRow(1)
    loop, runners = editing.loops_page.loop(), editing.loops_page.editor.numbers["runners"]
    types = editing.loops_page.editor.mode
    types.setCurrentIndex(types.findData("bangerrace"))
    assert editing.loops_page.editor.runners.isHidden()
    types.setCurrentIndex(types.findData("gauntlet"))
    assert not editing.loops_page.editor.runners.isHidden() and runners.text() == "Auto"
    runners.setValue(25)
    assert loop.get(1, "runners") == 25 and runners.text() == "25 %"
    loop.set(1, "runners", -5)
    editing.loops_page.editor.load(loop, 1)
    assert runners.value() == -5 and "Auto" not in runners.text()
    assert any("team split (%)" in problem for problem in loop.outside_limits())


def test_the_settings_keep_their_width(window, editing):
    """Whatever the race type and its name."""
    window.tabs.setCurrentWidget(editing)
    page, found = editing.loops_page, set()
    page.table.selectRow(1)
    for name in ("bangerrace", "gauntlet", "a very long race type of a later server build"):
        page.loop().set(1, "mode", name)
        page.editor.load(page.loop(), 1)
        for _ in range(5):
            QApplication.processEvents()
        found.add((page.side.width(), page.editor.numbers["laps"].mapTo(window, QPoint()).y()))
    assert len(found) == 1


def test_race_type_of_another_track_is_kept(editing):
    editing.loops_page.loop().set(0, "mode", "deathmatch")
    editing.page.table.selectRow(1)
    editing.page.table.selectRow(0)
    types = editing.loops_page.editor.mode
    assert types.currentData() == "deathmatch"
    assert types.currentText() == "Deathmatch (not here)"
    assert editing.loops_page.loop().get(0, "mode") == "deathmatch"


def test_new_race_type_of_a_track_is_offered(editing):
    editor = editing.loops_page.editor
    track = editor.tracks["track01_1"]
    editor.tracks["track01_1"] = replace(track, modes=("bangerrace", "newrace"))
    editor.load(editing.loops_page.loop(), 0)
    names = [editor.mode.itemText(row) for row in range(editor.mode.count())]
    assert names == ["Banger Racing", "newrace (unknown)"]


def test_reorder_duplicate_remove(window, editing, save_dir):
    editing.page.table.selectRow(0)
    press(editing.page.table, Qt.Key.Key_Up)  # there is no place above
    assert order(editing) == ["track01_1", "track02_1", "track03_1"] and not window.dirty
    press(editing.page.table, Qt.Key.Key_Down)
    assert order(editing) == ["track02_1", "track01_1", "track03_1"]
    assert editing.page.table.currentRow() == 1
    assert editing.loops_page.editor.heading.text() == "Race 2"
    editing.loops_page.editor.duplicate_button.click()
    assert order(editing) == ["track02_1", "track01_1", "track01_1", "track03_1"]
    editing.loops_page.editor.numbers["laps"].setValue(7)
    assert [event.laps for event in editing.loops_page.loop().rows()] == ["3", "3", "7", "3"]
    for _ in range(3):
        editing.page.table.selectRow(editing.page.table.rowCount() - 1)
        editing.loops_page.editor.remove_button.click()
    assert order(editing) == ["track02_1"]
    window.foot.save_button.click()
    assert [list(event) for event in saved_loop(save_dir)] == [["level", "rules", "bot count"]]


def test_drag_a_race(window, editing, processes):
    window.tabs.setCurrentWidget(editing)
    QApplication.processEvents()
    table = editing.page.table
    middle = lambda row: table.visualRect(table.model().index(row, 1)).center()  # noqa: E731
    below = QPoint(0, 5)
    drag(table, middle(0), middle(0) + QPoint(3, 1))  # only a click
    drag(table, middle(0), middle(0) + below)  # back in its own place
    assert not window.dirty
    drag(table, middle(0), middle(2) + below)
    assert order(editing) == ["track02_1", "track03_1", "track01_1"]
    assert table.currentRow() == 2 and editing.loops_page.editor.heading.text() == "Race 3"
    drag(table, middle(2), middle(1) - below)
    assert order(editing) == ["track02_1", "track01_1", "track03_1"]
    assert editing.loops_page.reorder.line.isHidden()
    window.reload()
    window.runner.starting_since = time.monotonic()
    window.refresh()
    drag(table, middle(0), middle(2) + below)
    press(table, Qt.Key.Key_Down)
    assert order(editing) == ["track01_1", "track02_1", "track03_1"]


def test_focus_stays_after_a_move_or_a_change(window, editing):
    table, editor = editing.page.table, editing.loops_page.editor
    press(table, Qt.Key.Key_Down)
    QTest.keyClick(table, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
    assert order(editing) == ["track02_1", "track03_1", "track01_1"] and table.hasFocus()
    laps = editor.numbers["laps"]
    laps.setFocus()
    laps.stepUp()
    QApplication.processEvents()
    assert laps.isAncestorOf(QApplication.focusWidget()) or laps.hasFocus()


def test_small_window(window, editing, cups):
    window.tabs.setCurrentWidget(editing)
    page = editing.loops_page
    editing.tree.setCurrentItem(editing.loop_items["default_loop"])
    window.resize(720, 540)
    QApplication.processEvents()
    assert (window.width(), window.height()) == (720, 540)
    assert editing.tree.isHidden() and page.title.isHidden() and page.chooser.isVisible()
    assert page.table.isVisible() and not page.editor.isVisible()
    cell = page.table.visualRect(page.table.model().index(1, 1)).center()
    QTest.mouseClick(page.table.viewport(), Qt.MouseButton.LeftButton, pos=cell)
    assert page.editor.isVisible() and not page.list_part.isVisible()
    assert page.position.text() == "2 of 3"
    page.next_button.click()
    assert page.editor.heading.text() == "Race 3" and not page.next_button.isEnabled()
    page.editor.numbers["laps"].setValue(9)
    page.editor.duplicate_button.click()
    assert page.editor.isVisible() and page.position.text() == "4 of 4"
    page.back_button.click()
    assert page.table.isVisible() and page.table.hasFocus() and not page.editor.isVisible()

    editing.fill_entries_menu()
    texts = {action.text().strip(): action for action in editing.entries_menu.actions()}
    new = ["New event loop…", "Generate…", "New cup", "Import…"]
    assert list(texts)[-4:] == new
    texts["Two"].trigger()
    page = editing.cups_page
    assert page.shown_cup == 1 and page.chooser.text() == "Two"
    assert page.list_part.isVisible()
    page.settings_button.click()
    assert page.editor.isVisible() and not page.list_part.isVisible()
    page.back_button.click()
    for _ in range(3):  # each time that it opens
        editing.entries_menu.aboutToShow.emit()
        texts = {action.text().strip(): action for action in editing.entries_menu.actions()}
        assert list(texts)[-4:] == new
    texts["Tracks"].trigger()
    assert editing.tracks_page.isVisible() and window.width() == 720

    window.resize(1200, 860)  # as it opens: wide enough with any font
    QApplication.processEvents()
    editing.tree.setCurrentItem(editing.cup_group.child(0))
    assert editing.tree.isVisible() and page.list_part.isVisible() and page.editor.isVisible()
    assert page.settings_button.isHidden() and page.title.isVisible()


@pytest.mark.parametrize("running", [False, True])
def test_selecting_with_the_mouse_held(window, editing, processes, running):
    """From the empty area, or while nothing can be moved, the selection follows the mouse."""
    window.tabs.setCurrentWidget(editing)
    QApplication.processEvents()
    if running:
        processes.append((5, [SERVER]))
        window.poll()
    page = editing.loops_page
    port = page.table.viewport()
    page.table.selectRow(1)
    for row in (0, 2):
        cell = page.table.visualRect(page.table.model().index(row, 1)).center()
        drag(page.table, QPoint(100, port.height() - 5), cell)
        rows = page.selected_races()
        assert rows and page.selected_race() == page.editor.index == rows[0]
        assert page.position.text() == f"{rows[0] + 1} of 3"


def test_escape_ends_a_drag(window, editing):
    window.tabs.setCurrentWidget(editing)
    QApplication.processEvents()
    table = editing.page.table
    rects = [table.visualRect(table.model().index(row, 1)) for row in (0, 2)]
    QTest.mousePress(table.viewport(), Qt.MouseButton.LeftButton, pos=rects[0].center())
    QTest.mouseMove(table.viewport(), rects[1].center())
    assert not editing.loops_page.reorder.line.isHidden()
    QTest.keyClick(table, Qt.Key.Key_Escape)
    assert editing.loops_page.reorder.line.isHidden()
    QTest.mouseRelease(table.viewport(), Qt.MouseButton.LeftButton, pos=rects[1].center())
    QApplication.processEvents()
    assert not window.dirty


def test_shuffle(window, editing, monkeypatch):
    monkeypatch.setattr("random.shuffle", lambda items: items.reverse())
    before = copy.deepcopy(editing.loops_page.loop().items)
    editing.loops_page.shuffle_button.click()
    assert order(editing) == ["track03_1", "track02_1", "track01_1"] and window.dirty
    before[0].pop("bbmeta")
    assert editing.loops_page.loop().items == before[::-1]


@pytest.mark.parametrize(
    "flags, cars, text",
    [
        ("", ("all", set()), ""),
        ("disable tuning | disable car resets", ("all", set()), "No tuning, No car resets"),
        ("disable class c | disable class d", ("all", set()), "Classes A B"),
        (" | ".join(f"disable class {n}" for n in "abcd"), ("all", set()), ""),  # ignored
        ("", ("except", {"bus"}), "No Bus"),
        ("", ("except", {"bus", "car01"}), "2 cars banned"),
        ("", ("only", {"car07"}), "Only car07"),
        ("disable special vehicles | new flag", None,
         "Own car rules, disable special vehicles, new flag"),
    ],
)
def test_rules_under_a_race(flags, cars, text):
    assert rules_text(Event("t", "", "", "", "", flags, cars), {"bus": "Bus"}) == text


def test_other_flags_of_a_race_are_shown_and_kept(editing):
    loop, editor = editing.loops_page.loop(), editing.loops_page.editor
    assert editor.flag_note.isHidden()
    loop.set(1, "flags", "disable special vehicles | new flag")
    editing.page.table.selectRow(1)
    assert "disable special vehicles, new flag" in editor.flag_note.text()
    editor.flags["disable tuning"].setChecked(False)
    assert loop.get(1, "flags") == "disable special vehicles | new flag | disable tuning"


def test_remove_all_then_add(window, editing, save_dir):
    for _ in range(3):
        editing.loops_page.editor.remove_button.click()
    assert editing.loops_page.side.isHidden()
    show_tracks(window, "", 2)
    assert editing.tracks_page.add_button.text() == "Add to"
    add_to(editing, "default_loop")
    window.foot.save_button.click()
    (event,) = saved_loop(save_dir)
    assert event["level"][0]["level id"] == "track03_1"
    assert event["level"][0]["game mode id"] == "deathmatch"
    assert event["rules"][0]["laps"] == 3


def test_unknown_ai_sets_can_be_updated(editing):
    editing.loops_page.loop().set(1, "ai_set", "career/ai-class-b.aist")
    assert "3 of 3" in editing.loops_page.ai_note.text()
    editing.loops_page.ai_button.click()
    assert [editing.loops_page.loop().get(index, "ai_set") for index in range(3)] == [
        ALL_CARS, "runtime/career/ai-class-b.aist", ALL_CARS
    ]
    assert editing.loops_page.ai_note.isHidden()


def test_names_can_be_updated_from_the_notice(window, editing, processes, save_dir):
    assert window.notices.names_button.isHidden()
    editing.tree.setCurrentItem(editing.loop_items["other"])
    window.runner.start_errors = ["Invalid AI set path 'old.aist' for race 1: track01_1"]
    processes.append((5, [SERVER]))
    window.runner.check_server()
    window.refresh()
    assert not window.notices.names_button.isHidden() and window.notices.names_button.isEnabled()
    processes.clear()
    window.runner.check_server()
    window.refresh()
    window.notices.names_button.click()
    assert window.tabs.currentWidget() is editing
    assert editing.loops_page.shown_loop == "default_loop"
    assert window.notices.names_button.isHidden() and window.foot.save_button.isEnabled()
    window.foot.save_button.click()
    assert saved_loop(save_dir)[0]["level"][0]["ai set path"] == ALL_CARS
    assert "reported" not in window.notice.text()


def test_copy_loop(window, editing, save_dir, monkeypatch):
    errors = []
    names = iter([("../x", True), ("OTHER", True), ("mine", True)])
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: next(names))
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: errors.append(args[2]))
    for _ in range(3):
        editing.loops_page.copy_action.trigger()
    assert len(errors) == 2
    assert editing.loops_page.shown_loop == "mine"
    assert (save_dir / "mine.becl").read_bytes() == (save_dir / "default_loop.becl").read_bytes()
    assert not window.dirty


def test_missing_files(window, cups, save_dir):
    (save_dir / "default_loop.becl").unlink()
    window.poll()
    cups.tree.setCurrentItem(group(window, 1)[0])
    assert "default_loop.becl is missing" in cups.page.text.text()
    (save_dir / "server_cup_config.ccnl").unlink()
    window.poll()
    assert cups.cup_group.childCount() == 0
    (save_dir / FIXTURE.name).unlink()
    window.poll()
    assert "is missing" in window.notice.text() and window.bar.start_button.isEnabled()
    assert not window.tabs.isTabEnabled(0)


def test_revert_and_lock(window, editing, processes):
    editing.loops_page.editor.remove_button.click()
    assert window.dirty
    window.reload()
    assert len(editing.loops_page.loop().items) == 3 and not window.dirty
    window.runner.starting_since = time.monotonic()
    window.refresh()
    assert not editing.loops_page.editor.isEnabled() and not editing.new_loop_button.isEnabled()
    assert not editing.loops_page.editor.remove_button.isEnabled()
    window.runner.starting_since = None
    processes.append((5, [SERVER]))
    window.poll()
    assert editing.loops_page.editor.isEnabled()


def test_use_another_event_loop_while_running(window, editing, console, save_dir):
    answers, typed = console
    create_loop(save_dir, "second", save_dir / "default_loop.becl")
    create_loop(save_dir, "empty")
    window.poll()
    page = editing.loops_page
    editing.tree.setCurrentItem(editing.loop_items["empty"])
    assert not page.use_button.isEnabled() and "no races" in page.use_button.toolTip()
    editing.tree.setCurrentItem(editing.loop_items["second"])
    page.editor.numbers["laps"].setValue(9)
    assert not page.use_button.isEnabled()
    window.foot.save_button.click()
    assert window.foot.apply_button.isHidden()  # the server does not run this one
    answers |= {"event": '"eventId": "track01_1"', "rules": '"laps": 9'}
    page.use_button.click()
    wait_until(lambda: len(typed) == 4)
    assert typed[:2] == ["cup", "eventloop load second"] and set(typed[2:]) == {"event", "rules"}
    wait_until(lambda: not window.commands.changing)
    assert not window.dirty
    data = stored(save_dir)
    data["game server config"][0]["event loop name"] = "second"  # as the server does
    (save_dir / FIXTURE.name).write_text(json.dumps(data), "utf-8")
    window.poll()
    assert editing.loop_items["second"].text(0) == "second (in use)"


def test_place_is_kept_after_saving(window, save_dir, monkeypatch):
    track = Track("t1", "v", "Venue", "Layout", "", "", "", ("bangerrace",))
    monkeypatch.setattr("wf2_servergui.ui.main_window.read_tracks", lambda _: ([track], []))
    races = [{"level": [{"level id": "t1"}], "rules": [{"laps": n}]} for n in range(1, 6)]
    (save_dir / "mine.becl").write_text(json.dumps({"events": races}), "utf-8")
    window.reload()
    events = window.events
    events.tree.setCurrentItem(events.loop_items["mine"])
    events.page.table.selectRow(3)
    events.loops_page.editor.numbers["laps"].setValue(50)
    window.foot.save_button.click()
    assert events.loops_page.shown_loop == "mine" and events.page.table.currentRow() == 3
    assert events.loops_page.editor.numbers["laps"].value() == 50

    show_tracks(window, "", 0)
    add_to(events, "mine")
    window.foot.save_button.click()
    assert not window.dirty
    assert events.tracks_page.shown_track == track
    assert events.tracks_page.add_button.text() == "Add to"


def test_a_change_goes_to_all_selected_races(editing):
    page = editing.loops_page
    loop, editor = page.loop(), page.editor
    loop.set(2, "flags", "disable car resets | new flag")
    before = copy.deepcopy(loop.items[0])
    page.select_races([1, 2], 1)
    tracks = [loop.get(row, "track") for row in range(3)]
    editor.numbers["laps"].setValue(9)
    editor.damage.setCurrentIndex(editor.damage.findData("extreme"))
    editor.flags["disable off-board camera"].setChecked(False)
    editor.flags["disable car resets"].click()  # some allow them, so all do now
    editor.classes["disable class d"].click()
    assert page.selected_races() == [1, 2]
    assert [loop.get(row, "laps") for row in (1, 2)] == [9, 9]
    assert loop.get(1, "flags") == "disable off-board camera | disable class d"
    assert loop.get(2, "flags") == "new flag | disable off-board camera | disable class d"
    assert "new flag" in editor.flag_note.text() and loop.items[0] == before
    assert [loop.get(row, "track") for row in range(3)] == tracks


def test_races_that_differ_show_mixed(editing):
    page = editing.loops_page
    loop, editor = page.loop(), page.editor
    for row, laps in enumerate((2, 5, 5)):
        loop.set(row, "laps", laps)
        loop.set(row, "damage", "extreme" if row else "normal")
        loop.set(row, "flags", "" if row else "disable tuning | disable class a")
    data = copy.deepcopy(loop.data)
    page.select_races([0, 1, 2], 0)
    laps, tuning = editor.numbers["laps"], editor.flags["disable tuning"]
    letter = editor.classes["disable class a"]
    assert laps.text() == "Mixed" and editor.damage.placeholderText() == "Mixed"
    assert editor.damage.currentIndex() == -1 and editor.venue.placeholderText() == "Mixed"
    assert tuning.checkState() == Qt.CheckState.PartiallyChecked
    assert not letter.isChecked() and letter.property("mixed") and "some" in letter.toolTip()
    assert not editor.venue_field.isEnabled() and loop.data == data  # showing changes nothing
    laps.setFocus()
    laps.selectAll()
    QTest.keyClicks(laps, "12")
    assert [loop.get(row, "laps") for row in range(3)] == [12] * 3 and laps.text() == "12"
    assert laps.minimum() == 1
    tuning.click()
    assert tuning.isChecked() and not tuning.isTristate()
    tuning.click()
    assert all("disable tuning" in loop.get(row, "flags") for row in range(3))
    letter.click()
    assert letter.isChecked() and not letter.property("mixed")
    page.select_races([1, 2], 1)
    assert editor.damage.currentData() == "extreme"


def test_the_race_type_of_several_is_one_that_all_tracks_allow(editing):
    page = editing.loops_page
    loop, editor = page.loop(), page.editor
    page.select_races([0, 1, 2], 0)
    offered = {editor.mode.itemData(n) for n in range(editor.mode.count())}
    for row in range(3):
        track = editor.tracks.get(loop.get(row, "track"))
        assert not track or offered <= {*track.modes}


def test_no_class_can_be_taken_from_a_race_with_only_that_one(editing):
    page = editing.loops_page
    loop, editor = page.loop(), page.editor
    loop.set(0, "flags", "disable class a | disable class b | disable class c")
    loop.set(1, "flags", "")
    page.select_races([0, 1], 0)
    assert not editor.classes["disable class d"].isEnabled()
    assert editor.classes["disable class a"].isEnabled()


def test_values_the_file_lacks_are_shown_as_the_server_reads_them(editing):
    loop = editing.loops_page.loop()
    for field in ("mode", "ai_set", "damage"):
        loop.set(1, field, "")
    before = copy.deepcopy(loop.data)
    editing.page.table.selectRow(1)
    editor = editing.loops_page.editor
    assert editor.mode.currentData() == "bangerrace"
    assert editor.damage.currentText() == "Normal"
    assert editor.car_set.currentText() == "All Cars"
    assert editor.car.isHidden()
    assert loop.data == before


def test_car_classes(editing):
    editing.page.table.selectRow(1)
    a, b, c, d = editing.loops_page.editor.classes.values()
    assert all(check.isChecked() for check in (a, b, c, d))
    for check in (a, b, c):
        check.setChecked(False)
    loop = editing.loops_page.loop()
    assert loop.get(1, "flags") == "disable class a | disable class b | disable class c"
    assert not d.isEnabled()  # one has to stay
    a.setChecked(True)
    assert d.isEnabled()
    assert loop.get(1, "flags") == "disable class b | disable class c"


def test_event_loop_names_the_cups_that_use_it(editing):
    index = editing.cups.append_default()
    editing.cups.set(index, "name", "Folk Tour")
    editing.cups.set(index, "loop", "other.becl")
    assert editing.used_by("default_loop") == ""
    assert editing.used_by("other") == "Used by the cup Folk Tour"
    second = editing.cups.duplicate(index)
    editing.cups.set(second, "name", "Second")
    assert editing.used_by("other") == "Used by the cups Folk Tour, Second"
    editing.cups.set(index, "loop", "default_loop.becl")
    editing.tree.setCurrentItem(editing.cup_group)
    editing.tree.setCurrentItem(editing.loop_items["default_loop"])
    assert "Used by the cup Folk Tour" in editing.page.text.text()
    assert not editing.loops_page.delete_action.isEnabled()
    assert editing.loops_page.delete_action.toolTip() == "Used by the cup Folk Tour"


def test_allowed_cars_of_a_race(window, editing, save_dir, monkeypatch):
    def choose(rule, *names):
        def run(dialog):
            box = dialog.box
            box.rule.setCurrentIndex(box.rule.findText(rule))
            for row in range(box.cars.count()):
                item = box.cars.item(row)
                on = item.text() in names
                item.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
            return True

        monkeypatch.setattr(CarsDialog, "exec", run)
        pick(editing.loops_page.editor.car_presets, "Choose cars…")

    editing.loops_page.editor.car_names = {"car25": "Blade", "car01": "RoadSlayer"}
    editing.page.table.selectRow(1)
    button, loop = editing.loops_page.editor.cars_button, editing.loops_page.loop()
    assert button.text() == "All cars"
    choose("All cars")
    choose("Only the ticked cars")  # none ticked is the same as all
    assert not window.dirty
    choose("Only the ticked cars", "RoadSlayer")
    assert button.text() == "Only RoadSlayer"
    choose("All but the ticked cars", "RoadSlayer", "Blade")
    assert button.text() == "All but 2 cars"
    editing.loops_page.select_races([0, 1, 2], 0)
    editing.loops_page.editor.use_cars(("except", {"car01", "car25"}))
    assert loop.cars(0) == loop.cars(1) == loop.cars(2) == ("except", {"car01", "car25"})
    editing.page.table.selectRow(1)
    choose("Only the ticked cars", "Blade")
    window.foot.save_button.click()
    assert saved_loop(save_dir)[1]["car restriction"] == [
        {"allowed car type": "car25", "flags": ""}
    ]
    assert len(saved_loop(save_dir)[0]["car restriction"]) == 2


def test_unknown_car_rules_of_a_race_are_kept(editing):
    rules = [{"allowed car type": "car01", "flags": "new flag"}]
    editing.loops_page.loop().items[1]["car restriction"] = rules
    editing.page.table.selectRow(1)
    assert editing.loops_page.editor.cars_button.text() == "Own rules"
    editing.loops_page.select_races([0, 1], 0)
    editing.loops_page.editor.use_cars(("only", {"car02"}))
    assert editing.loops_page.loop().items[1]["car restriction"] is rules


def test_tooltips_say_what_an_option_does(window, editing):
    checks = [*window.server.flags.values(), *editing.loops_page.editor.flags.values()]
    assert all(check.toolTip() and "flag" not in check.toolTip() for check in checks)
    assert "vote" in window.server.voting.toolTip()


def test_loop_name_that_windows_refuses(tmp_path):
    with pytest.raises(ValueError, match="Windows"):
        create_loop(tmp_path, "Con")


def test_note_when_only_class_a_is_allowed(window, editing):
    editor = editing.loops_page.editor
    for flag in ("disable class b", "disable class c"):
        editor.classes[flag].click()
        assert editor.class_note.isHidden()
    editor.classes["disable class d"].click()
    assert not editor.class_note.isHidden()
    editing.loops_page.loop().strict = False  # another server build
    editor.show_flags()
    assert editor.class_note.isHidden()


def test_import_loops(window, editing, save_dir, chosen, monkeypatch):
    files, folder, messages = chosen
    before = (save_dir / "default_loop.becl").read_bytes()
    good = {"events": [{"level": [{"level id": "track01_1"}]}, {"level": [{"level id": "mod"}]}]}
    for name in ("My loop.becl", "default_loop.becl"):
        (folder / name).write_text(json.dumps(good), "utf-8")
    (folder / "bad.becl").write_text("no", "utf-8")
    editing.tree.setCurrentItem(group_item(window, 0))
    button = editing.loops_page.import_button
    assert shown(button, editing)
    button.click()  # nothing chosen
    assert not messages
    files += [folder / "My loop.becl", folder / "bad.becl", folder / "default_loop.becl"]
    asked = []
    monkeypatch.setattr(
        QInputDialog, "getText", lambda *_, text: asked.append(text) or (" friend ", True)
    )
    button.click()
    assert asked == ["default_loop_2"] and editing.loops_page.shown_loop == "friend"
    assert not shown(button, editing)
    names = {"default_loop", "My_loop", "friend"}
    assert names <= set(editing.loop_items)
    for name in ("My_loop", "friend"):
        assert json.loads((save_dir / f"{name}.becl").read_text("utf-8")) == good
    assert (save_dir / "default_loop.becl").read_bytes() == before and not window.dirty
    (message,) = messages
    assert "bad.becl was not imported" in message and message.count("unknown tracks: mod") == 2


def test_backspace_in_a_field_removes_no_race(window, editing):
    window.tabs.setCurrentWidget(editing)
    laps = editing.loops_page.editor.numbers["laps"]
    laps.setValue(12)
    laps.selectAll()
    key(laps, Qt.Key.Key_Backspace)
    key(laps, Qt.Key.Key_Delete)
    assert editing.loops_page.table.rowCount() == 3


def test_a_long_name_is_whole_in_the_opened_dropdown(window, editing, styled):
    combo = editing.loops_page.editor.track
    combo.addItem("A layout with a name that is much longer than its field")
    combo.setFixedWidth(120)
    combo.showPopup()
    QApplication.processEvents()
    assert combo.view().viewport().width() >= combo.view().sizeHintForColumn(0) > combo.width()
    combo.hidePopup()


def test_waypoint_order(editing):
    editing.page.table.selectRow(1)
    page = editing.loops_page
    loop, editor = page.loop(), page.editor
    shown = lambda: [editor.order.itemText(i) for i in range(editor.order.count())]  # noqa: E731
    loop.set(1, "mode", "waypointrace")
    before = json.dumps(loop.data)
    editor.load(loop, 1)
    assert not editor.order_field.isHidden() and editor.runners.isHidden()
    assert shown() == ["Sequential", "Random", "Free"] and editor.order.currentIndex() == 0
    assert json.dumps(loop.data) == before  # showing it writes nothing
    editor.order.setCurrentIndex(1)
    assert loop.items[1]["rules"][0]["collecting order"] == "Collecting Random"
    loop.set(1, "order", "Collecting None")  # the server knows it, but it is not offered
    editor.load(loop, 1)
    assert editor.order.currentText() == "None" and not loop.outside_limits()

    loop.set(1, "mode", "gauntlet")
    editor.load(loop, 1)
    assert editor.order_field.isHidden() and not editor.runners.isHidden()
    loop.set(1, "mode", "bangerrace")
    editor.load(loop, 1)
    assert editor.order_field.isHidden() and editor.runners.isHidden()


@pytest.mark.parametrize("bad", ["", "collecting random", 2])
def test_a_waypoint_order_that_the_server_refuses(editing, bad):
    """The server then reads nothing of the file. The field shows, so that it can be corrected."""
    editing.page.table.selectRow(1)
    loop, editor = editing.loops_page.loop(), editing.loops_page.editor
    loop.set(1, "mode", "bangerrace")
    loop.set(1, "order", bad)
    editor.load(loop, 1)
    assert any("race 2: unknown waypoint order" in p for p in loop.problems())
    assert not editor.order_field.isHidden()
    editor.order.setCurrentIndex(0)
    assert not any("waypoint" in p for p in loop.problems())


def test_nothing_moves_with_the_waypoint_order(editing, styled):
    editing.page.table.selectRow(1)
    loop, editor = editing.loops_page.loop(), editing.loops_page.editor
    places = set()
    for mode in ("bangerrace", "gauntlet", "waypointrace"):
        loop.set(1, "mode", mode)
        editor.load(loop, 1)
        QApplication.processEvents()
        places.add((editor.numbers["laps"].mapTo(editor, QPoint(0, 0)).y(), editor.height()))
    assert len(places) == 1


def test_saving_with_the_keyboard_keeps_the_race(window, editing):
    window.tabs.setCurrentWidget(editing)
    page = editing.loops_page
    page.table.selectRow(1)
    page.editor.numbers["laps"].setValue(9)
    key(page.table, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
    assert not window.dirty and page.selected_races() == [1] and not page.side.isHidden()
    key(page.table, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
    assert page.selected_races() == [1, 2]


def test_no_look_at_bot_cars_outside_the_server(window, editing, monkeypatch):
    looked, real = [], Path.is_file
    monkeypatch.setattr(Path, "is_file", lambda self: looked.append(str(self)) or real(self))
    loop = editing.loops_page.loop()
    loop.set(0, "ai_set", "//host/share/a.aist")
    assert 0 in editing.loops_page.bad_ai_sets()
    loop.set(0, "ai_set", "data/a.aist")
    assert 0 in editing.loops_page.bad_ai_sets()
    assert any("a.aist" in path for path in looked) and not any("host" in path for path in looked)


def test_arrows_to_the_other_races(window, editing):
    page = editing.loops_page
    page.table.selectRow(0)
    assert not page.previous_button.isEnabled() and page.next_button.isEnabled()
    page.table.selectRow(1)
    assert page.previous_button.isEnabled() and page.next_button.isEnabled()
    page.table.selectRow(2)
    assert page.previous_button.isEnabled() and not page.next_button.isEnabled()


def test_enter_opens_the_settings_only_if_they_can_be_edited(window, editing):
    window.tabs.setCurrentWidget(editing)
    window.resize(720, 540)
    QApplication.processEvents()
    page = editing.loops_page
    page.table.selectRow(0)
    window.runner.starting_since = time.monotonic()  # nothing can be edited meanwhile
    window.refresh()
    page.enter_side()
    assert page.table.isVisible() and not page.editor.isVisible()
    window.runner.starting_since = None
    window.refresh()
    page.enter_side()
    assert page.editor.isVisible() and not page.table.isVisible()


def test_buttons_of_an_event_loop(window, editing):
    page = editing.loops_page
    of_a_loop = (page.shuffle_button, page.add_button)
    of_the_list = (page.new_button, page.import_button, page.generate_button)
    assert all(shown(button, editing) for button in of_a_loop)
    assert page.generate_action.isVisible()
    assert not any(shown(button, editing) for button in (*of_the_list, page.use_button))
    assert page.copy_action.isVisible() and page.add_button.isEnabled()
    can_wait = (page.generate_action, page.add_button, page.shuffle_button,
                editing.generate_action, editing.import_action)
    assert all(each.isEnabled() for each in can_wait)
    window.runner.starting_since = time.monotonic()
    window.refresh()
    assert not any(each.isEnabled() for each in can_wait)
    window.runner.starting_since = None
    editing.tracks = []  # there is nothing to make races from
    window.refresh()
    assert not page.generate_action.isEnabled()
    editing.tree.setCurrentItem(group_item(window, 0))
    assert not any(shown(button, editing) for button in (*of_a_loop, page.use_button))
    assert all(shown(button, editing) for button in of_the_list)
    assert not page.copy_action.isVisible()


def test_only_a_saved_event_loop_can_be_deleted(window, editing, save_dir):
    page = editing.loops_page
    assert page.delete_action.isVisible()
    (save_dir / "default_loop.becl").unlink()
    page.update_delete_action()
    assert not page.delete_action.isVisible()


def test_what_a_preset_says_about_flags(editing):
    text = editing.loops_page.editor.preset_text
    flag = next(iter(FLAGS))
    assert text({"laps": 3, "flags": flag}) == f"3 laps, {flag}"
    assert text({"laps": 1, "flags": ""}) == text({"laps": 1}) == "1 lap"


@pytest.mark.parametrize("count", [3, 40])
def test_an_opened_dropdown_has_room_for_the_names(window, count):
    """And for the scroll bar, but only if there is one."""
    box = Dropdown(window)
    box.addItems([f"A name of some length {n:02}" for n in range(count)])
    box.show()
    box.showPopup()
    view = box.view()
    names = view.sizeHintForColumn(0) + 2 * view.frameWidth()
    bar = view.verticalScrollBar().sizeHint().width()
    assert bar and view.minimumWidth() == names + (bar if count > box.maxVisibleItems() else 0)
    box.hidePopup()


def test_use_and_bot_cars_buttons_only_where_they_help(window, editing, save_dir):
    create_loop(save_dir, "second")
    window.reload()
    page = editing.loops_page
    editing.tree.setCurrentItem(editing.loop_items["second"])
    assert shown(page.use_button, editing) and not shown(page.ai_button, editing)
    editing.tree.setCurrentItem(editing.loop_items["default_loop"])
    assert not shown(page.use_button, editing)


def test_a_track_that_is_not_there_is_named(window, editing):
    page, loop = editing.loops_page, editing.loops_page.loop()
    assert page.table.item(0, TRACK).data(LAYOUT) == "Main"
    loop.set(0, "track", "mod_1")
    page.show_loop("default_loop")
    assert page.table.item(0, TRACK).data(LAYOUT) == "track not found"
    assert "1 race is on unknown tracks" in page.text.text()
    loop.set(1, "track", "mod_2")
    page.show_loop("default_loop")
    assert "2 races are on unknown tracks" in page.text.text() and page.count.text() == "3 races"


@pytest.mark.parametrize("width", [945, 1080, 1400])
def test_the_number_of_selected_races_can_be_read(window, editing, styled, width):
    window.tabs.setCurrentWidget(editing)
    window.resize(width, 760)
    page = editing.loops_page
    page.table.selectAll()
    page.open_side()  # in a small window
    heading = page.editor.heading
    for _ in range(5):
        QApplication.processEvents()
    assert heading.isVisible() and heading.text() == "3 races"
    assert heading.width() >= heading.sizeHint().width()


def test_races_can_be_added_to_a_new_cup(window, editing, monkeypatch):
    page = editing.loops_page
    page.table.selectAll()
    page.fill_add_menu()
    new = page.editor.add_menu.actions()[-1]
    assert new.text() == "New cup…" and new.isEnabled()
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("Finals", True))
    new.trigger()
    assert editing.cups.get(0, "name") == "Finals"


def test_nothing_is_imported_while_the_server_starts(window, editing, chosen, save_dir):
    files, folder, messages = chosen
    (folder / "fast.becl").write_text('{"events": []}', "utf-8")
    files.append(folder / "fast.becl")
    window.runner.starting_since = time.monotonic()
    window.refresh()
    editing.import_files()
    assert "the server is starting" in messages[0] and not (save_dir / "fast.becl").exists()


def test_the_loop_in_the_config_has_to_be_in_the_save_folder(window, editing):
    assert editing.active_loop() == "default_loop"
    for name in ("//host/x", "../x", 5):
        window.config.game["event loop name"] = name
        assert editing.active_loop() == ""
