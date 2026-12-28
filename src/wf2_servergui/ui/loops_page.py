"""The Events tab's page of one event loop."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMessageBox, QPushButton

from wf2_servergui.core.events import (
    DEFAULT_LOOP,
    EventLoop,
    current_ai_set,
    delete_loop,
    loop_path,
)

from .event_editor import EventEditor
from .race_page import RacePage, button_row, update_row

if TYPE_CHECKING:
    from .events_tab import EventsTab


class LoopsPage(RacePage):
    def __init__(self, tab: EventsTab) -> None:
        super().__init__(tab)
        self.shown_loop: str | None = None
        self.table.itemSelectionChanged.connect(self.select_race)
        self.jump_button = QPushButton("Jump to this race")
        self.jump_button.clicked.connect(self.jump)
        self.new_button = QPushButton("New…")
        self.new_button.setToolTip("Make an empty event loop")
        self.new_button.clicked.connect(lambda: tab.create(None))
        self.copy_button = QPushButton("Copy…")
        self.copy_button.setToolTip("Make a new event loop from this one")
        self.copy_button.clicked.connect(
            lambda: tab.create(loop_path(tab.save_dir, self.shown_loop))
        )
        self.delete_button = QPushButton()
        self.delete_button.setObjectName("danger")
        self.delete_button.clicked.connect(self.delete_loop)
        self.use_button = QPushButton("Use this event loop")
        self.use_button.clicked.connect(self.use_loop)
        for button in (
            self.jump_button,
            self.new_button,
            self.copy_button,
            self.delete_button,
            self.use_button,
        ):
            self.top.addWidget(button)
        self.ai_note = QLabel()
        self.ai_note.setWordWrap(True)
        self.ai_button = QPushButton("Update names")
        self.ai_button.clicked.connect(self.fix_ai_sets)
        row = QHBoxLayout()
        row.addWidget(self.ai_note, 1)
        row.addWidget(self.ai_button)
        self.body.insertLayout(self.body.indexOf(self.table), row)
        self.editor = EventEditor()
        self.editor.changed.connect(tab.edited)
        row, self.edit_buttons = button_row(
            {
                "Move up": lambda: self.move_race(-1),
                "Move down": lambda: self.move_race(1),
                "Duplicate": self.duplicate,
                "Remove": self.remove,
            }
        )
        row.addWidget(self.editor.apply_button)
        row.addStretch()
        self.body.addLayout(row)
        self.body.addWidget(self.editor)
        self.body.addStretch()

    def leave(self) -> None:
        self.shown_loop = None

    def loop(self) -> EventLoop | None:
        return self.tab.loops.get(self.shown_loop)

    def show_loops(self) -> None:
        self.show_text("Event loops", "The races that the server runs, in order. One is in use.")

    def show_loop(self, name: str) -> None:
        self.shown_loop = name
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
        self.show_rows(name, self.tab.used_by(name), loop.rows())
        self.table.selectRow(0)

    def show_again(self) -> None:
        """After a change. Keeps the selected race."""
        if loop := self.loop():
            row, bar = self.table.currentRow(), self.table.verticalScrollBar()
            position = bar.value()
            with QSignalBlocker(self.table):
                self.show_rows(self.shown_loop, self.tab.used_by(self.shown_loop), loop.rows())
                self.table.selectRow(min(row, self.table.rowCount() - 1))
            bar.setValue(position)

    def restructured(self, row: int) -> None:
        self.tab.edited()
        self.table.selectRow(min(row, self.table.rowCount() - 1))
        self.select_race()

    def select_race(self) -> None:
        loop, row = self.loop(), self.table.currentRow()
        selected = loop is not None and 0 <= row < len(loop.items)
        self.editor.load(loop if selected else None, row)
        self.update_buttons()

    def move_race(self, step: int) -> None:
        row = self.table.currentRow()
        self.loop().move(row, row + step)
        self.restructured(row + step)

    def duplicate(self) -> None:
        self.restructured(self.loop().duplicate(self.table.currentRow()))

    def remove(self) -> None:
        row = self.table.currentRow()
        self.loop().remove(row)
        self.restructured(row)

    def use_loop(self) -> None:
        self.tab.config.game["event loop name"] = self.shown_loop
        self.tab.edited()

    def delete_loop(self) -> None:
        name = self.shown_loop
        text = f"Delete {name}? Its file is renamed to a .bak file in the save folder."
        if name == DEFAULT_LOOP:
            text = (
                f"Go back to the server's own {name}? The server writes it when it starts with "
                "this event loop in use. The current file is renamed to a .bak file."
            )
        if not self.tab.confirmed("Event loop", text):
            return
        try:
            delete_loop(self.tab.save_dir, name)
        except OSError as error:
            QMessageBox.critical(self, "Not deleted", str(error))
            return
        self.tab.forget_loop(name)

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
            and not (self.tab.server_dir / path).is_file()
        ]

    def fix_ai_sets(self) -> None:
        for index in self.bad_ai_sets():
            self.loop().set(index, "ai_set", current_ai_set(self.loop().get(index, "ai_set")))
        self.tab.edited()
        self.select_race()

    def jump(self) -> None:
        row = self.table.currentRow()  # counted from 0
        self.tab.change.emit(
            [f"eventloop select {row}"], {"track": self.loop().get(row, "track")}
        )

    def update_buttons(self) -> None:
        tab, loop, name = self.tab, self.loop(), self.shown_loop
        selected = bool(self.table.selectedItems())
        row = self.table.currentRow() if loop and selected else -1
        count = len(loop.items) if loop else 0
        can_edit = loop is not None and not tab.locked
        active = name is not None and name == tab.active_loop()

        # The server counts races in the loop it runs: an unsaved choice would point elsewhere.
        running = (
            tab.can_send and active and not tab.config.changed and not (loop and loop.changed)
        )
        self.jump_button.setVisible(running)
        self.jump_button.setText("Changing…" if tab.changing else "Jump to this race")
        self.jump_button.setEnabled(running and not tab.changing and selected)
        self.jump_button.setToolTip("" if selected else "Select a race in the list first")

        self.new_button.setEnabled(not tab.locked)
        self.copy_button.setVisible(loop is not None)
        self.copy_button.setEnabled(can_edit and not loop.changed)
        self.update_delete_button()
        self.use_button.setVisible(name is not None)
        self.use_button.setText("In use" if active else "Use this event loop")
        self.use_button.setEnabled(not active and not tab.locked)

        bad = len(self.bad_ai_sets())
        self.ai_note.setText(
            f"{bad} of {count} races name bot cars that the server does not know. It uses all cars."
        )
        self.ai_note.setVisible(bad > 0)
        self.ai_button.setVisible(bad > 0)
        self.ai_button.setEnabled(can_edit)

        for button in (*self.edit_buttons.values(), self.editor.apply_button):
            button.setVisible(loop is not None)
        update_row(self.edit_buttons, row, count, tab.locked)
        self.editor.apply_button.setEnabled(can_edit and row >= 0)
        self.editor.setVisible(row >= 0)
        self.editor.setEnabled(can_edit)

    def update_delete_button(self) -> None:
        tab, name = self.tab, self.shown_loop
        exists = name is not None and loop_path(tab.save_dir, name).exists()
        default = name == DEFAULT_LOOP
        # Both the saved and the unsaved choice count, so that Revert cannot lead to a missing loop.
        in_use = not default and name in (tab.active_loop(), tab.loop_at_load)
        in_cup = tab.used_by(name) if exists else ""
        self.delete_button.setVisible(exists)
        self.delete_button.setText("Reset…" if default else "Delete…")
        self.delete_button.setEnabled(not (tab.locked or in_use or in_cup))
        self.delete_button.setToolTip(in_cup or ("It is in use" if in_use else ""))
