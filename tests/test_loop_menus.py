"""Right-click menus, renaming an event loop and what a cup says about its races."""

import pytest
from helpers import SERVER, group, stored
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from wf2_servergui.core.cups import CupFile, rename_loop
from wf2_servergui.core.files import SaveRefused
from wf2_servergui.core.server_config import ServerConfig


def entries(menu):
    menu.fill()
    return {action.text(): action for action in menu.actions()}


@pytest.fixture
def named(monkeypatch):
    """The name that is typed, and what was refused."""
    refused, name = [], ["races"]
    monkeypatch.setattr(QInputDialog, "getText", lambda *_, **__: (name[0], True))
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: refused.append(args[2]))
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Yes)
    return name, refused


def test_menu_of_races(window, editing):
    page = editing.loops_page
    page.select_races([1, 2], 1)
    menu = entries(page.context_menu)
    assert list(menu) == ["Duplicate", "Add to", "Make a cup…", "Delete"]
    menu["Delete"].trigger()
    assert len(page.loop().items) == 1


def test_settings_of_several_races_in_a_small_window(window, editing):
    window.tabs.setCurrentWidget(editing)
    window.resize(720, 540)
    QApplication.processEvents()
    page = editing.loops_page
    assert page.compact
    page.select_races([0, 1], 0)
    entries(page.context_menu)["Settings"].trigger()
    assert page.opened and page.editor.isVisible() and page.editor.heading.text() == "2 races"


def test_no_menu_without_a_selected_race(window, editing):
    editing.page.table.clearSelection()
    assert not entries(editing.loops_page.context_menu)


def test_a_right_click_selects_the_race_but_keeps_several(window, editing):
    window.tabs.setCurrentWidget(editing)
    page = editing.loops_page
    middle = lambda row: page.table.visualRect(page.table.model().index(row, 1)).center()  # noqa: E731
    right = Qt.MouseButton.RightButton
    page.select_races([0, 1], 0)
    QTest.mouseClick(page.table.viewport(), right, pos=middle(1))
    assert page.selected_races() == [0, 1]
    QTest.mouseClick(page.table.viewport(), right, pos=middle(2))
    assert page.selected_races() == [2]
    page.context_menu.open(middle(2))
    assert page.context_menu.isVisible() and page.context_menu.actions()
    page.context_menu.hide()
    page.context_menu.open(QPoint(5, page.table.viewport().height() - 2))  # below the races
    assert not page.context_menu.isVisible()


def test_menus_of_the_list(window, editing):
    loop = entries(editing.context_menu)
    assert {"Rename…", "Duplicate…", "Shuffle", "Generate…", "Split into cups…"} <= loop.keys()
    assert "Use this" not in loop and loop["Rename…"].isEnabled()
    editing.tree.setCurrentItem(editing.loop_group)
    assert list(entries(editing.context_menu)) == ["New event loop…", "Generate…", "Import…"]
    editing.cups_page.new_cup()
    cup = entries(editing.context_menu)
    assert list(cup) == ["Rename…", "Duplicate", "Move up", "Move down", "Delete"]
    assert not cup["Move up"].isEnabled()
    cup["Duplicate"].trigger()
    assert len(group(window, 1)) == 2
    editing.tree.setCurrentItem(editing.cup_group)
    assert "New cup" in entries(editing.context_menu)
    editing.open_tracks()
    assert not entries(editing.context_menu)


def test_rename_goes_to_the_cups_and_the_settings(window, editing, save_dir, named):
    name, refused = named
    editing.cups_page.new_cup()
    editing.cups.set(0, "loop", "default_loop.becl")
    window.refresh()
    window.foot.save_button.click()
    editing.tree.setCurrentItem(editing.loop_items["default_loop"])
    content = (save_dir / "default_loop.becl").read_bytes()
    editing.loops_page.rename_action.trigger()
    assert not refused and (save_dir / "races.becl").read_bytes() == content
    assert not (save_dir / "default_loop.becl").exists()
    assert CupFile(save_dir).get(0, "loop") == "races.becl"
    assert stored(save_dir)["game server config"][0]["event loop name"] == "races"
    assert editing.loops_page.shown_loop == "races" and not window.dirty
    assert editing.loop_items["races"].text(0) == "races (in use)"
    window.poll()
    assert editing.loops_page.shown_loop == "races" and "default_loop" not in editing.loop_items


def test_rename_refuses_a_name_that_is_taken(window, editing, save_dir, named):
    name, refused = named
    name[0] = "Other"
    editing.loops_page.rename_action.trigger()
    assert "exists already" in refused[0] and (save_dir / "default_loop.becl").exists()
    name[0] = "default_loop"
    editing.loops_page.rename_action.trigger()
    assert len(refused) == 1  # the same name is no change


def test_the_case_of_a_name_can_change(window, editing, save_dir, named):
    name, refused = named
    name[0] = "Default_Loop"
    editing.loops_page.rename_action.trigger()
    assert not refused and [p.name for p in save_dir.glob("[dD]*.becl")] == ["Default_Loop.becl"]


def test_rename_waits_for_a_save_and_for_the_server(window, editing, processes):
    page = editing.loops_page
    page.editor.numbers["laps"].setValue(9)
    assert not page.rename_action.isEnabled() and "Save" in page.rename_action.toolTip()
    window.foot.save_button.click()
    assert page.rename_action.isEnabled()
    processes.append((5, [SERVER]))
    window.poll()
    assert not page.rename_action.isEnabled() and "Stop" in page.rename_action.toolTip()


def test_a_failed_rename_leaves_everything_as_it_was(save_dir):
    (save_dir / "mine.becl").write_text('{"events": [{}]}', "utf-8")
    cups = CupFile(save_dir)
    for loop in ("mine.becl", ""):  # a cup without races cannot be saved
        cups.set(cups.append_default(), "loop", loop)
    before = {path.name: path.read_bytes() for path in save_dir.iterdir() if path.is_file()}
    with pytest.raises(SaveRefused):
        rename_loop(save_dir, "mine", "yours", cups, ServerConfig(save_dir), lambda: False)
    assert before == {p.name: p.read_bytes() for p in save_dir.iterdir() if p.is_file()}


def test_a_rename_that_the_settings_refuse(window, cups, save_dir, named):
    """The cups are saved before the settings, and have to go back."""
    window.config.net["public address"] = "no port"
    before = {path.name: path.read_bytes() for path in save_dir.iterdir() if path.is_file()}
    cups.rename_loop("default_loop")
    assert "host:port" in named[1][0]
    assert before == {p.name: p.read_bytes() for p in save_dir.iterdir() if p.is_file()}
    assert window.config.game["event loop name"] == "default_loop" == cups.active_loop()
    assert cups.cups.get(0, "loop") == "default_loop.becl"


def test_a_cup_tells_about_cars_that_do_not_count(window, editing):
    loop = editing.open("default_loop")
    editing.cups_page.new_cup()
    editing.cups.set(0, "loop", "default_loop.becl")
    note = editing.cups_page.editor.ignored
    editing.cups_page.show_races()
    assert note.isHidden()
    loop.set_cars(0, "only", {"car01"})
    editing.cups_page.show_races()
    assert not note.isHidden() and note.text().startswith("1 race has its own")
    loop.set_cars(1, "except", {"car02"})
    editing.cups_page.show_races()
    assert note.text() == "2 races have their own allowed cars. They do not count in a cup."
    editing.cups_page.editor.write_cars("only", {"car01"})  # the same as the first race's
    assert note.text().startswith("1 race")


def test_grey_entries_say_why(window, editing, processes, save_dir):
    page, cups = editing.loops_page, editing.cups_page
    page.editor.numbers["laps"].setValue(9)
    for action in (page.copy_action, page.rename_action):
        assert not action.isEnabled() and "Save" in action.toolTip()
    window.foot.save_button.click()
    assert page.copy_action.isEnabled() and "Save" not in page.copy_action.toolTip()
    while not editing.cups.full:
        cup = editing.cups.append_default()
        editing.cups.set(cup, "loop", "default_loop.becl")
    editing.cups_restructured(0)
    assert not cups.duplicate_action.isEnabled() and "at most" in cups.duplicate_action.toolTip()
    window.foot.save_button.click()
    processes.append((5, [SERVER]))
    window.poll()
    editing.tree.setCurrentItem(editing.cup_group)
    assert cups.reset_action.isVisible() and not cups.reset_action.isEnabled()
    assert "Stop" in cups.reset_action.toolTip()


def test_an_unused_event_loop_while_the_server_runs(window, editing, save_dir, processes, named):
    """The server keeps the races of its cups in memory, so their files can change."""
    editing.cups_page.new_cup()
    editing.cups.set(0, "loop", "other.becl")
    (save_dir / "other.becl").write_text('{"events": [{}]}', "utf-8")
    window.refresh()
    window.foot.save_button.click()
    processes.append((5, [SERVER]))
    window.poll()
    page = editing.loops_page
    editing.tree.setCurrentItem(editing.loop_items["default_loop"])
    assert not page.rename_action.isEnabled() and not page.delete_action.isEnabled()
    editing.tree.setCurrentItem(editing.loop_items["other"])
    page.rename_action.trigger()
    assert not named[1] and CupFile(save_dir).get(0, "loop") == "races.becl"
    assert editing.unapplied == {"cups"} and not window.foot.apply_button.isHidden()
    editing.unapplied.clear()
    page.delete_action.trigger()
    assert not named[1] and not (save_dir / "races.becl").exists()
    assert not CupFile(save_dir).items and editing.unapplied == {"cups"}


def test_the_one_in_use_cannot_be_renamed_behind_the_server(save_dir):
    before = (save_dir / "server_config.scnf").read_bytes()
    with pytest.raises(SaveRefused):
        rename_loop(save_dir, "default_loop", "new", None, ServerConfig(save_dir), lambda: True)
    assert (save_dir / "default_loop.becl").exists() and not (save_dir / "new.becl").exists()
    assert (save_dir / "server_config.scnf").read_bytes() == before


def test_rename_waits_for_the_cups_that_use_it(window, editing):
    """They are saved with it, and with them would be all that waits there."""
    page = editing.loops_page
    editing.cups_page.new_cup()
    editing.tree.setCurrentItem(editing.loop_items["default_loop"])
    assert page.rename_action.isEnabled()  # another cup may wait
    editing.cups.set(0, "loop", "default_loop.becl")
    window.refresh()
    assert not page.rename_action.isEnabled() and "Save" in page.rename_action.toolTip()
