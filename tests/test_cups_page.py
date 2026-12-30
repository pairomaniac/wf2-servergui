import json
import os
from pathlib import Path

import pytest
from helpers import (
    FIXTURE,
    SERVER,
    choose,
    drag,
    group,
    group_item,
    press,
    saved_cups,
    show_tracks,
    shown,
    wait_until,
)
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QInputDialog,
    QMessageBox,
)

from wf2_servergui.core import (
    control,
)
from wf2_servergui.core.cars import ALL, ONLY
from wf2_servergui.core.cups import MAX_CUPS
from wf2_servergui.core.tracks import Track
from wf2_servergui.ui.car_rules import CarsDialog
from wf2_servergui.ui.points_dialog import PointsDialog
from wf2_servergui.ui.race_table import LAYOUT


def test_cups_and_tracks(window, save_dir):
    cup = {"cup name": "Test Cup", "cup description": "Text", "event loop": "default_loop.becl"}
    (save_dir / "server_cup_config.ccnl").write_text(json.dumps({"cups": [cup]}), "utf-8")
    tracks = [Track(f"track10_{n}", "track10", "Crash Canyon", f"L{n}", "", "", "") for n in "12"]
    window.events.set_game_data(None, tracks, {}, {}, {})
    window.events.load(window.config, save_dir)
    (item,) = group(window, 1)
    window.events.tree.setCurrentItem(item)
    assert window.events.page.title.text() == "Test Cup"
    assert window.events.cups_page.editor.lines["description"].text() == "Text"
    assert window.events.page.table.item(0, 1).data(LAYOUT) == "L1"
    assert not shown(window.events.loops_page.use_button, window.events)
    show_tracks(window, "", 1)
    assert window.events.page.table.rowCount() == 2
    assert window.events.tracks_page.shown_track == tracks[1]
    assert "Id: track10_2" in window.events.tracks_page.about.text()


def test_points_by_position(window, cups, save_dir, monkeypatch):
    editor = cups.cups_page.editor
    assert editor.points.text() == "30, 27, 25, 20, 19 … (23 positions)"
    answers = []

    def answer(dialog):
        answers.pop(0)(dialog)
        return True

    monkeypatch.setattr(PointsDialog, "exec", answer)
    answers.append(lambda dialog: None)
    choose(editor.point_presets, "Edit points…")
    assert not window.dirty
    answers.append(lambda dialog: dialog.show_points([3, 2, 1]))
    choose(editor.point_presets, "Edit points…")
    assert editor.points.text() == "3, 2, 1"
    window.foot.save_button.click()
    saved = saved_cups(save_dir)[0]["race settings"][0]["point distribution"]
    assert saved == "3;2;1" + ";0" * 21
    answers.append(lambda dialog: dialog.presets.actions()[0].trigger())  # Default
    choose(editor.point_presets, "Edit points…")
    assert editor.points.text().startswith("30, 27")
    cups.cups.set(0, "points", "3;2;1")  # the last number goes on
    editor.show_points()
    assert editor.points.text() == "3, 2, 1, 1, 1 … (24 positions)"
    answers.append(lambda dialog: None)
    choose(editor.point_presets, "Edit points…")
    assert cups.cups.get(0, "points") == "3;2;1"
    answers.append(lambda dialog: dialog.show_points([3, 2, 1]))
    choose(editor.point_presets, "Edit points…")
    assert cups.cups.get(0, "points") == "3;2;1" + ";0" * 21
    cups.cups.set(0, "points", "3,2,1")
    window.refresh()
    assert "points must be" in window.foot.changes.text()
    answers.append(lambda dialog: None)
    choose(editor.point_presets, "Edit points…")
    assert editor.points.text() == "None" and "points must be" not in window.foot.changes.text()


def test_edit_the_races_of_a_cup(window, cups, save_dir, monkeypatch):
    race_button = cups.loops_page.editor.remove_button
    cup_button = cups.cups_page.edit_races_button
    assert not shown(race_button, cups) and shown(cup_button, cups)
    cups.cups_page.edit_races_button.click()
    assert cups.loops_page.shown_loop == "default_loop" and not window.dirty
    assert shown(race_button, cups) and not shown(cup_button, cups)
    race = {"level": [{"level id": "track05_1"}], "rules": [{"laps": 7}], "bot count": 0}
    shipped = save_dir / "server/data/property/settings/cup"
    shipped.mkdir(parents=True)
    (shipped / "speed.becl").write_text(json.dumps({"events": [race, race]}), "utf-8")
    cups.server_dir = save_dir / "server"
    cups.cups.set(1, "loop", "data/property/settings/cup/speed.becl")
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("", False))
    cups.tree.setCurrentItem(group(window, 1)[1])
    cups.cups_page.edit_races_button.click()
    assert cups.cups_page.shown_cup == 1 and len(cups.cups.items) == 2  # cancelled
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("fast", True))
    cups.cups_page.edit_races_button.click()
    assert cups.loops_page.shown_loop == "fast" and cups.page.table.rowCount() == 2
    cups.page.table.selectRow(0)
    cups.loops_page.editor.remove_button.click()
    cups.tree.setCurrentItem(group(window, 1)[1])
    assert cups.page.table.rowCount() == 1  # not saved yet
    window.foot.save_button.click()
    assert saved_cups(save_dir)[1]["event loop"] == "fast.becl"
    assert len(json.loads((save_dir / "fast.becl").read_text("utf-8"))["events"]) == 1
    assert len(json.loads((shipped / "speed.becl").read_text("utf-8"))["events"]) == 2


def test_files_written_by_a_running_server_are_read(window, cups, save_dir, processes):
    path = save_dir / "server_cup_config.ccnl"
    text = path.read_text("utf-8")
    path.write_text('{"cups": []}', "utf-8")
    window.reload()
    processes.append((5, [SERVER]))
    window.poll()
    assert cups.cup_group.childCount() == 0
    path.write_text(text, "utf-8")
    window.poll()
    assert cups.cup_group.childCount() == 2


def test_edit_cup(window, cups, save_dir, monkeypatch):
    expected = saved_cups(save_dir)
    editor = cups.cups_page.editor
    assert editor.rule.text() == "All cars except"
    assert [button.text() for button in editor.car_buttons.values()] == ["Bus ×", "Slayer ×"]
    assert not window.dirty
    editor.lines["name"].textEdited.emit("Uno")
    editor.numbers["multiplier"].setValue(2)
    editor.bots_score.setChecked(False)
    editor.order.setCurrentIndex(editor.order.findData("last race"))
    editor.car_buttons["car01"].click()
    assert list(editor.car_buttons) == ["bus"]

    def add_hornet(dialog):
        dialog.box.cars.item(2).setCheckState(Qt.CheckState.Checked)
        return True

    monkeypatch.setattr(CarsDialog, "exec", add_hornet)
    choose(editor.car_presets, "Choose cars…")
    assert group(window, 1)[0].text(0) == "Uno"
    window.foot.save_button.click()
    expected[0]["cup name"] = "Uno"
    expected[0]["race settings"][0].update(
        {"last race multiplier": 2, "flags": "no points for bots", "start order": "last race"}
    )
    expected[0]["car restriction"] = [
        {"allowed car type": "bus", "flags": "reverse rule"},
        {"allowed car type": "car02", "flags": "reverse rule"},
    ]
    assert saved_cups(save_dir) == expected
    assert window.events.cups_page.shown_cup == 0


def test_unknown_car_rules_are_kept(window, cups):
    rules = cups.cups.items[0]["car restriction"]
    rules[0]["flags"] = "disallow class a"
    cups.cups_page.show_cup(0)
    assert cups.cups_page.editor.cars_button.isHidden()
    assert "kept" in cups.cups_page.editor.rule.text()
    cups.cups_page.editor.numbers["best_lap"].setValue(3)
    assert cups.cups.items[0]["car restriction"] is rules


def test_reorder_add_remove_cups(window, cups, save_dir):
    names = lambda: [item.text(0) for item in group(window, 1)]  # noqa: E731
    press(cups.tree, Qt.Key.Key_Up)
    assert names() == ["One", "Two"]
    press(cups.tree, Qt.Key.Key_Down)
    assert names() == ["Two", "One"] and cups.cups_page.shown_cup == 1
    cups.new_cup_button.click()
    assert names() == ["Two", "One", "New cup"] and cups.cups_page.shown_cup == 2
    for _ in range(3):
        cups.cups_page.remove_action.trigger()
    assert names() == [] and cups.cups_page.side.isHidden()
    cups.new_cup_button.click()
    assert cups.cups.cars(0) == ("all", set())
    assert window.foot.changes.text().startswith("Cannot save. New cup has no races yet.")
    loop = cups.cups_page.editor.loop
    loop.setCurrentIndex(loop.findData("default_loop.becl"))
    window.foot.save_button.click()
    (cup,) = saved_cups(save_dir)
    assert cup["cup name"] == "New cup" and "bbmeta" not in cup


def test_drag_a_cup(window, cups):
    window.tabs.setCurrentWidget(cups)
    QApplication.processEvents()
    first, second = (cups.tree.visualItemRect(item).center() for item in group(window, 1))
    drag(cups.tree, first, second + QPoint(0, 5))
    assert [item.text(0) for item in group(window, 1)] == ["Two", "One"]
    assert cups.cups_page.shown_cup == 1 and window.dirty
    QTest.keyClick(cups.tree, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
    assert [item.text(0) for item in group(window, 1)] == ["One", "Two"]


def test_start_and_end_cup(window, cups, processes, monkeypatch):
    commands = []
    monkeypatch.setattr(control, "send", lambda folder, text: commands.append(text))
    assert cups.cups_page.start_button.isHidden()
    processes.append((5, [SERVER]))
    window.poll()
    cups.tree.setCurrentItem(group_item(window, 1))
    assert cups.cups_page.start_button.isHidden()  # the list of all cups
    cups.tree.setCurrentItem(group(window, 1)[1])
    assert not cups.cups_page.start_button.isHidden()
    cups.cups_page.start_button.click()
    wait_until(lambda: commands == ["cup start 2"])
    wait_until(lambda: not window.commands.changing)
    cups.cups_page.end_button.click()
    wait_until(lambda: commands[1:] == ["cup abandon"])
    wait_until(lambda: not window.commands.changing)


def test_config_vanishes_while_a_cup_is_shown(window, save_dir):
    cups = {"cups": [{"cup name": "A", "event loop": "other.becl"}]}
    (save_dir / "server_cup_config.ccnl").write_text(json.dumps(cups), "utf-8")
    window.reload()
    window.events.tree.setCurrentItem(window.events.find("cup 0"))
    text = (save_dir / FIXTURE.name).read_text("utf-8")
    (save_dir / FIXTURE.name).unlink()
    window.poll()
    assert "is missing" in window.notice.text()
    (save_dir / FIXTURE.name).write_text(text, "utf-8")
    window.poll()
    assert window.events.cups_page.shown_cup == 0 and "is missing" not in window.notice.text()


@pytest.mark.parametrize(
    "reason, shown",
    [
        ("Invalid cup index", "Invalid cup index"),
    ],
)
def test_refused_cup_is_shown(window, errors, monkeypatch, reason, shown):
    answers = ["22:04:26.355: Cup started.", f"Server Error: {reason}\nFailed to start a new cup"]
    monkeypatch.setattr(control, "send", lambda folder, text: answers.pop(0))
    window.commands.change(["cup start 2"], {})
    wait_until(lambda: not window.commands.changing)
    assert not errors
    window.commands.change(["cup start 2"], {})
    wait_until(lambda: errors)
    assert shown in errors[0]


def answer_with(monkeypatch, name):
    """Press this button in the question about the cups, and note which were there."""
    offered = []

    def run(box):
        buttons = {button.text().replace("&", ""): button for button in box.buttons()}
        offered.append(list(buttons))
        buttons[name].click()

    monkeypatch.setattr(QMessageBox, "exec", run)
    return offered


def test_import_cups(window, cups, save_dir, chosen, monkeypatch):
    files, folder, messages = chosen
    cup_file = save_dir / "server_cup_config.ccnl"
    before = cup_file.read_bytes()
    entries = [{"cup name": "Theirs", "event loop": "fast.becl"},
               {"cup name": "Lost", "event loop": "gone.becl"}]
    (folder / "friend.ccnl").write_text(json.dumps({"cups": entries}), "utf-8")
    (folder / "fast.becl").write_text('{"events": []}', "utf-8")
    files.append(folder / "friend.ccnl")
    button = cups.cups_page.import_button
    cups.tree.setCurrentItem(group_item(window, 1))
    answer_with(monkeypatch, "Cancel")
    button.click()
    assert len(cups.cups.items) == 2 and not window.dirty and not messages
    assert not (save_dir / "fast.becl").exists()

    offered = answer_with(monkeypatch, "Add to mine")
    button.click()
    assert set(offered[0]) == {"Add to mine", "Replace mine", "Cancel"}
    assert [cup["cup name"] for cup in cups.cups.items] == ["One", "Two", "Theirs", "Lost"]
    assert cups.cups_page.shown_cup == 2 and "fast" in cups.loop_items and window.dirty
    assert "gone.becl" in messages[0] and cup_file.read_bytes() == before
    window.reload()
    assert len(cups.cups.items) == 2 and (save_dir / "fast.becl").exists()

    cups.tree.setCurrentItem(group_item(window, 1))
    answer_with(monkeypatch, "Replace mine")
    button.click()
    window.foot.save_button.click()
    saved = json.loads(cup_file.read_text("utf-8"))["cups"]
    assert [cup["cup name"] for cup in saved] == ["Theirs", "Lost"] and not window.dirty

    many = [{"cup name": str(n), "event loop": "fast.becl"} for n in range(MAX_CUPS)]
    (folder / "friend.ccnl").write_text(json.dumps({"cups": many}), "utf-8")
    offered = answer_with(monkeypatch, "Cancel")
    cups.tree.setCurrentItem(group_item(window, 1))
    button.click()
    assert "Add to mine" not in offered[0] and len(offered[0]) == 2


def test_import_loops_and_cups_together(window, cups, save_dir, chosen, monkeypatch):
    files, folder, _ = chosen
    (save_dir / "fast.becl").write_text('{"events": []}', "utf-8")
    window.reload()
    race = {"level": [{"level id": "track01_1"}]}
    (folder / "fast.becl").write_text(json.dumps({"events": [race]}), "utf-8")
    entry = {"cup name": "Theirs", "event loop": "fast.becl"}
    (folder / "friend.ccnl").write_text(json.dumps({"cups": [entry]}), "utf-8")
    files += [folder / "friend.ccnl", folder / "fast.becl"]
    monkeypatch.setattr(QInputDialog, "getText", lambda *_, text: ("theirs", True))
    answer_with(monkeypatch, "Add to mine")
    window.events.import_files()
    events = window.events
    assert events.cups.get(2, "loop") == "theirs.becl" and "fast_2" not in events.loop_items


def test_cups_from_the_page_and_its_menu(window, cups):
    page = window.events.cups_page
    window.events.tree.setCurrentItem(window.events.cup_group)
    before = len(window.events.cups.items)
    page.new_button.click()
    assert len(window.events.cups.items) == before + 1 and page.shown_cup == before
    name = window.events.cups.get(before, "name")
    assert page.move_actions[-1].isEnabled() and not page.move_actions[1].isEnabled()
    page.move_actions[-1].trigger()
    assert page.shown_cup == before - 1
    assert window.events.cups.get(before - 1, "name") == name
    assert page.move_actions[1].isEnabled()


def test_a_cup_with_too_many_races_is_named(window, cups, save_dir, chosen, monkeypatch):
    files, folder, messages = chosen
    race = {"level": [{"level id": "track01_1"}]}
    for name, count in (("long", 45), ("short", 44)):
        (folder / f"{name}.becl").write_text(json.dumps({"events": [race] * count}), "utf-8")
    entries = [{"cup name": name, "event loop": f"{name}.becl"} for name in ("long", "short")]
    (folder / "two.ccnl").write_text(json.dumps({"cups": entries}), "utf-8")
    files.append(folder / "two.ccnl")
    answer_with(monkeypatch, "Add to mine")
    cups.import_files()
    (message,) = messages
    assert message.startswith("long: ") and "45 races" in message and "short" not in message
    page = cups.cups_page
    assert page.shown_cup == len(cups.cups.items) - 2 and "45 races" in page.text.text()
    cups.tree.setCurrentItem(cups.cup_group.child(page.shown_cup + 1))
    assert not page.text.text()


def test_a_cup_without_races_is_named(window, cups, save_dir):
    (save_dir / "none.becl").write_text('{"events": []}', "utf-8")
    window.tabs.setCurrentWidget(cups)
    cups.tree.setCurrentItem(cups.cup_group.child(0))
    cups.cups.set(0, "loop", "none.becl")
    cups.cups_page.cup_edited()
    assert "has no races" in cups.cups_page.text.text()
    (save_dir / "none.becl").write_text("no", "utf-8")
    cups.cups_page.cup_edited()
    assert "cannot be read" in cups.cups_page.text.text()
    window.reload()


def many_races(save_dir, name, count):
    event = {"level": [{"level id": "track01_1"}], "rules": [{"laps": 3}]}
    (save_dir / name).write_text(json.dumps({"events": [event] * count}), "utf-8")


def test_cups_that_the_server_may_refuse_are_marked(window, styled, cups, save_dir):
    many_races(save_dir, "other.becl", 45)
    window.tabs.setCurrentWidget(cups)
    window.refresh()
    one, two = cups.cup_group.child(0), cups.cup_group.child(1)
    assert one.icon(0).isNull() and not two.icon(0).isNull()
    assert "45 races" in two.toolTip(0) and two.text(0) == "Two"
    many_races(save_dir, "other.becl", 44 + 0)
    os.utime(save_dir / "other.becl", (1, 1))
    window.refresh()
    assert two.icon(0).isNull()
    (save_dir / "other.becl").unlink()
    window.refresh()
    assert not two.icon(0).isNull() and "missing" in two.toolTip(0)


def main_buttons(window):
    """The orange ones in the foot."""
    foot = window.foot.apply_button, window.foot.save_button
    return [button.text() for button in foot if button.objectName() == "primary"]


def test_a_refused_cup_is_named_and_opened(window, cups, console, save_dir, errors):
    answers, _ = console
    many_races(save_dir, "other.becl", 663)
    window.tabs.setCurrentWidget(cups)
    cups.cups_page.editor.lines["name"].textEdited.emit("Uno")
    window.foot.save_button.click()
    assert window.foot.changes.property("tone") == "warn"
    assert "Saved, but" in window.foot.changes.text()
    answers["cup reload"] = (
        "Failed to load cup config.\nServer Error: Cup config list 'x': Cup 2, "
        "event loop 'C:\\a\\other.becl' has too many events!"
    )
    window.tabs.setCurrentIndex(3)
    window.foot.apply_button.click()
    wait_until(lambda: errors)
    assert "because of Two" in errors[0]
    assert main_buttons(window) == ["Apply now"]
    assert "663 races" in errors[0] and "Up to 44" in errors[0]
    assert window.tabs.currentWidget() is cups and cups.cups_page.shown_cup == 1
    assert window.foot.changes.property("tone") == "bad"
    assert "because of Two" in window.foot.changes.text()
    cups.cups_page.editor.lines["name"].textEdited.emit("Dos")
    assert window.foot.apply_button.text() == "Save and apply"
    assert window.foot.changes.property("tone") == "warn"
    answers["cup reload"] = "Cup config reloaded."
    window.foot.apply_button.click()
    wait_until(lambda: window.foot.apply_button.isHidden())
    assert "Applied. The server has the new cups." in window.foot.changes.text()
    assert window.foot.changes.property("tone") == "good" and len(errors) == 1


@pytest.mark.parametrize("path", ["//host/share/x.becl", r"\\host\share\x.becl", "../x.becl", "/x"])
def test_no_look_at_paths_outside_the_folders(window, cups, monkeypatch, path):
    """On Windows a look at a path on another computer tells it who the user is."""
    seen, real = [], Path.stat
    monkeypatch.setattr(Path, "stat", lambda self, **how: seen.append(str(self)) or real(self))
    events = window.events
    events.cups.set(0, "loop", path)
    events.tree.setCurrentItem(events.cup_group.child(0))
    events.cups_restructured(0)
    window.refresh()
    assert seen and not any("host" in each or ".." in each or each == "/x" for each in seen)
    assert "not in the save folder" in events.page.text.text()
    assert events.cups_page.edit_races_button.isHidden()


def test_a_car_that_is_no_text(window, cups, save_dir):
    path = save_dir / "server_cup_config.ccnl"
    data = json.loads(path.read_text("utf-8"))
    data["cups"][0]["car restriction"] = [{"allowed car type": None, "flags": ""}]
    path.write_text(json.dumps(data), "utf-8")
    window.reload()
    window.events.tree.setCurrentItem(window.events.cup_group.child(0))
    assert window.events.cups.cars(0) is None
    assert "cannot be edited here" in window.events.cups_page.editor.rule.text()


@pytest.mark.parametrize(
    "rules, can_edit", [((ALL, set()), False), ((ONLY, {"a"}), True), (None, False)]
)
def test_cars_can_be_ticked_only_under_a_rule(window, rules, can_edit):
    dialog = CarsDialog(window, rules, {"a": "A"})
    assert dialog.box.cars.isEnabled() == can_edit


@pytest.mark.parametrize("count, text", [(1, "1 cup"), (2, "2 cups")])
def test_an_import_says_how_many_cups(window, cups, save_dir, tmp_path, monkeypatch, count, text):
    data = json.loads((save_dir / "server_cup_config.ccnl").read_text("utf-8"))
    path = tmp_path / "theirs.ccnl"
    path.write_text(json.dumps({"cups": data["cups"][:count]}), "utf-8")
    monkeypatch.setattr(window.events, "ask_replace", lambda *_: False)
    assert window.events.import_cups(path, {}, [])[0] == f"{text} (not saved yet)"


def test_a_file_without_cups(window, cups, chosen, monkeypatch):
    files, folder, messages = chosen
    monkeypatch.setattr(cups, "ask_replace", lambda *_: None)
    (folder / "none.ccnl").write_text('{"cups": []}', "utf-8")
    files.append(folder / "none.ccnl")
    cups.import_files()
    assert "none.ccnl was not imported: it has no cups." in messages[0]


def test_the_question_about_imported_cups(window, cups, monkeypatch):
    asked = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: asked.append(box.text()))
    cups.ask_replace("a", 1)
    cups.ask_replace("a", 2)
    cups.ask_replace("a", MAX_CUPS)
    assert "a has 1 cup, and you have 2." in asked[0] and "at most" not in asked[0]
    assert "a has 2 cups," in asked[1]
    assert f"The server takes {MAX_CUPS} at most" in asked[2]


def test_an_empty_car_rule_can_be_changed(cups):
    cups.cups.items[0]["car restriction"] = None
    cups.cups.set_cars(0, "only", {"bus"})
    assert cups.cups.cars(0) == ("only", {"bus"})
