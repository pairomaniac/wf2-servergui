"""Every kind of change that waits for Save, and what must be true after each step.

`tests/test_unsaved.py` tries each alone, the skill `hard-test` all pairs and long random orders.
"""

import copy
import json

from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QCheckBox,
    QComboBox,
    QInputDialog,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
)

from wf2_servergui.core.files import JsonFile
from wf2_servergui.core.generator import Plan, choose, put
from wf2_servergui.core.settings import load_settings


class Changes:
    """Makes changes through the window. Each differs from what is there, so it is always one."""

    def __init__(self, window, save_dir, monkeypatch):
        self.window, self.events = window, window.events
        self.save_dir = save_dir
        self.game = prepare(window, save_dir)
        self.give_names()
        self.loops, self.cups = window.events.loops_page, window.events.cups_page
        self.number = 0
        monkeypatch.setattr(QInputDialog, "getText", lambda *_, **__: (self.name(), True))
        self.all = {
            name.removeprefix("do_"): getattr(self, name)
            for name in dir(self) if name.startswith("do_")
        }
        self.live = {n: do for n, do in self.all.items() if n.startswith(("race", "loop", "cup"))}

    def name(self):
        self.number += 1
        return f"made{self.number}"

    def press(self, button):
        """Save or Revert. Each reload drops the names from the server's files here."""
        button.click()
        self.give_names()

    def give_names(self):
        self.events.set_game_data(self.save_dir, *self.game)
        self.window.refresh()
        self.events.show_item(self.events.tree.currentItem())

    def races(self, *rows):
        """The settings of these races, in the event loop in use."""
        self.window.tabs.setCurrentWidget(self.events)
        self.events.tree.setCurrentItem(self.events.loop_items["default_loop"])
        self.loops.select_races(list(rows), rows[0])
        return self.loops.editor

    def cup(self, number=0):
        self.window.tabs.setCurrentWidget(self.events)
        self.events.tree.setCurrentItem(self.events.cup_group.child(number))
        return self.cups.editor

    @staticmethod
    def other(combo):
        """Another entry than the one that is chosen."""
        combo.setCurrentIndex((combo.currentIndex() + 1) % combo.count())

    @staticmethod
    def step(box):
        box.setValue(box.value() + (1 if box.value() < box.maximum() else -1))

    def do_server_name(self):
        self.window.tabs.setCurrentWidget(self.window.server_page)
        self.window.server.name.end(False)
        QTest.keyClicks(self.window.server.name, "x")

    def do_server_text(self):
        self.window.tabs.setCurrentWidget(self.window.server_page)
        self.window.server.description.setPlainText(self.name())

    def do_server_number(self):
        self.window.tabs.setCurrentWidget(self.window.server_page)
        self.step(self.window.server.countdown)

    def do_server_flag(self):
        self.window.tabs.setCurrentWidget(self.window.server_page)
        next(iter(self.window.server.flags.values())).click()

    def do_role_add(self):
        self.window.tabs.setCurrentWidget(self.window.roles_page)
        self.number += 1
        self.window.roles.role_id.setText(str(76561200000000100 + self.number))
        self.window.roles.role_add.click()

    def do_role_remove(self):
        self.window.tabs.setCurrentWidget(self.window.roles_page)
        self.window.roles.roles.selectRow(0)
        self.window.roles.remove_role()

    def do_ban_add(self):
        self.window.tabs.setCurrentWidget(self.window.roles_page)
        self.number += 1
        self.window.roles.ban_id.setText(str(76561200000000100 + self.number))
        self.window.roles.ban_add.click()

    def do_settings(self):
        self.window.tabs.setCurrentWidget(self.window.settings_page)
        self.window.settings.extra.setText(f"--{self.name()}")

    def do_use_another_loop(self):
        self.window.tabs.setCurrentWidget(self.events)
        self.events.tree.setCurrentItem(self.events.loop_items["spare"])
        if self.loops.use_button.isHidden():  # it is in use
            self.events.tree.setCurrentItem(self.events.loop_items["default_loop"])
        self.loops.use_button.click()

    def do_race_number(self):
        self.step(self.races(1).numbers["laps"])

    def do_race_choice(self):
        self.other(self.races(1).damage)

    def do_race_flag(self):
        self.races(1).flags["disable tuning"].click()

    def do_race_class(self):
        self.races(2).classes["disable class b"].click()

    def do_race_track(self):
        self.other(self.races(1).venue)

    def do_race_preset(self):
        editor = self.races(2)
        laps = 1 + editor.loop.get(2, "laps") % 9
        editor.presets.use("Test", {"laps": laps, "flags": "disable tuning"})

    def do_race_cars(self):
        editor = self.races(0)
        cars = {"only": "except"}.get(editor.cars()[0], "only")
        editor.car_presets.use("Test", (cars, {"car01"}))

    def do_races_number(self):
        self.step(self.races(0, 1, 2).numbers["minutes"])

    def do_races_flag(self):
        self.races(0, 1, 2).flags["disable upgrades"].click()

    def do_race_duplicate(self):
        self.races(0, 1).duplicate_button.click()

    def do_race_remove(self):
        self.races(1).remove_button.click()

    def do_race_move(self):
        self.races(0)
        self.loops.move_races([0], 3)

    def do_races_move(self):
        self.races(0, 1)
        self.loops.move_races([0, 1], 3)

    def do_races_add_to(self):
        self.races(0, 1)
        self.loops.add_to("spare")

    def do_race_add(self):
        self.window.tabs.setCurrentWidget(self.events)
        self.events.open_tracks()
        self.events.tracks_page.table.selectRow(1)
        self.events.tracks_page.add_races("default_loop")

    def do_loop_generated(self):
        plan = Plan(counts={"bangerrace": 2})
        assert plan.total
        self.window.tabs.setCurrentWidget(self.events)
        self.events.tree.setCurrentItem(self.events.loop_items["spare"])  # as generate() does
        loop = self.events.open("spare")
        put(plan, choose(plan, self.events.tracks, ""), loop)
        self.events.edited()

    def do_cup_new(self):
        self.window.tabs.setCurrentWidget(self.events)
        self.events.tree.setCurrentItem(self.events.cup_group)
        self.cups.new_button.click()

    def do_cup_of_races(self):
        self.races(0, 1)
        self.events.loops_page.cup_action.trigger()

    def do_cups_replaced(self):
        self.races(0)
        loop = self.events.open("default_loop")
        self.events.make_cups(loop, [(self.name(), [0]), (self.name(), [1, 2])], True)

    def do_cup_rename(self):
        self.cup()
        self.cups.rename_action.trigger()

    def do_cup_points(self):
        editor = self.cup()
        first = editor.points_now()[0]
        editor.point_presets.use("Test", [first + 1, 2, 1])

    def do_cup_cars(self):
        editor = self.cup()
        editor.write_cars("except" if editor.cars()[0] == "only" else "only", {"car01"})

    def do_cup_number(self):
        self.step(self.cup().numbers["best_lap"])

    def do_cup_order(self):
        self.other(self.cup().order)

    def do_cup_flag(self):
        self.cup().bots_score.click()

    def do_cup_move(self):
        self.cup()
        self.cups.move_actions[1].trigger()

    def do_cup_duplicate(self):
        self.cup()
        self.cups.duplicate_action.trigger()

    def do_cup_remove(self):
        self.cup()
        self.cups.remove_action.trigger()


def prepare(window, save_dir):
    """Enough races, cups and roles for every change, saved."""
    events = window.events
    loop = events.open("default_loop")
    for _ in range(3):
        loop.set(loop.duplicate(0), "minutes", 7)
    (save_dir / "spare.becl").write_text(json.dumps({"events": loop.items[:3]}), "utf-8")
    for number in range(3):
        cup = events.cups.append_default()
        events.cups.set(cup, "name", f"Cup {number}")
        events.cups.set(cup, "loop", "spare.becl")
    for number in range(2):
        window.roles.file.set_role(76561200000000001 + number, "vip")
    events.edited()
    game = events.tracks, dict(events.ai_sets), {"car01": "Slayer"}, dict(events.damage)
    window.foot.save_button.click()
    assert not window.dirty, window.foot.changes.text()
    events.set_game_data(save_dir, *game)
    window.refresh()
    return game


def state(window):
    """What is not saved, by file."""
    found = {file.path.name: copy.deepcopy(file.data) for file in window.changed_files()}
    if window.settings_changed():
        found["settings"] = dict(window.settings_steps.data)
    return found


def check(window, steps=None):
    """The buttons fit the files, and the fields show what is in them."""
    dirty, problems = bool(state(window)), []
    for file in window.changed_files():
        problems += file.problems()
    problems += window.settings.problems()
    assert window.dirty == dirty
    assert window.foot.revert_button.isEnabled() == dirty
    assert window.foot.undo_button.isEnabled() == bool(window.history.steps)
    assert window.foot.save_button.isEnabled() == (dirty and not problems), problems
    assert window.foot.redo_button.isEnabled() == bool(window.history.undone)
    assert not unexplained(window)
    if steps is not None:
        assert len(window.history.steps) == steps, (len(window.history.steps), steps)
    for combo in window.findChildren(QComboBox):
        assert combo.count() or not combo.isVisible() or not combo.isEnabled(), "an empty list"
    before = fields(window)
    show_again(window)
    after = fields(window)
    old = [str(each)[:300] for each in before if each not in after]
    assert after == before, f"shown {old}, right {[str(e)[:300] for e in after if e not in before]}"


def unexplained(window):
    """Grey buttons and menu entries that do not say why."""
    found = []
    menus = [
        button.menu() for button in window.findChildren(QPushButton)
        if button.menu() and button.isEnabled() and button.isVisible()
    ]
    for each in (*window.findChildren(QPushButton), *(a for m in menus for a in m.actions())):
        button = isinstance(each, QPushButton)
        if each.isEnabled() or not each.isVisible() or not each.text():
            continue
        if button and each.isEnabledTo(each.parentWidget()):  # all around it is grey
            continue
        if not each.toolTip() or each.toolTip() == each.text().rstrip("…"):
            found.append(each.text())
    return found


def fields(window):
    """What the visible page shows."""
    QApplication.processEvents()  # new buttons in a layout
    page, found = window.tabs.currentWidget(), []
    for kind, read in (
        (QLineEdit, lambda w: w.text()),
        (QPlainTextEdit, lambda w: w.toPlainText()),
        (QAbstractSpinBox, lambda w: w.text()),
        (QComboBox, lambda w: (w.currentText(), w.placeholderText(), w.count())),
        (QCheckBox, lambda w: w.checkState()),
        (QPushButton, lambda w: (w.text(), w.isChecked())),
        (QTableWidget, rows),
    ):
        found += [
            (kind.__name__, widget.accessibleName(), read(widget), widget.isEnabled())
            for widget in page.findChildren(kind) if widget.isVisible()
        ]
    return sorted(map(repr, found))


def rows(table):
    return [
        [item.text() if (item := table.item(row, column)) else "" for column in range(5)]
        for row in range(table.rowCount())
    ]


def show_again(window):
    """From the files, as if it was opened now."""
    events = window.events
    if events.page is events.loops_page and events.loops_page.loop():
        events.loops_page.show_again()
        events.loops_page.select_race()
    elif events.page is events.cups_page and events.cups_page.shown_cup >= 0:
        events.cups_page.show_cup(events.cups_page.shown_cup)
    window.server.load(window.config)
    window.roles.show_file()
    window.refresh()


def wander(window, random):
    """Look at every tab and some entries. That must change nothing."""
    before, steps = state(window), len(window.history.steps)
    events = window.events
    for tab in random.sample(range(window.tabs.count()), window.tabs.count()):
        window.tabs.setCurrentIndex(tab)
        if window.tabs.currentWidget() is events:
            entries = [
                *events.loop_items.values(), events.loop_group, events.cup_group,
                *(events.cup_group.child(n) for n in range(events.cup_group.childCount())),
                events.find("group Tracks"),
            ]
            for entry in random.sample(entries, 4):
                events.tree.setCurrentItem(entry)
                table = events.page.table
                if table.rowCount():
                    table.selectRow(random.randrange(table.rowCount()))
    assert state(window) == before and len(window.history.steps) == steps


def on_disk(window, save_dir):
    """The files as a new start of the app reads them."""
    found = {}
    for file in window.files():
        if file.path.exists():
            text = json.loads(file.path.read_text("utf-8-sig"))
            assert isinstance(file, JsonFile) and file.same(text, file.data), file.path.name
            found[file.path.name] = text
    assert load_settings().extra_arguments == window.settings.edited().extra_arguments
    return found
