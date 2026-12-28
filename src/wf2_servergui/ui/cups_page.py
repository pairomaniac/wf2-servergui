"""The Events tab's page of one cup."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import QHBoxLayout, QMessageBox, QPushButton

from wf2_servergui.core.cups import FILE_NAME, MAX_CUPS, cup_loop_path, cup_loops, reset_cups

from .cup_editor import CupEditor
from .race_page import RacePage, button_row, update_row

if TYPE_CHECKING:
    from .events_tab import EventsTab


class CupsPage(RacePage):
    def __init__(self, tab: EventsTab) -> None:
        super().__init__(tab)
        self.shown_cup = -1
        self.reset_button = QPushButton("Reset…")
        self.reset_button.setObjectName("danger")
        self.reset_button.setToolTip("Go back to the cups that come with the server")
        self.reset_button.clicked.connect(self.reset_cups)
        self.new_button = QPushButton("New cup")
        self.new_button.clicked.connect(self.new_cup)
        self.start_button = QPushButton("Start this cup")
        self.start_button.clicked.connect(
            lambda: tab.change.emit([f"cup start {self.shown_cup + 1}"], {})  # counted from 1
        )
        self.end_button = QPushButton("End cup")
        self.end_button.setToolTip("Ends the cup that is being played, whichever it is")
        self.end_button.clicked.connect(lambda: tab.change.emit(["cup abandon"], {}))
        for button in (self.reset_button, self.new_button, self.start_button, self.end_button):
            self.top.addWidget(button)
        self.edit_races_button = QPushButton("Edit races…")
        self.edit_races_button.clicked.connect(self.edit_races)
        row = QHBoxLayout()
        row.addWidget(self.edit_races_button)
        row.addStretch()
        self.body.addLayout(row)
        self.editor = CupEditor()
        self.editor.changed.connect(self.cup_edited)
        self.body.addWidget(self.editor)
        row, self.edit_buttons = button_row(
            {
                "Move cup up": lambda: self.move_cup(-1),
                "Move cup down": lambda: self.move_cup(1),
                "Duplicate cup": self.duplicate,
                "Remove cup": self.remove,
            }
        )
        row.addStretch()
        self.body.addLayout(row)
        self.body.addStretch()

    def leave(self) -> None:
        self.shown_cup = -1

    def show_cups(self) -> None:
        count = len(self.tab.cups.items) if self.tab.cups else 0
        text = f"{count} of at most {MAX_CUPS} cups."
        if not self.tab.cups_error and not (self.tab.save_dir / FILE_NAME).exists():
            text += " The server makes its own cups when it starts without any."
        self.show_text("Cups", self.tab.cups_error or text)

    def show_cup(self, index: int) -> None:
        self.shown_cup = index
        self.editor.load(
            self.tab.cups, index, cup_loops(self.tab.save_dir, self.tab.server_dir)
        )
        self.show_races()

    def show_races(self) -> None:
        tab = self.tab
        name = tab.cups.get(self.shown_cup, "name")
        loop = tab.cups.get(self.shown_cup, "loop")
        path = cup_loop_path(loop, tab.save_dir, tab.server_dir)
        if path.parent == tab.save_dir and path.stem in tab.loops:  # with unsaved changes
            self.show_rows(name, "", tab.loops[path.stem].rows())
        elif loop and not path.exists():
            text = "No cup can be started until this one gets other races."
            self.show_text(name, f"{path.name} is missing. {text}")
        elif loop:
            self.show_events(name, "", path)
        else:
            text = "This cup has no races yet. Choose an event loop below: the cup runs its races."
            self.show_text(name, text)

    def cup_edited(self) -> None:
        self.show_races()
        self.tab.mark_cups()
        self.update_buttons()
        self.tab.changed.emit()

    def new_cup(self) -> None:
        self.tab.cups_restructured(self.tab.cups.append_default())

    def move_cup(self, step: int) -> None:
        index = self.shown_cup
        self.tab.cups.move(index, index + step)
        self.tab.cups_restructured(index + step)

    def duplicate(self) -> None:
        self.tab.cups_restructured(self.tab.cups.duplicate(self.shown_cup))

    def remove(self) -> None:
        index = self.shown_cup
        self.tab.cups.remove(index)
        self.tab.cups_restructured(index)

    def edit_races(self) -> None:
        """Open the cup's event loop. One of the server's own is copied first, for this cup."""
        tab = self.tab
        cup, loop = self.shown_cup, tab.cups.get(self.shown_cup, "loop")
        path = cup_loop_path(loop, tab.save_dir, tab.server_dir)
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
            "Go back to the server's own cups? The server writes them when it starts. The current "
            "file is renamed to a .bak file."
        )
        if not self.tab.confirmed("Cups", text):
            return
        try:
            reset_cups(self.tab.save_dir)
            self.tab.open_cups()
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Not reset", str(error))
            return
        self.tab.fill_cups()
        self.tab.show_item(self.tab.cup_group)
        self.tab.changed.emit()

    def update_buttons(self) -> None:
        tab, cups = self.tab, self.tab.cups
        cup = self.shown_cup if cups else -1  # without a config the cups are gone
        ready = tab.can_send and not tab.changing
        self.reset_button.setVisible(cup < 0 and (tab.save_dir / FILE_NAME).exists())
        self.reset_button.setEnabled(not tab.locked)
        self.new_button.setVisible(cups is not None)
        self.new_button.setEnabled(not tab.locked and not (cups and cups.full))
        self.start_button.setVisible(cup >= 0 and tab.can_send and not cups.changed)
        self.start_button.setText("Changing…" if tab.changing else "Start this cup")
        self.start_button.setEnabled(ready)
        self.end_button.setVisible(tab.can_send)
        self.end_button.setEnabled(ready)
        self.edit_races_button.setVisible(cup >= 0 and bool(cups.get(cup, "loop")))
        self.edit_races_button.setEnabled(not tab.locked)
        self.editor.setVisible(cup >= 0)
        self.editor.set_locked(tab.locked)
        for button in self.edit_buttons.values():
            button.setVisible(cup >= 0)
        update_row(self.edit_buttons, cup, len(cups.items) if cups else 0, tab.locked)
        if cups and cups.full:
            self.edit_buttons["Duplicate cup"].setEnabled(False)
