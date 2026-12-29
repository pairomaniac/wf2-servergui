import zipfile

import pytest
from helpers import choose, names
from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QInputDialog,
    QMessageBox,
    QPushButton,
)

from wf2_servergui.core import (
    presets,
)
from wf2_servergui.core.cars import ALL, EXCEPT, ONLY
from wf2_servergui.ui import generator_dialog
from wf2_servergui.ui.car_rules import CarsDialog
from wf2_servergui.ui.points_dialog import PointsDialog
from wf2_servergui.ui.presets import stored
from wf2_servergui.ui.race_table import RULES


def test_presets_of_a_race(window, editing, monkeypatch, errors):
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: (" Hard & fast ", True))
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Yes)
    editor, loop = editing.loops_page.editor, editing.loops["default_loop"]
    assert names(editor.presets) == ["Default", "Save as preset…"]
    track = loop.get(0, "track")
    editor.numbers["bots"].setValue(3)
    editor.numbers["laps"].setValue(7)
    loop.set_cars(0, ONLY, {"bus"})
    loop.set(0, "flags", "disable tuning | new thing")
    choose(editor.presets, "Save as preset…")
    assert "Preset Hard & fast is saved: 7 laps" in window.foot.changes.text()
    choose(editor.presets, "Default")
    assert loop.get(0, "bots") == 8 and loop.get(0, "laps") == 3 and loop.cars(0) == (ALL, set())
    assert "new thing" in loop.get(0, "flags") and "tuning" not in loop.get(0, "flags")
    editing.loops_page.table.selectRow(1)
    other = loop.get(1, "track")
    choose(editor.presets, "Hard && fast")
    assert loop.get(1, "bots") == 3 and loop.cars(1) == (ONLY, {"bus"})
    assert editor.numbers["bots"].value() == 3 and "disable tuning" in loop.get(1, "flags")
    assert (loop.get(0, "track"), loop.get(1, "track")) == (track, other)
    assert loop.get(1, "laps") == 7
    assert "Hard & fast is used here: 7 laps" in window.foot.changes.text()
    assert "3 bots" in window.foot.changes.toolTip() and "only bus" in window.foot.changes.toolTip()
    editor.presets.aboutToShow.emit()
    editor.presets.remove_menu.actions()[0].trigger()
    assert names(editor.presets) == ["Default", "Save as preset…"] and not errors
    window.reload()


def test_presets_of_points_and_cars(window, monkeypatch):
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("Mine", True))
    dialog = PointsDialog(window, [5, 4])
    choose(dialog.presets, "Save as preset…")
    choose(dialog.presets, "Default")
    assert dialog.points()[0] == 30
    choose(PointsDialog(window, [1]).presets, "Default")
    choose(dialog.presets, "Mine")
    assert dialog.points()[:3] == [5, 4, 0]
    dialog = CarsDialog(window, (ONLY, {"bus"}), {"bus": "Bus", "car01": "Slayer"})
    assert names(dialog.presets) == ["Default", "Save as preset…"]  # those of the points are apart
    choose(dialog.presets, "Save as preset…")
    choose(dialog.presets, "Default")
    assert dialog.box.rules() == (ALL, set())
    choose(dialog.presets, "Mine")
    assert dialog.box.rules() == (ONLY, {"bus"})


def test_the_preset_in_use_is_named(window, editing, monkeypatch):
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("Mine & yours", True))
    dialog = PointsDialog(window, [50, 20])
    button = next(each for each in dialog.findChildren(QPushButton) if each.menu())
    width = button.width()
    assert button.text() == "Presets"
    choose(dialog.presets, "Save as preset…")
    assert button.text() == "Preset: Mine && yours" and button.toolTip() == "Mine & yours"
    dialog.presets.aboutToShow.emit()
    ticked = [action.text() for action in dialog.presets.actions() if action.isChecked()]
    assert ticked == ["Mine && yours"]
    dialog.boxes[1].setValue(21)
    assert button.text() == "Presets"
    choose(dialog.presets, "Default")
    assert button.text() == "Preset: Default" and button.width() == width
    dialog = CarsDialog(window, (ALL, set()), {"bus": "Bus"})
    button = next(each for each in dialog.findChildren(QPushButton) if each.menu())
    assert button.text() == "Preset: Default"
    dialog.box.rule.setCurrentIndex(dialog.box.rule.findData(ONLY))
    dialog.box.cars.item(0).setCheckState(Qt.CheckState.Checked)
    assert button.text() == "Presets"

    editor = editing.loops_page.editor
    choose(editor.presets, "Default")
    assert editor.preset_button.text() == "Default"
    editor.numbers["bots"].setValue(3)
    assert editor.preset_button.text() == "Custom"
    window.reload()


@pytest.mark.parametrize(
    "kind, preset, now, found",
    [
        ("points", [5, 4], [5, 4, 0, 0], True),
        ("points", [5, 4], [5, 0, 4], False),
        ("cars", (ALL, set()), (ALL, {"bus"}), True),
        ("cars", (ONLY, {"bus"}), (EXCEPT, {"bus"}), False),
        ("race", {"damage": ""}, {"damage": "normal", "bots": 1}, True),
        ("race", {"flags": ""}, {"flags": "new thing"}, True),
        ("race", {"flags": ""}, {"flags": "disable tuning"}, False),
        ("race", {"bots": 1}, {}, False),
    ],
)
def test_same_preset(kind, preset, now, found):
    assert presets.same(kind, preset, now) == found


def test_preset_names_on_buttons_and_in_the_list(window, cups, monkeypatch):
    events, page = window.events, window.events.loops_page
    events.tree.setCurrentItem(events.loop_items["default_loop"])
    editor, loop, table = page.editor, page.loop(), page.table

    def rules():
        return table.item(0, 1).data(RULES)

    loop.set_cars(0, EXCEPT, {"bus", "van"})
    loop.set(0, "flags", "disable tuning")
    events.edited()
    page.select_race()
    before = rules()
    assert "2 cars banned" in before and editor.cars_button.text() == "All but 2 cars"
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("Slow & old", True))
    dialog = CarsDialog(window, loop.cars(0), {"bus": "Bus", "van": "Van"})
    choose(dialog.presets, "Save as preset…")  # shows at once, also behind the window
    assert editor.cars_button.text() == "Slow && old"
    assert "All but 2 cars" in editor.cars_button.toolTip()
    assert rules() == before.replace("2 cars banned", "Slow & old")
    assert "2 cars banned" in table.item(0, 1).toolTip()

    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("Friday", True))
    choose(editor.presets, "Save as preset…")
    assert rules().startswith("Friday: Slow & old")
    editor.numbers["bots"].setValue(editor.numbers["bots"].value() + 1)
    assert rules().startswith("Slow & old")
    choose(editor.presets, "Default")
    assert rules() == "" and editor.cars_button.text() == "All cars"
    window.reload()

    presets.save("points", "Winner takes it all and nobody else gets any", [50])
    window.events.tree.setCurrentItem(window.events.cup_group.child(0))
    cup = window.events.cups_page.editor
    assert cup.points_button.text() == "Default"
    window.events.cups.set_points(0, [50, 0])
    cup.show_points()
    assert cup.points_button.text().startswith("Winner takes")
    window.events.cups.set_points(0, [49])
    cup.show_points()
    assert cup.points_button.text() == "Custom"
    window.reload()


def test_presets_go_out_and_come_in(window, editing, tmp_path, monkeypatch, chosen):
    presets.save("points", "Mine", [3])
    target = tmp_path / "out.zip"
    monkeypatch.setattr(
        QMessageBox, "question", lambda *_: QMessageBox.StandardButton.No
    )
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(target), ""))
    window.folder.export_config()
    with zipfile.ZipFile(target) as archive:
        archive.extractall(tmp_path / "out")
    presets.delete("points", "Mine")
    chosen[0].append(tmp_path / "out/wf2-servergui/presets.json")
    editing.import_files()
    assert presets.read("points") == {"Mine": [3]}
    assert "the preset Mine" in window.foot.changes.text()


def test_a_preset_is_replaced_only_after_a_yes(window, cups, monkeypatch):
    presets.save("race", "Mine", {"laps": 9})
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("Mine", True))
    answers = [QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, "question", lambda *_: answers.pop(0))
    cups.tree.setCurrentItem(cups.loop_items["default_loop"])
    cups.loops_page.table.selectRow(0)
    menu = cups.loops_page.editor.presets
    choose(menu, "Save as preset…")
    assert presets.read("race")["Mine"] == {"laps": 9}
    choose(menu, "Save as preset…")
    assert presets.read("race")["Mine"] != {"laps": 9} and not answers


def test_an_empty_damage_is_normal():
    assert generator_dialog.same("damage", "", "normal")
    assert not generator_dialog.same("damage", "", "wrecker")
    assert not generator_dialog.same("flags", "", "normal")


def test_a_preset_for_the_selected_races(window, editing):
    presets.save("race", "Long", presets.RULES | {"laps": 9, "bots": 4})
    page, loop = editing.loops_page, editing.loops_page.loop()
    editor, table = page.editor, page.table
    tracks = [loop.get(row, "track") for row in range(3)]
    loop.set(2, "laps", 5)
    table.selectAll()
    assert editor.preset_button.isEnabled() and editor.preset_button.text() == "Mixed"
    editor.presets.aboutToShow.emit()  # they differ, so there is nothing to save
    save = next(each for each in editor.presets.actions() if each.text() == "Save as preset…")
    assert not save.isEnabled()
    choose(editor.presets, "Long")
    assert [loop.get(row, "laps") for row in range(3)] == [9, 9, 9]
    assert [loop.get(row, "track") for row in range(3)] == tracks
    assert page.selected_races() == [0, 1, 2] and editor.heading.text() == "3 races"
    assert editor.preset_button.text() == "Long"
    assert "Long is used in 3 races" in window.foot.changes.text()
    index = table.model().index(1, 0)
    flag = QItemSelectionModel.SelectionFlag
    table.selectionModel().select(index, flag.Deselect | flag.Rows)
    choose(editor.presets, "Default")  # two that are not beside each other
    assert [loop.get(row, "laps") for row in range(3)] == [3, 9, 3]
    assert page.selected_races() == [0, 2]
    choose(editor.presets, "Long")
    table.selectRow(1)
    choose(editor.presets, "Default")
    assert [loop.get(row, "laps") for row in range(3)] == [9, 3, 9]
    assert editor.preset_button.text() == "Default"
    assert "Default is used here" in window.foot.changes.text()
    table.selectRow(0)
    assert editor.preset_button.text() == "Long"
    presets.delete("race", "Long")
    stored.changed.emit()
    assert editor.preset_button.text() == "Custom"


def test_allowed_cars_for_the_selected_races(window, editing):
    presets.save("cars", "No buses", (EXCEPT, {"bus"}))
    page, loop = editing.loops_page, editing.loops_page.loop()
    editor = page.editor
    editor.car_names = {"bus": "Bus", "van": "Van"}
    loop.set_cars(1, ONLY, {"van"})
    page.table.selectAll()
    assert editor.cars_button.isEnabled() and editor.cars_button.text() == "Mixed"
    assert not editor.venue_field.isEnabled() and editor.numbers["laps"].isEnabled()
    choose(editor.car_presets, "No buses")
    assert [loop.cars(row) for row in range(3)] == [(EXCEPT, {"bus"})] * 3
    assert page.selected_races() == [0, 1, 2] and editor.cars_button.text() == "No buses"
    assert "No buses is used in 3 races: All but Bus" in window.foot.changes.text()
    page.table.selectRow(1)
    assert editor.venue_field.isEnabled()
    choose(editor.car_presets, "Default")
    assert loop.cars(1) == (ALL, set()) and loop.cars(0) == (EXCEPT, {"bus"})
    assert editor.cars_button.text() == "All cars"


def test_unknown_car_rules_stay_when_a_preset_is_used(window, editing):
    presets.save("cars", "No buses", (EXCEPT, {"bus"}))
    page, loop = editing.loops_page, editing.loops_page.loop()
    unknown = [{"allowed car type": "car01", "flags": "new flag"}]
    loop.items[1]["car restriction"] = unknown
    page.table.selectRow(1)
    assert not page.editor.cars_button.isEnabled()
    page.table.selectAll()
    choose(page.editor.car_presets, "No buses")
    assert loop.items[1]["car restriction"] is unknown and loop.cars(2) == (EXCEPT, {"bus"})


def test_presets_of_a_cup_are_used_at_once(window, cups):
    presets.save("points", "Winner", [50])
    presets.save("cars", "No buses", (EXCEPT, {"bus"}))
    presets.save("cars", "Nothing ticked", (ONLY, set()))
    editor = cups.cups_page.editor
    choose(editor.point_presets, "Winner")
    assert cups.cups.points(0)[:3] == [50, 0, 0] and editor.points.text() == "50"
    assert "Winner is used here: 50" in window.foot.changes.text()
    choose(editor.car_presets, "No buses")
    assert cups.cups.cars(0) == (EXCEPT, {"bus"}) and editor.cars_button.text() == "No buses"
    assert list(editor.car_buttons) == ["bus"] and window.dirty
    choose(editor.car_presets, "Default")
    assert cups.cups.cars(0) == (ALL, set()) and editor.rule.isHidden()


def test_rename_a_preset(window, editing, monkeypatch):
    names, refused = ["Fast"], []
    monkeypatch.setattr(QInputDialog, "getText", lambda *_, **__: (names[0], True))
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: refused.append(args[2]))
    editor = editing.loops_page.editor
    editor.numbers["laps"].setValue(9)
    editor.presets.save()
    names[0] = "Quick & short"
    editor.presets.fill()
    (action,) = editor.presets.rename_menu.actions()
    action.trigger()
    assert list(presets.read("race")) == ["Quick & short"] and not refused
    assert editor.preset_button.text() == "Quick && short"
    names[0] = "default"
    editor.presets.rename("Quick & short")
    assert "always there" in refused[0] and list(presets.read("race")) == ["Quick & short"]
