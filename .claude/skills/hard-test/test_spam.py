"""Random use of the window. spam.sh starts it: from session $SEED on, $SESSIONS of them."""

import json
import os
import random
import sys
import traceback

import pytest
from helpers import DAMAGE, SERVER, drag, press
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QInputDialog,
    QMessageBox,
    QPushButton,
    QSpinBox,
)
from unsaved import unexplained

from wf2_servergui.core.history import LIMIT
from wf2_servergui.ui.car_rules import CarsDialog
from wf2_servergui.ui.generator_dialog import GeneratorDialog, RulesDialog
from wf2_servergui.ui.points_dialog import PointsDialog
from wf2_servergui.ui.split_dialog import SplitDialog

FIRST = int(os.environ.get("SEED", "0"))
SESSIONS = int(os.environ.get("SESSIONS", "10"))
STEPS = 220
NEVER = {
    "Start server", "Stop server", "Force stop…", "Install in Steam", "Install without Steam…",
    "Open download page", "Players…", "Current race…", "OK", "Cancel",
}
NONE, SHIFT, CTRL = (
    Qt.KeyboardModifier.NoModifier,
    Qt.KeyboardModifier.ShiftModifier,
    Qt.KeyboardModifier.ControlModifier,
)
KEYS = (  # Enter on a track opens a menu that waits, so it is not here
    ("Shift+Down", Qt.Key.Key_Down, SHIFT), ("Shift+Up", Qt.Key.Key_Up, SHIFT),
    ("Down", Qt.Key.Key_Down, NONE), ("End", Qt.Key.Key_End, NONE),
    ("Delete", Qt.Key.Key_Delete, NONE), ("Backspace", Qt.Key.Key_Backspace, NONE),
    ("Escape", Qt.Key.Key_Escape, NONE), ("Ctrl+A", Qt.Key.Key_A, CTRL),
    ("Ctrl+S", Qt.Key.Key_S, CTRL),
)
SIZES = ((720, 540), (900, 540), (945, 760), (1080, 760), (1500, 760))


class User:
    def __init__(self, main_window, tab, folder, servers, seed):
        self.window, self.tab, self.processes = main_window, tab, servers
        self.random = random.Random(seed)
        self.done = []  # the actions, for the message of a failure
        cars = {"bus": "Bus", "car01": "Slayer", "car02": "Hornet"}
        self.game = (folder, tab.tracks, dict(tab.ai_sets), cars, DAMAGE)
        self.give_game_data()

    def give_game_data(self):
        """There is no server to read it from, so each reload drops it."""
        self.tab.set_game_data(*self.game)
        self.window.refresh()

    def use(self, root):
        """One random button or field."""
        found = [
            widget
            for kind in (QPushButton, QCheckBox, QSpinBox, QComboBox)
            for widget in root.findChildren(kind)
            if widget.isEnabled() and widget.isVisibleTo(root)
        ]
        if not found:
            return
        widget = self.random.choice(found)
        if isinstance(widget, QSpinBox):
            self.done.append(f"number {widget.accessibleName()}")
            top = min(widget.maximum(), 60)
            widget.setValue(self.random.randint(widget.minimum(), max(widget.minimum(), top)))
        elif isinstance(widget, QComboBox):
            self.done.append(f"choice {widget.accessibleName()}")
            if widget.count():
                widget.setCurrentIndex(self.random.randrange(widget.count()))
        elif isinstance(widget, QPushButton) and widget.menu():
            widget.menu().aboutToShow.emit()
            self.use_menu(widget.menu())
        elif widget.text() not in NEVER and not widget.text().startswith(("Generate ", "Make ")):
            self.done.append(f"click {widget.text() or widget.accessibleName()}")
            widget.click()

    def use_menu(self, menu):
        actions = [
            action for action in menu.actions()
            if action.isEnabled() and action.isVisible()
        ]
        if actions:
            action = self.random.choice(actions)
            if action.menu():
                self.done.append(f"menu {action.text().strip()}")
                action.menu().aboutToShow.emit()
                self.use_menu(action.menu())
                return
            self.done.append(f"menu {action.text().strip()}")
            action.trigger()

    def answer(self, dialog):
        """Instead of showing it."""
        self.done.append(type(dialog).__name__)
        for _ in range(self.random.randint(1, 12)):
            self.use(dialog)
        if isinstance(dialog, SplitDialog):
            races = sorted(race for part in dialog.parts for race in part)
            assert races == list(range(len(dialog.loop.items) if dialog.loop else 0))
            return self.random.random() < 0.8 and dialog.make_button.isEnabled()
        if not isinstance(dialog, GeneratorDialog):
            return self.random.random() < 0.7
        if not dialog.plan.target and self.random.random() < 0.8:
            dialog.name.setText(f"made{self.random.randint(0, 4)}")
        return self.random.random() < 0.8 and dialog.generate_button.isEnabled()

    def undo(self, times):
        """Back to the start, every file must be as it is on the disk."""
        self.done.append(f"undo {times}")
        window = self.window
        window.refresh()
        whole = len(window.history.steps) < LIMIT
        while times and window.foot.undo_button.isEnabled():
            window.foot.undo_button.click()
            times -= 1
        if window.history.undone and self.random.random() < 0.4:
            self.done.append("redo and undo")
            window.foot.redo_button.click()
            window.foot.undo_button.click()
        if whole and not window.history.steps:
            left = [file.path.name for file in window.changed_files()]
            assert not left, f"{left} after {self.done[-10:]}"

    def step(self):
        table, tree, choice = self.tab.page.table, self.tab.tree, self.random.random()
        if choice < 0.12:
            self.done.append("resize")
            self.window.resize(*self.random.choice(SIZES))
        elif choice < 0.30:
            heads = [tree.topLevelItem(n) for n in range(tree.topLevelItemCount())]
            items = [*heads, *(head.child(n) for head in heads for n in range(head.childCount()))]
            item = self.random.choice(items)
            self.done.append(f"entry {item.text(0)}")
            tree.setCurrentItem(item)
        elif choice < 0.34 and self.tab.page is not self.tab.tracks_page and (
            self.tab.page.entries.isVisible() and self.tab.page.entries.keys
        ):
            entries = self.tab.page.entries
            count = min(self.random.randint(1, 3), len(entries.keys))
            some = self.random.sample(entries.keys, count)
            entries.choose(some)
            if self.random.random() < 0.4:
                self.done.append(f"delete {some}")
                self.tab.page.delete_button.click()
            else:
                self.done.append("open an entry")
                entries.open_chosen()
        elif choice < 0.40 and table.rowCount():
            self.done.append("row")
            table.selectRow(self.random.randrange(table.rowCount()))
            if self.tab.page is self.tab.loops_page and self.random.random() < 0.4:
                rows = self.random.sample(range(table.rowCount()), min(3, table.rowCount()))
                self.tab.page.select_races(sorted(rows), rows[0])
            if self.tab.page.side and self.random.random() < 0.4:
                self.tab.page.open_side()
        elif choice < 0.47:
            self.done.append("Alt and an arrow")
            view = table if self.random.random() < 0.6 else tree
            press(view, self.random.choice([Qt.Key.Key_Up, Qt.Key.Key_Down]))
        elif choice < 0.50:
            name, code, modifier = self.random.choice(KEYS)
            self.done.append(f"key {name}")
            view = table if self.random.random() < 0.7 else tree
            if view.isVisible():
                view.setFocus()
            target = QApplication.focusWidget()
            if target and target.window() is self.window:  # not a menu
                QTest.keyClick(target, code, modifier)
        elif choice < 0.55 and table.rowCount() and self.tab.page is self.tab.loops_page:
            self.done.append("drag")
            height = max(6, table.viewport().height())  # also from and to the empty area
            start, end = (QPoint(100, self.random.randint(5, height)) for _ in range(2))
            drag(table, start, end)
        elif choice < 0.58:
            self.done.append("server stops" if self.processes else "server starts")
            if self.processes:
                self.processes.clear()
            else:
                self.processes.append((5, [SERVER]))
            self.window.poll()
            self.give_game_data()
        elif choice < 0.61:
            self.done.append("save")
            self.window.foot.save_button.click()
            self.give_game_data()
        elif choice < 0.63:
            self.done.append("tab")
            self.window.tabs.setCurrentIndex(self.random.randrange(3))
        elif choice < 0.67:
            self.undo(self.random.choice([1, 1, 2, 5, 1000]))
        elif choice < 0.71:
            menu = self.random.choice([self.tab.context_menu, self.tab.loops_page.context_menu])
            if menu.view.isVisible() and menu.view.currentIndex().isValid():
                self.done.append("right click")
                menu.fill()
                self.use_menu(menu)
        else:
            self.window.tabs.setCurrentWidget(self.tab)
            self.use(self.tab)
        QApplication.processEvents()


def make_files(folder):
    """Files to import: good ones, a broken one and one that is not there."""
    folder.mkdir()
    race = {"level": [{"level id": "track01_1"}]}
    cups = [{"cup name": f"Theirs {n}", "event loop": f"loop{n}.becl"} for n in range(3)]
    texts = {
        "loop1.becl": json.dumps({"events": [race]}),
        "loop2.becl": json.dumps({"events": [race, race]}),
        "broken.becl": "no",
        "friend.ccnl": json.dumps({"cups": cups}),
        "broken.ccnl": "no",
    }
    for name, text in texts.items():
        (folder / name).write_text(text, "utf-8")
    return [str(folder / name) for name in (*texts, "gone.becl")]


@pytest.mark.parametrize("seed", range(FIRST, FIRST + SESSIONS))
def test_spam(window, editing, save_dir, processes, monkeypatch, seed):  # noqa: F811
    random.seed(seed)
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda *error: errors.append(error))
    user = User(window, editing, save_dir, processes, seed)
    button = QMessageBox.StandardButton
    monkeypatch.setattr(QMessageBox, "critical", lambda *_: None)
    monkeypatch.setattr(QMessageBox, "warning", lambda *_: None)
    monkeypatch.setattr(
        QMessageBox, "question", lambda *_: user.random.choice(
            [button.Yes, button.Cancel, button.Discard]
        )
    )
    monkeypatch.setattr(
        QInputDialog,
        "getText",
        lambda *_, **__: (f"loop{user.random.randint(0, 5)}", user.random.random() < 0.8),
    )
    for dialog in (GeneratorDialog, RulesDialog, CarsDialog, PointsDialog, SplitDialog):
        monkeypatch.setattr(dialog, "exec", lambda self: user.answer(self))

    friend = make_files(save_dir.parent / "friend")
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileNames",
        lambda *_: (user.random.sample(friend, user.random.randint(0, len(friend))), ""),
    )
    monkeypatch.setattr(QMessageBox, "information", lambda *_: None)
    monkeypatch.setattr(QMessageBox, "exec", lambda box: user.random.choice(box.buttons()).click())

    page = editing.loops_page
    window.tabs.setCurrentWidget(editing)
    for step in range(STEPS):
        user.step()
        where = f"seed {seed}, step {step}, after {user.done[-10:]}"
        assert not errors, where + "\n" + "".join(traceback.format_exception(*errors[0]))
        if editing.page is page and page.loop() and not page.table.isHidden():
            assert page.table.rowCount() == len(page.loop().items), where
            if page.selected_race() >= 0:
                assert page.editor.index == page.selected_race(), where
        for combo in window.findChildren(QComboBox):
            empty = combo.isVisible() and combo.isEnabled() and not combo.count()
            assert not empty, f"an empty list, {where}"
        assert not unexplained(window), f"{unexplained(window)} are grey without a reason, {where}"
        for file in editing.files():
            json.loads(file.encoded().decode("utf-8-sig"))
