"""The Events tab's page of one cup."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import QInputDialog, QMenu, QMessageBox, QPushButton

from wf2_servergui.core.cars import ALL
from wf2_servergui.core.cups import (
    FILE_NAME,
    MAX_CUPS,
    cup_loop_path,
    cup_loops,
    race_warning,
    reset_cups,
)
from wf2_servergui.core.events import Event
from wf2_servergui.core.files import stays_inside
from wf2_servergui.core.live import END_CUP

from .allow import STOP, WAIT, allow
from .context_menu import Source
from .cup_editor import CupEditor
from .plain import headed
from .race_page import FULL, NO_LOOPS, RacePage, more_button

if TYPE_CHECKING:
    from .events_tab import EventsTab

PROBLEM = 3  # the column


class CupsPage(RacePage):
    """The list of cups, or one cup with its races and settings."""

    def __init__(self, tab: EventsTab) -> None:
        super().__init__(tab)
        self.shown_cup = -1
        self.start_button = QPushButton("Start this cup")
        self.start_button.clicked.connect(
            lambda: tab.change.emit([f"cup start {self.shown_cup + 1}"], {})  # counted from 1
        )
        self.end_button = QPushButton("End cup")
        self.end_button.setToolTip("Ends the cup that is being played, whichever it is")
        self.end_button.clicked.connect(lambda: tab.change.emit([END_CUP], {}))
        self.new_button = QPushButton("New cup")
        self.new_button.clicked.connect(self.new_cup)
        self.split_button = QPushButton("Split an event loop…")
        self.split_button.setToolTip("Share its races out among new cups")
        self.split_button.clicked.connect(lambda: tab.split_loop())
        self.import_button = QPushButton("Import…")
        self.import_button.setToolTip("Copy cups or event loops from files")
        self.import_button.clicked.connect(tab.import_files)
        self.more_button = more_button()
        menu = QMenu(self)
        menu.setToolTipsVisible(True)
        self.rename_action = menu.addAction("Rename…")
        self.rename_action.triggered.connect(self.rename)
        self.duplicate_action = menu.addAction("Duplicate")
        self.duplicate_action.triggered.connect(self.duplicate)
        self.move_actions = {}
        for text, step in (("Move up", -1), ("Move down", 1)):  # a small window has no list
            self.move_actions[step] = action = menu.addAction(text)
            action.triggered.connect(
                lambda _=False, step=step: self.move_cup(self.shown_cup, self.shown_cup + step)
            )
        self.remove_action = menu.addAction("Delete")
        self.remove_action.triggered.connect(self.remove)
        self.reset_action = menu.addAction("Reset…")
        self.reset_action.setToolTip("Go back to the cups that come with the server")
        self.reset_action.triggered.connect(self.reset_cups)
        self.more_button.setMenu(menu)
        self.edit_races_button = QPushButton("Edit races")
        self.edit_races_button.clicked.connect(self.edit_races)
        self.settings_button = QPushButton("Settings")
        self.settings_button.setToolTip("Points, cars and the other settings of this cup")
        self.settings_button.clicked.connect(lambda: self.open_side())
        for button in (
            self.start_button,
            self.end_button,
            self.new_button,
            self.split_button,
            self.import_button,
            self.more_button,
            self.edit_races_button,
            self.settings_button,
        ):
            self.top.addWidget(button)
        self.add_entries(
            "Cups", {"Cup": True, "Event loop": True, "Races": False, "Problem": True}
        )
        self.entries.opened.connect(self.open_cup)
        self.delete_button.clicked.connect(self.remove_chosen)
        self.body.addStretch()
        self.table.setSelectionMode(self.table.SelectionMode.NoSelection)  # only to look at
        self.editor = CupEditor()
        self.editor.changed.connect(self.cup_edited)
        self.editor.point_presets.told.connect(tab.message)
        self.editor.car_presets.told.connect(tab.message)
        self.add_side(self.editor, "Races")
        for widget in (self.previous_button, self.position, self.next_button):
            widget.hide()

    def entry_actions(self) -> list[Source]:
        if self.shown_cup < 0:
            return [self.new_button, self.split_button, self.import_button, self.reset_action]
        return [
            self.start_button, self.edit_races_button, self.rename_action,
            self.duplicate_action, *self.move_actions.values(), self.remove_action,
        ]

    def enter(self) -> None:
        if self.shown_cup < 0:
            super().enter()
        else:
            self.enter_side()

    def leave_side(self) -> None:
        self.open_side(False)
        (self.table if self.compact else self.tab.tree).setFocus()

    def leave(self) -> None:
        self.shown_cup = -1
        self.opened = False

    def show_cups(self) -> None:
        count = len(self.tab.cups.items) if self.tab.cups else 0
        text = f"{count} of at most {MAX_CUPS} cups."
        if not self.tab.cups_error and not (self.tab.save_dir / FILE_NAME).exists():
            text += " The server makes its own cups when it starts without any."
        self.show_text("Cups", self.tab.cups_error or text)
        self.fill_entries()
        self.entries.setVisible(self.tab.cups is not None)

    def fill_entries(self) -> None:
        cups, rows = self.tab.cups, {}
        for cup in range(len(cups.items) if cups else 0):
            loop, count = cups.get(cup, "loop").rpartition("/")[2], self.tab.cup_races(cup)
            rows[cup] = (
                cups.get(cup, "name") or "(no name)",
                loop.removesuffix(".becl"),
                "–" if count is None else str(count),
                self.tab.cup_problem(cup),
            )
        self.entries.show_entries(rows)
        self.entries.setColumnHidden(PROBLEM, not any(row[PROBLEM] for row in rows.values()))

    def open_cup(self, cup: int) -> None:
        self.tab.tree.setCurrentItem(self.tab.cup_group.child(cup))
        self.table.setFocus()

    def show_cup(self, index: int) -> None:
        self.shown_cup = index
        self.entries.hide()
        new = {f"{name}.becl": name for name in self.tab.loops}  # also those that are not saved
        loops = new | cup_loops(self.tab.save_dir, self.tab.server_dir)
        self.editor.load(self.tab.cups, index, loops)
        self.show_races()

    def show_races(self) -> None:
        """The races come from the save folder, or else from the server's own files."""
        tab = self.tab
        name = tab.cups.get(self.shown_cup, "name")
        loop = tab.cups.get(self.shown_cup, "loop")
        path = cup_loop_path(loop, tab.save_dir, tab.server_dir)
        if loop and path is None:
            text = "Its event loop is not in the save folder. Choose another under Races from."
            self.show_text(name, text)
        elif path and path.parent == tab.save_dir and path.stem in tab.loops:
            # With unsaved changes.
            events = tab.loops[path.stem].rows()
            self.show_rows(name, race_warning(len(events)), events)
        elif path and not path.exists():
            text = "No cup can be started until this one gets other races."
            self.show_text(name, f"{path.name} is missing. {text}")
        elif path:
            self.show_events(name, "", path)
            shown = not self.table.isHidden()  # else the file cannot be read
            if shown and (text := race_warning(self.table.rowCount())):
                self.show_heading(name, text)
        else:
            text = "No races yet. Choose an event loop under Races from."
            self.show_text(name, text)

    def show_text(self, title: str, text: str) -> None:
        super().show_text(title, text)
        self.editor.show_ignored(0)

    def show_rows(self, title: str, text: str, events: list[Event]) -> None:
        super().show_rows(title, text, events)
        own = (ALL, frozenset()), self.editor.cars()
        self.editor.show_ignored(sum(event.cars not in own for event in events))

    def cup_edited(self) -> None:
        self.show_races()
        self.tab.mark_cups()
        self.update_buttons()
        self.tab.changed.emit()

    def new_cup(self) -> None:
        self.tab.cups_restructured(self.tab.cups.append_default())

    def move_cup(self, source: int, target: int) -> None:
        self.tab.cups.move(source, target)
        self.tab.cups_restructured(target)

    def rename(self) -> None:
        """The same as typing it in the settings."""
        cups, cup = self.tab.cups, self.shown_cup
        old = cups.get(cup, "name")
        name, ok = QInputDialog.getText(self, "Rename cup", "New name", text=old)
        if ok and name.strip() and name.strip() != old:
            cups.set(cup, "name", name.strip())
            self.show_cup(cup)
            self.cup_edited()

    def duplicate(self) -> None:
        self.tab.cups_restructured(self.tab.cups.duplicate(self.shown_cup))

    def remove(self) -> None:
        index = self.shown_cup
        self.tab.cups.remove(index)
        self.tab.cups_restructured(index)

    def remove_chosen(self) -> None:
        """Those of the list. Then the next one is selected."""
        chosen = self.entries.chosen()
        for cup in reversed(chosen):
            self.tab.cups.remove(cup)
        self.tab.fill_cups()
        self.show_cups()
        if chosen and self.tab.cups.items:
            self.entries.choose([min(chosen[0], len(self.tab.cups.items) - 1)])
        self.update_buttons()
        self.tab.changed.emit()

    def edit_races(self) -> None:
        """Open the cup's event loop. One of the server's own is copied first, for this cup."""
        tab = self.tab
        cup, loop = self.shown_cup, tab.cups.get(self.shown_cup, "loop")
        path = cup_loop_path(loop, tab.save_dir, tab.server_dir)
        if path is None:
            return
        if path.stem in tab.loop_items and path.parent == tab.save_dir:
            tab.tree.setCurrentItem(tab.loop_items[path.stem])
            return
        name = tab.create(path, "These races come with the server. Name for your own copy:")
        if name:
            tab.cups.set(cup, "loop", f"{name}.becl")
            tab.mark_cups()
            tab.changed.emit()
            tab.message.emit("The cup now uses this copy. Not saved yet.")

    def reset_cups(self) -> None:
        text = (
            "Go back to the server's own cups? They are there after its next start. "
            "Copies of yours are kept under Backups."
        )
        if not self.tab.confirmed("Cups", text):
            return
        try:
            reset_cups(self.tab.save_dir)
            self.tab.open_cups()
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Not reset", headed("Not reset", str(error)))
            return
        self.tab.fill_cups()
        self.tab.show_item(self.tab.cup_group)
        self.tab.changed.emit()

    def update_buttons(self) -> None:
        """A page without a cup is the list of all cups, which has other buttons."""
        tab, cups = self.tab, self.tab.cups
        cup = self.shown_cup if cups else -1  # without a config the cups are gone
        wait, ready = (tab.locked, WAIT), (not tab.can_send or tab.changing, WAIT)
        for action in (self.rename_action, self.duplicate_action, self.remove_action):
            action.setVisible(cup >= 0)
            allow(action, wait)
        chosen = self.entries.chosen() if cup < 0 else []
        self.delete_button.setVisible(cup < 0 and cups is not None)
        allow(self.delete_button, wait, (not chosen, "Select cups first"))
        self.open_action.setVisible(len(chosen) == 1)
        full = cups is not None and cups.full, FULL
        allow(self.duplicate_action, wait, full)
        for step, action in self.move_actions.items():
            action.setVisible(cup >= 0)
            there = cups is not None and 0 <= cup + step < len(cups.items)
            end = "It is the first cup" if step < 0 else "It is the last cup"
            allow(action, wait, (not there, end))
        self.reset_action.setVisible(cup < 0 and (tab.save_dir / FILE_NAME).exists())
        allow(self.reset_action, (tab.running, STOP), wait)
        self.more_button.setVisible(cup >= 0 or self.reset_action.isVisible())
        waits = tab.waits("cups", cup >= 0 and cups.changed)
        self.start_button.setVisible(cup >= 0 and tab.can_send)
        allow(self.start_button, (waits, waits), ready)
        self.new_button.setVisible(cup < 0)
        allow(self.new_button, wait, (cups is None, tab.cups_error), full)
        self.split_button.setVisible(cup < 0 and cups is not None)
        allow(self.split_button, wait, (not tab.loop_items, NO_LOOPS))
        self.import_button.setVisible(cup < 0)
        allow(self.import_button, wait)
        self.end_button.setVisible(tab.can_send)
        allow(self.end_button, ready)
        self.edit_races_button.setVisible(cup >= 0 and stays_inside(cups.get(cup, "loop")))
        allow(self.edit_races_button, wait)
        self.show_side(cup >= 0)
        self.settings_button.setVisible(cup >= 0 and self.compact)
        self.count.setVisible(not self.table.isHidden() and not self.compact)
        self.editor.set_locked(tab.locked)
