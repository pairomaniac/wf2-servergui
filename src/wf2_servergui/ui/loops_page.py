"""The Events tab's page of one event loop."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QItemSelection, QItemSelectionModel, QSignalBlocker
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
)

from wf2_servergui.core import live
from wf2_servergui.core.events import (
    DEFAULT_LOOP,
    EventLoop,
    current_ai_set,
    delete_loop,
    loop_path,
)
from wf2_servergui.core.files import SaveRefused, stays_inside

from .allow import SAVE, STOP, WAIT, allow, follow
from .context_menu import ContextMenu, Source
from .event_editor import EventEditor
from .keys import DELETE, ENTER, on_key
from .plain import headed, plain
from .race_page import FULL, NO_TRACKS, RacePage, more_button
from .reorder import TIP, Reorder
from .row_button import selected

if TYPE_CHECKING:
    from .events_tab import EventsTab

MOST_NAMES = 10  # in a question


class LoopsPage(RacePage):
    """The list of event loops, or one loop with its races and settings."""

    def __init__(self, tab: EventsTab) -> None:
        super().__init__(tab)
        self.shown_loop: str | None = None
        self.table.itemSelectionChanged.connect(self.select_race)
        self.table.setToolTip(TIP)
        self.table.setSelectionMode(self.table.SelectionMode.ExtendedSelection)
        self.use_button = QPushButton("Use this")
        self.use_button.setToolTip("Make this the event loop that the server runs")
        self.use_button.clicked.connect(self.use_loop)
        self.new_button = QPushButton("New event loop…")
        self.new_button.clicked.connect(lambda: tab.create(None))
        self.shuffle_button = QPushButton("Shuffle")
        self.shuffle_button.setToolTip("Put the races in a random order")
        self.shuffle_button.clicked.connect(self.shuffle)
        self.generate_button = QPushButton("Generate…")
        self.generate_button.setToolTip("Make races from the tracks you tick")
        self.generate_button.clicked.connect(lambda: tab.generate())
        self.import_button = QPushButton("Import…")
        self.import_button.setToolTip("Copy event loops or cups from files")
        self.import_button.clicked.connect(tab.import_files)
        self.more_button = more_button()
        menu = QMenu(self)
        menu.setToolTipsVisible(True)
        self.rename_action = menu.addAction("Rename…")
        self.rename_action.triggered.connect(lambda: tab.rename_loop(self.shown_loop))
        self.copy_action = menu.addAction("Duplicate…")
        self.copy_action.setToolTip("Make a new event loop from this one")
        self.copy_action.triggered.connect(
            lambda: tab.create(loop_path(tab.save_dir, self.shown_loop))
        )
        self.generate_action = menu.addAction("Generate…")
        self.generate_action.setToolTip("Make races from the tracks you tick")
        self.generate_action.triggered.connect(lambda: tab.generate(self.shown_loop))
        self.split_action = menu.addAction("Split into cups…")
        self.split_action.setToolTip("Share the races out among new cups")
        self.split_action.triggered.connect(lambda: tab.split_loop(self.shown_loop))
        self.cup_action = QAction("New cup…", self)
        self.cup_action.setToolTip("Copies the races into a new cup")
        self.cup_action.triggered.connect(self.make_cup)
        self.delete_action = menu.addAction("Delete…")
        self.delete_action.triggered.connect(lambda: self.delete_loops([self.shown_loop]))
        self.more_button.setMenu(menu)
        self.add_button = QPushButton("Add races")
        self.add_button.setObjectName("primary")
        self.add_button.setToolTip("Open the list of tracks")
        self.add_button.clicked.connect(tab.open_tracks)
        for button in (
            self.use_button,
            self.new_button,
            self.shuffle_button,
            self.generate_button,
            self.import_button,
            self.more_button,
            self.add_button,
        ):
            self.top.addWidget(button)
        self.add_entries("Event loops", {"Event loop": True, "Races": False, "Use": True})
        self.entries.opened.connect(self.open_loop)
        self.delete_button.clicked.connect(lambda: self.delete_loops(self.entries.chosen()))
        self.ai_note = QLabel()
        self.ai_note.setWordWrap(True)
        self.ai_button = QPushButton("Update names")
        self.ai_button.clicked.connect(self.fix_ai_sets)
        row = QHBoxLayout()
        row.addWidget(self.ai_note, 1)
        row.addWidget(self.ai_button)
        self.body.insertLayout(self.body.indexOf(self.table), row)
        self.body.addStretch()
        self.reorder = Reorder(
            self.table,
            lambda: [
                self.table.visualRect(self.table.model().index(row, 0)).united(
                    self.table.visualRect(self.table.model().index(row, 4))
                )
                for row in range(self.table.rowCount())
            ],
            lambda: self.selected_races() if self.loop() else [],
            self.move_races,
        )

        self.jump_button = QPushButton("Jump to this race")
        self.jump_button.clicked.connect(self.jump)
        self.editor = EventEditor()
        self.editor.presets.told.connect(tab.message)
        self.editor.car_presets.told.connect(tab.message)
        self.editor.changed.connect(tab.edited)
        self.editor.duplicate_button.clicked.connect(self.duplicate)
        self.editor.remove_button.clicked.connect(self.remove)
        self.editor.add_menu.aboutToShow.connect(self.fill_add_menu)
        self.add_side(self.editor, "All races", self.jump_button)
        self.table.cellClicked.connect(
            lambda *_: self.open_side() if len(self.selected_races()) == 1 else None
        )
        on_key(self.table, ENTER, self.enter_side)
        on_key(self.table, DELETE, self.editor.remove_button.click)

        self.settings_action = QAction("Settings", self)
        self.settings_action.triggered.connect(self.enter_side)
        self.context_menu = ContextMenu(
            self.table,
            # The keyboard opens it without a selected race too.
            lambda: [
                self.settings_action, self.editor.duplicate_button, self.editor.add_button,
                self.jump_button, self.editor.remove_button,
            ] if self.selected_races() else [],
        )

    def entry_actions(self) -> list[Source]:
        if self.shown_loop is None:
            return [self.new_button, self.generate_button, self.import_button]
        return [
            self.use_button, self.rename_action, self.copy_action, self.shuffle_button,
            self.generate_action, self.split_action, self.delete_action,
        ]

    def leave(self) -> None:
        self.shown_loop = None
        self.opened = False

    def loop(self) -> EventLoop | None:
        return self.tab.loops.get(self.shown_loop)

    def show_loops(self) -> None:
        self.show_text("Event loops", "The races that the server runs, in order. One is in use.")
        self.fill_entries()
        self.entries.show()

    def fill_entries(self) -> None:
        tab, rows = self.tab, {}
        for name in tab.loop_items:
            count = tab.races_in(loop_path(tab.save_dir, name))
            changed = " *" if name in tab.loops and tab.loops[name].changed else ""
            use = ["In use"] if name == tab.active_loop() else []
            use += [text] if (text := tab.used_by(name)) else []
            rows[name] = name + changed, "–" if count is None else str(count), ". ".join(use)
        self.entries.show_entries(rows)

    def open_loop(self, name: str) -> None:
        self.tab.tree.setCurrentItem(self.tab.loop_items[name])
        self.table.setFocus()

    def show_loop(self, name: str) -> None:
        self.shown_loop = name
        self.entries.hide()
        if not loop_path(self.tab.save_dir, name).exists() and name not in self.tab.loops:
            text = f"{name}.becl is missing. Choose another event loop."
            if name == DEFAULT_LOOP:
                text = "The server makes this event loop when it starts."
            self.show_text(name, text)
            return
        try:
            loop = self.tab.open(name)
        except (OSError, ValueError) as error:
            self.show_text(name, f"{name}.becl cannot be read: {error}")
            return
        with QSignalBlocker(self.table):  # else the settings go away for a moment
            self.show_rows(name, self.tab.used_by(name), loop.rows())
            self.table.selectRow(0)
        self.select_race()

    def show_again(self) -> None:
        """After a change. Keeps the selected races."""
        if loop := self.loop():
            row, bar = selected(self.table), self.table.verticalScrollBar()
            position, rows = bar.value(), self.selected_races()
            with QSignalBlocker(self.table):
                self.show_rows(self.shown_loop, self.tab.used_by(self.shown_loop), loop.rows())
                self.select_races(rows, row)
            bar.setValue(position)
        elif not self.entries.isHidden():
            self.fill_entries()

    def restructured(self, first: int, count: int = 1) -> None:
        """Then these races are selected."""
        self.tab.edited()
        self.select_races(list(range(first, first + count)), first)
        self.select_race()

    def select_races(self, rows: list[int], current: int) -> None:
        """`current` is the one that the keyboard goes on from."""
        table, model = self.table, self.table.model()
        table.selectRow(min(current, table.rowCount() - 1))
        rows = [row for row in rows if row < table.rowCount()]
        if len(rows) > 1:
            chosen = QItemSelection()
            for row in rows:
                chosen.select(model.index(row, 0), model.index(row, table.columnCount() - 1))
            table.selectionModel().select(chosen, QItemSelectionModel.SelectionFlag.ClearAndSelect)

    def select_race(self) -> None:
        loop, row = self.loop(), selected(self.table)
        found = loop is not None and 0 <= row < len(loop.items)
        self.editor.load(loop if found else None, row, self.selected_races())
        self.update_buttons()

    def selected_race(self) -> int:
        return selected(self.table) if self.loop() else -1

    def selected_races(self) -> list[int]:
        return sorted(index.row() for index in self.table.selectionModel().selectedRows())

    def move_races(self, rows: list[int], gap: int) -> None:
        """In front of the race `gap`. They are together then."""
        self.restructured(self.loop().gather(rows, gap), len(rows))

    def fill_add_menu(self) -> None:
        menu = self.editor.add_menu
        self.tab.fill_loops(menu, self.add_to, self.shown_loop)
        if self.tab.cups is not None:
            menu.addSeparator()
            follow(menu.addAction(self.cup_action.text(), self.cup_action.trigger), self.cup_action)

    def add_to(self, target: str) -> None:
        """Copies of the selected races go to the end of another event loop."""
        self.tab.add_to(target, lambda loop: loop.add_from(self.loop(), self.selected_races()))

    def shuffle(self) -> None:
        self.loop().shuffle()
        self.restructured(0)

    def duplicate(self) -> None:
        """The copies go after the last of the selected races, in the same order."""
        loop, rows = self.loop(), self.selected_races()
        first = rows[-1] + 1
        for number, row in enumerate(rows):
            loop.move(loop.duplicate(row), first + number)
        self.restructured(first, len(rows))

    def remove(self) -> None:
        rows = self.selected_races()
        for row in reversed(rows):
            self.loop().remove(row)
        if rows:
            self.restructured(rows[0])

    def make_cup(self) -> None:
        """From the selected races."""
        races, loop = self.selected_races(), self.loop()
        name, ok = QInputDialog.getText(self, "New cup", "Name of the new cup")
        if ok and races and loop:
            self.tab.make_cups(loop, [(name.strip() or "New cup", races)])

    def use_loop(self) -> None:
        if self.tab.running:  # the server also writes the choice to its config
            path = loop_path(self.tab.save_dir, self.shown_loop)
            self.tab.change.emit([f"eventloop load {self.shown_loop}"], live.first_race(path))
            return
        self.tab.config.game["event loop name"] = self.shown_loop
        self.tab.edited()

    def delete_loops(self, names: list[str]) -> None:
        """With the cups that use them, after a question. Then the next one is selected."""
        tab, from_list = self.tab, self.shown_loop is None
        reset, used, cups = names == [DEFAULT_LOOP], tab.used_by(*names), tab.cups
        if cups and cups.changed and (used or any(map(tab.saved_cups_use, names))):
            what = "A cup uses this event loop" if len(names) == 1 else "Cups use these event loops"
            text = f"{what}. Save or revert your changes to the cups first."
            QMessageBox.critical(self, "Not deleted", headed("Not deleted", text))
            return
        if not tab.confirmed("Event loop", self.question(names, used), not reset):
            return
        order = list(tab.loop_items)
        last = max(map(order.index, names))
        near = [name for name in order[last + 1:] + order[:last][::-1] if name not in names]
        done = []
        try:
            if used:
                tab.remove_cups_with(*names)
            for name in names:
                delete_loop(tab.save_dir, name)
                done.append(name)
        except (SaveRefused, OSError, ValueError) as error:
            QMessageBox.critical(self, "Not deleted", headed("Not deleted", str(error)))
        for name in done:
            tab.forget_loop(name)
        near = [name for name in (*names, *near) if name in tab.loop_items]  # those that stayed
        if from_list:
            tab.show_item(tab.loop_group)
            self.entries.choose(near[:1])
            self.entries.setFocus()
        elif done and near:
            tab.tree.setCurrentItem(tab.loop_items[near[0]])

    def question(self, names: list[str], used: str) -> str:
        """Before they are deleted. `used` says by which cups."""
        one = len(self.tab.cups_with(*names)) == 1
        if len(names) > 1:
            listed = names if len(names) <= MOST_NAMES else names[:MOST_NAMES]
            more = f"\nand {len(names) - len(listed)} more" if len(listed) < len(names) else ""
            cups = f"{used}. {'That cup goes' if one else 'Those cups go'} too.\n\n" if used else ""
            return (
                f"Delete these {len(names)} event loops?\n\n" + "\n".join(listed)
                + f"{more}\n\n{cups}Copies are kept under Backups."
            )
        name = names[0]
        if used:
            return (
                f"{name} is {used[0].lower()}{used[1:]}.\n\nDelete {name} and "
                f"{'that cup' if one else 'those cups'}? Copies are kept under Backups."
            )
        if name == DEFAULT_LOOP:
            return (
                f"Go back to the server's own {name}? The server writes it when it next uses it. "
                "A copy of yours is kept under Backups."
            )
        return f"Delete {name}? A copy is kept under Backups."

    def bad_ai_sets(self, loop: EventLoop | None = None) -> list[int]:
        """Races whose bot cars the server does not know. It uses all cars for them."""
        loop = loop or self.loop()
        known = self.tab.ai_sets
        if not loop or not known:
            return []
        return [
            index
            for index in range(len(loop.items))
            if (path := loop.get(index, "ai_set"))
            and path not in known
            and not (stays_inside(path) and (self.tab.server_dir / path).is_file())
        ]

    def fix_ai_sets(self) -> None:
        for index in self.bad_ai_sets():
            self.loop().set(index, "ai_set", current_ai_set(self.loop().get(index, "ai_set")))
        self.tab.edited()
        self.select_race()

    def jump(self) -> None:
        row = selected(self.table)  # counted from 0
        self.tab.change.emit(
            [f"eventloop select {row}"], {"track": self.loop().get(row, "track")}
        )

    def update_buttons(self) -> None:
        """A page without a loop is the list of all loops, which has other buttons."""
        tab, loop, name = self.tab, self.loop(), self.shown_loop
        row = self.selected_race()
        count = len(loop.items) if loop else 0
        can_edit = loop is not None and not tab.locked
        active = name is not None and name == tab.active_loop()

        self.badge.setText("In use")
        self.badge.setVisible(active)
        self.use_button.setVisible(name is not None and not active)
        self.update_use_button(count)
        wait = tab.locked, WAIT
        self.generate_action.setVisible(loop is not None)
        for each in (self.generate_action, self.generate_button):
            allow(each, wait, (not tab.tracks, NO_TRACKS))
        for button in (self.new_button, self.import_button):
            allow(button, wait)
        for button in (self.new_button, self.generate_button, self.import_button):
            button.setVisible(name is None)
        self.shuffle_button.setVisible(loop is not None)
        allow(self.shuffle_button, wait, (count < 2, "It has less than two races"))
        self.add_button.setVisible(loop is not None)
        allow(self.add_button, wait)
        self.copy_action.setVisible(loop is not None)
        allow(self.copy_action, wait, (loop is not None and loop.changed, SAVE))
        nowhere = len(tab.loop_items) < 2 and tab.cups is None
        allow(self.editor.add_button, (nowhere, "There is no other event loop"))
        self.update_rename_action()
        self.update_cup_actions(count)
        self.update_delete_action()
        self.more_button.setVisible(
            self.copy_action.isVisible() or self.delete_action.isVisible()
        )
        self.table.set_handles(can_edit)
        self.reorder.set_enabled(can_edit)

        # The server counts races in the loop it runs: an unsaved choice would point elsewhere.
        unsaved = (tab.config and tab.config.changed) or (loop and loop.changed)
        waits = tab.waits("loop", bool(unsaved))
        self.jump_button.setVisible(tab.can_send and active)
        one = len(self.selected_races()) == 1
        allow(self.jump_button, (waits, waits), (tab.changing, WAIT), (not one, "Select one race"))

        bad = len(self.bad_ai_sets())
        self.ai_note.setText(
            f"{bad} of {count} races name bot cars that the server does not know. It uses all cars."
        )
        self.ai_note.setVisible(bad > 0)
        self.ai_button.setVisible(bad > 0)
        allow(self.ai_button, wait)

        self.count.setVisible(not self.table.isHidden() and not self.compact)
        self.settings_action.setVisible(self.compact)  # a click opens them only for one race
        allow(self.settings_action, wait)
        self.show_side(row >= 0)
        self.editor.setEnabled(can_edit)

    def update_use_button(self, races: int) -> None:
        """A stopped server only gets the choice. A running one switches at once."""
        tab = self.tab
        if tab.running:
            allow(
                self.use_button,
                (any(file.changed for file in tab.files()), SAVE),
                (not races, "It has no races"),
                (tab.locked or not tab.can_send or tab.changing, WAIT),
                tip="Switch the server to this event loop now. It starts from race 1.",
            )
        else:
            allow(self.use_button, (tab.locked, WAIT))

    def update_cup_actions(self, count: int) -> None:
        tab, cups, chosen = self.tab, self.tab.cups, len(self.selected_races())
        self.split_action.setVisible(count > 0 and cups is not None)
        full = cups is not None and cups.full
        allow(self.split_action, (tab.locked, WAIT))
        allow(self.cup_action, (tab.locked, WAIT), (full, FULL), (not chosen, "Select races first"))

    def update_rename_action(self) -> None:
        """The cups and the settings that use it are saved with it, so nothing else may wait."""
        tab, name, loop = self.tab, self.shown_loop, self.loop()
        self.rename_action.setVisible(loop is not None)
        unsaved = loop is not None and (
            loop.changed
            or (tab.cups is not None and tab.cups.changed
                and bool(tab.cups_with(name) or tab.saved_cups_use(name)))
            or (tab.config.changed and name in (tab.active_loop(), tab.loop_at_load))
        )
        used = name in (tab.active_loop(), tab.loop_at_load)
        allow(
            self.rename_action,
            (tab.locked, WAIT),
            (tab.running and used, STOP),  # it has the name in its settings
            (unsaved, SAVE),
        )

    def update_delete_action(self) -> None:
        name = self.shown_loop
        self.delete_action.setVisible(
            name is not None and loop_path(self.tab.save_dir, name).exists()
        )
        self.allow_delete(self.delete_action, [name] if name else [])
        chosen = self.entries.chosen() if name is None else []
        self.delete_button.setVisible(name is None)
        self.open_action.setVisible(len(chosen) == 1)
        self.allow_delete(self.delete_button, chosen)

    def allow_delete(self, target: Source, names: list[str]) -> None:
        tab, one = self.tab, len(names) == 1
        default = DEFAULT_LOOP in names
        # Both the saved and the unsaved choice count, so that Revert cannot lead to a missing loop.
        in_use = [name for name in names if name in (tab.active_loop(), tab.loop_at_load)]
        missing = [name for name in names if not loop_path(tab.save_dir, name).exists()]
        which = "It" if one else plain("".join(in_use[:1] or missing[:1]))
        in_cup = tab.used_by(DEFAULT_LOOP) if default else ""
        target.setText("Reset…" if default and one else "Delete…")
        # The cup would go too. default_loop comes back only when the server uses it.
        allow(
            target,
            (tab.locked, WAIT),
            (not names, "Select event loops first"),
            (default and not one, f"{DEFAULT_LOOP} can only be reset. Select it alone for that"),
            (in_use and not default, f"{which} is in use"),
            (in_use and tab.running, STOP),
            (in_cup, plain(in_cup)),
            (missing, f"{which} has no file yet"),
            tip=plain(tab.used_by(*names)),
        )
