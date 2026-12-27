from collections.abc import Callable
from itertools import groupby
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core.events import (
    Event,
    EventLoop,
    copy_loop,
    cup_loop_path,
    event_loops,
    loop_path,
    read_cups,
    read_events,
)
from wf2_servergui.core.server_config import ServerConfig
from wf2_servergui.core.tracks import Track

from .event_editor import MODES, EventEditor

HEADERS = ["#", "Track", "Layout", "Race", "Laps", "Time", "Bots"]
SHOW = Qt.ItemDataRole.UserRole  # function that shows the entry on the right


class EventsTab(QWidget):
    """Event loops, cups and all tracks on the left, the selected one on the right."""

    changed = Signal()
    command = Signal(str)  # for the server's console
    message = Signal(str)  # for the status bar

    def __init__(self) -> None:
        super().__init__()
        self.config: ServerConfig | None = None
        self.server_dir: Path | None = None
        self.tracks: list[Track] = []
        self.ai_sets: dict[str, str] = {}
        self.loops: dict[str, EventLoop] = {}  # opened ones, with their unsaved changes
        self.target = ""  # the loop that tracks are added to
        self.locked = False
        self.can_send = False
        self.shown_loop: str | None = None
        self.shown_track: Track | None = None

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.currentItemChanged.connect(self.show_item)

        self.title = QLabel()
        font = self.title.font()
        font.setPointSizeF(font.pointSizeF() * 1.4)
        font.setBold(True)
        self.title.setFont(font)
        self.use_button = QPushButton("Use this event loop")
        self.use_button.clicked.connect(self.use_loop)
        self.play_button = QPushButton("Play now")
        self.play_button.clicked.connect(self.play_track)
        self.jump_button = QPushButton("Jump to this race")
        self.jump_button.clicked.connect(self.jump)
        self.add_button = QPushButton()
        self.add_button.clicked.connect(self.add_track)
        self.copy_button = QPushButton("Copy…")
        self.copy_button.setToolTip("Make a new event loop from this one")
        self.copy_button.clicked.connect(self.copy)
        self.edit_buttons = {}
        for label, action in (
            ("Move up", lambda: self.move(-1)),
            ("Move down", lambda: self.move(1)),
            ("Duplicate", self.duplicate),
            ("Remove", self.remove),
        ):
            button = QPushButton(label)
            button.clicked.connect(action)
            self.edit_buttons[label] = button
        self.ai_note = QLabel()
        self.ai_note.setWordWrap(True)
        self.ai_button = QPushButton("Use default")
        self.ai_button.clicked.connect(self.fix_ai_sets)
        self.editor = EventEditor()
        self.editor.changed.connect(self.edited)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        for label in (self.title, self.text):
            label.setTextFormat(Qt.TextFormat.PlainText)

        self.table = QTableWidget(0, len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.verticalHeader().hide()
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.itemSelectionChanged.connect(self.select_race)
        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)

        top = QHBoxLayout()
        top.addWidget(self.title, 1)
        for button in (
            self.play_button,
            self.add_button,
            self.jump_button,
            self.copy_button,
            self.use_button,
        ):
            top.addWidget(button)
        right = QWidget()
        layout = QVBoxLayout(right)
        layout.setContentsMargins(8, 0, 0, 0)
        layout.addLayout(top)
        layout.addWidget(self.text)
        ai_row = QHBoxLayout()
        ai_row.addWidget(self.ai_note, 1)
        ai_row.addWidget(self.ai_button)
        layout.addLayout(ai_row)
        layout.addWidget(self.table, 1)
        edit_row = QHBoxLayout()
        for button in self.edit_buttons.values():
            edit_row.addWidget(button)
        edit_row.addStretch()
        layout.addLayout(edit_row)
        layout.addWidget(self.editor)
        layout.addStretch()
        split = QSplitter()
        split.addWidget(self.tree)
        split.addWidget(right)
        split.setSizes([260, 780])
        split.setStretchFactor(1, 1)
        split.setChildrenCollapsible(False)
        QVBoxLayout(self).addWidget(split)

    def set_game_data(
        self, server_dir: Path | None, tracks: list[Track], ai_sets: dict[str, str]
    ) -> None:
        self.server_dir = server_dir
        self.tracks = tracks
        self.ai_sets = ai_sets
        self.editor.set_game_data(tracks, ai_sets)

    def active_loop(self) -> str:
        name = self.config.game.get("event loop name") if self.config else None
        return name if isinstance(name, str) else ""

    def load(self, config: ServerConfig, save_dir: Path) -> None:
        self.config = config
        self.save_dir = save_dir
        shown = self.shown_loop
        self.tree.clear()
        self.loops = {}
        self.target = self.active_loop()

        loops = self.group("Event loops")
        active = self.active_loop()
        self.loop_items = {
            name: self.entry(loops, name, lambda name=name: self.show_loop(name))
            for name in sorted({*event_loops(save_dir), active} - {""})
        }
        self.mark_loops()

        cups = self.group("Cups")
        try:
            for cup in read_cups(save_dir):
                path = cup_loop_path(cup, save_dir, self.server_dir)
                show = lambda cup=cup, path=path: self.show_events(  # noqa: E731
                    cup.name, cup.description, path
                )
                self.entry(cups, cup.name or "(no name)", show)
        except (OSError, ValueError) as error:
            text = f"The cups cannot be read: {error}"
            self.entry(cups, "Cannot be read", lambda: self.show_text("Cups", text))

        races = self.group("Single races")
        for _, layouts in groupby(self.tracks, key=lambda track: track.venue_id):
            layouts = list(layouts)
            first = layouts[0]
            text = "\n\n".join(filter(None, (first.country, first.venue_description)))
            venue = self.entry(
                races, first.venue, lambda first=first, text=text: self.show_text(first.venue, text)
            )
            for track in layouts:
                self.entry(venue, track.layout, lambda track=track: self.show_track(track))
        self.tree.setCurrentItem(self.loop_items.get(shown) or self.loop_items.get(active) or loops)

    def group(self, title: str) -> QTreeWidgetItem:
        item = QTreeWidgetItem(self.tree, [title])
        font = item.font(0)
        font.setBold(True)
        item.setFont(0, font)
        item.setData(0, SHOW, lambda: self.show_text(title, "Choose an entry on the left."))
        item.setExpanded(True)
        return item

    def entry(self, parent: QTreeWidgetItem, text: str, show: Callable) -> QTreeWidgetItem:
        item = QTreeWidgetItem(parent, [text])
        item.setData(0, SHOW, show)
        return item

    def mark_loops(self) -> None:
        for name, item in self.loop_items.items():
            in_use = " (in use)" if name == self.active_loop() else ""
            changed = " *" if name in self.loops and self.loops[name].changed else ""
            item.setText(0, name + in_use + changed)

    def show_item(self, item: QTreeWidgetItem | None) -> None:
        self.shown_loop = None
        self.shown_track = None
        if item is not None:
            item.data(0, SHOW)()
        self.update_buttons()

    def show_loop(self, name: str) -> None:
        self.shown_loop = name
        try:
            loop = self.open(name)
        except (OSError, ValueError) as error:
            self.show_text(name, f"{name}.becl cannot be read: {error}")
            return
        self.target = name
        self.show_rows(name, "", loop.rows())
        self.table.selectRow(0)

    def open(self, name: str) -> EventLoop:
        """Raises OSError or ValueError."""
        if name not in self.loops:
            self.loops[name] = EventLoop(loop_path(self.save_dir, name))
        return self.loops[name]

    def loop(self) -> EventLoop | None:
        return self.loops.get(self.shown_loop)

    def show_track(self, track: Track) -> None:
        self.shown_track = track
        text = "\n\n".join(filter(None, (track.country, track.description, f"Id: {track.id}")))
        self.show_text(f"{track.venue}: {track.layout}", text)

    def show_text(self, title: str, text: str) -> None:
        self.title.setText(title)
        self.text.setText(text)
        self.text.setVisible(bool(text))
        self.table.hide()

    def show_events(self, title: str, text: str, path: Path) -> None:
        try:
            events = read_events(path)
        except (OSError, ValueError) as error:
            self.show_text(title, f"{path.name} cannot be read: {error}")
            return
        self.show_rows(title, text, events)

    def show_rows(self, title: str, text: str, events: list[Event]) -> None:
        count = f"{len(events)} race{'' if len(events) == 1 else 's'}"
        self.show_text(title, "\n\n".join(filter(None, (text, count))))
        tracks = {track.id: track for track in self.tracks}
        self.table.clearSelection()
        self.table.setRowCount(len(events))
        for row, event in enumerate(events):
            for column, value in enumerate(self.row(event, tracks.get(event.track))):
                item = QTableWidgetItem(str(row + 1) if column == 0 else value)
                item.setToolTip(event.track)
                self.table.setItem(row, column, item)
        self.table.show()

    def row(self, event: Event, track: Track | None) -> list[str]:
        return [
            "",
            track.venue if track else event.track,
            track.layout if track else "",
            MODES.get(event.mode, event.mode),
            "–" if event.mode == "deathmatch" else event.laps,
            f"{event.minutes} min" if event.minutes else "",
            event.bots or "–",
        ]

    def use_loop(self) -> None:
        self.config.game["event loop name"] = self.shown_loop
        self.edited()

    def edited(self) -> None:
        """Show the shown loop again after a change. Keeps the selected race."""
        loop = self.loop()
        if loop:
            row, bar = self.table.currentRow(), self.table.verticalScrollBar()
            position = bar.value()
            with QSignalBlocker(self.table):
                self.show_rows(self.shown_loop, "", loop.rows())
                self.table.selectRow(min(row, self.table.rowCount() - 1))
            bar.setValue(position)
        self.mark_loops()
        self.update_buttons()
        self.changed.emit()

    def restructured(self, row: int) -> None:
        self.edited()
        self.table.selectRow(min(row, self.table.rowCount() - 1))
        self.select_race()

    def select_race(self) -> None:
        loop, row = self.loop(), self.table.currentRow()
        selected = loop is not None and 0 <= row < len(loop.events)
        self.editor.load(loop if selected else None, row)
        self.update_buttons()

    def move(self, step: int) -> None:
        row = self.table.currentRow()
        self.loop().move(row, row + step)
        self.restructured(row + step)

    def duplicate(self) -> None:
        self.restructured(self.loop().duplicate(self.table.currentRow()))

    def remove(self) -> None:
        row = self.table.currentRow()
        self.loop().remove(row)
        self.restructured(row)

    def add_track(self) -> None:
        try:
            loop = self.open(self.target)
        except (OSError, ValueError) as error:
            self.message.emit(f"{self.target} cannot be read: {error}")
            return
        number = loop.add(self.shown_track) + 1
        self.message.emit(f"Added to {self.target} as race {number}. Not saved yet.")
        self.edited()

    def copy(self) -> None:
        name, ok = QInputDialog.getText(self, "Copy event loop", "Name of the new event loop")
        if not ok:
            return
        try:
            copy_loop(self.save_dir, self.shown_loop, name.strip())
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Not copied", str(error))
            return
        name = name.strip()
        parent = self.loop_items[self.shown_loop].parent()
        self.loop_items[name] = self.entry(parent, name, lambda: self.show_loop(name))
        self.tree.setCurrentItem(self.loop_items[name])

    def bad_ai_sets(self) -> list[int]:
        """Races whose AI set is not in the server's files: the server rejects those."""
        loop = self.loop()
        if not loop or not self.ai_sets:
            return []
        return [
            index
            for index in range(len(loop.events))
            if (path := loop.get(index, "ai_set"))
            and path not in self.ai_sets
            and not (self.server_dir / path).is_file()
        ]

    def fix_ai_sets(self) -> None:
        for index in self.bad_ai_sets():
            self.loop().set(index, "ai_set", "")
        self.edited()
        self.select_race()

    def changed_loops(self) -> list[EventLoop]:
        return [loop for loop in self.loops.values() if loop.changed]

    def problems(self) -> list[str]:
        return [
            f"{loop.path.stem}, {problem}"
            for loop in self.changed_loops()
            for problem in loop.problems()
        ]

    def play_track(self) -> None:
        self.command.emit(f"level {self.shown_track.id}")

    def jump(self) -> None:
        self.command.emit(f"eventloop select {self.table.currentRow()}")  # counted from 0

    def set_locked(self, locked: bool) -> None:
        self.locked = locked
        self.update_buttons()

    def set_can_send(self, can_send: bool) -> None:
        self.can_send = can_send
        self.update_buttons()

    def update_buttons(self) -> None:
        loop = self.loop()
        self.play_button.setVisible(self.shown_track is not None)
        self.play_button.setEnabled(self.can_send)
        self.play_button.setToolTip(
            "Changes the track. Race type, laps and other rules stay as they are."
            if self.can_send
            else "The server is not running"
        )
        # The server counts races in the loop it runs: an unsaved choice would point elsewhere.
        running_loop = (
            self.can_send
            and self.shown_loop is not None
            and self.shown_loop == self.active_loop()
            and not self.config.changed
            and not (loop and loop.changed)
        )
        self.jump_button.setVisible(running_loop)
        self.jump_button.setEnabled(running_loop and bool(self.table.selectedItems()))
        self.jump_button.setToolTip("Select a race in the list first")
        row = self.table.currentRow() if loop and self.table.selectedItems() else -1
        count = len(loop.events) if loop else 0
        can_edit = loop is not None and not self.locked
        for label, button in self.edit_buttons.items():
            button.setVisible(loop is not None)
            button.setEnabled(can_edit and row >= 0)
        if can_edit and row >= 0:
            self.edit_buttons["Move up"].setEnabled(row > 0)
            self.edit_buttons["Move down"].setEnabled(row < count - 1)
        self.editor.setVisible(row >= 0)
        self.editor.setEnabled(can_edit)
        self.add_button.setVisible(self.shown_track is not None and bool(self.target))
        self.add_button.setText(f"Add to {self.target}")
        self.add_button.setEnabled(not self.locked)
        self.copy_button.setVisible(loop is not None)
        self.copy_button.setEnabled(can_edit and not loop.changed)
        bad = len(self.bad_ai_sets())
        self.ai_note.setText(f"{bad} of {count} races name bot cars that the server rejects.")
        self.ai_note.setVisible(bad > 0)
        self.ai_button.setVisible(bad > 0)
        self.ai_button.setEnabled(can_edit)

        in_use = self.shown_loop == self.active_loop()
        self.use_button.setVisible(self.shown_loop is not None)
        self.use_button.setText("In use" if in_use else "Use this event loop")
        self.use_button.setEnabled(not in_use and not self.locked)
