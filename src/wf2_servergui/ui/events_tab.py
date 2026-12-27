from collections.abc import Callable
from itertools import groupby
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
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
    cup_loop_path,
    event_loops,
    read_cups,
    read_events,
)
from wf2_servergui.core.server_config import ServerConfig
from wf2_servergui.core.tracks import Track

HEADERS = ["#", "Track", "Layout", "Race", "Weather", "Laps", "Time", "Bots"]
MODES = {
    "bangerrace": "Banger race",
    "deathmatch": "Deathmatch",
    "folkrace": "Folk race",
    "suiciderace": "Suicide race",
    "waypointrace": "Waypoint race",
}
SHOW = Qt.ItemDataRole.UserRole  # function that shows the entry on the right


class EventsTab(QWidget):
    """Event loops, cups and all tracks on the left, the selected one on the right."""

    changed = Signal()
    command = Signal(str)  # for the server's console

    def __init__(self) -> None:
        super().__init__()
        self.config: ServerConfig | None = None
        self.server_dir: Path | None = None
        self.tracks: list[Track] = []
        self.weathers: dict[str, str] = {}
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
        self.table.itemSelectionChanged.connect(self.update_buttons)
        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)

        top = QHBoxLayout()
        top.addWidget(self.title, 1)
        for button in (self.play_button, self.jump_button, self.use_button):
            top.addWidget(button)
        right = QWidget()
        layout = QVBoxLayout(right)
        layout.setContentsMargins(8, 0, 0, 0)
        layout.addLayout(top)
        layout.addWidget(self.text)
        layout.addWidget(self.table, 1)
        layout.addStretch()
        split = QSplitter()
        split.addWidget(self.tree)
        split.addWidget(right)
        split.setSizes([260, 780])
        split.setStretchFactor(1, 1)
        split.setChildrenCollapsible(False)
        QVBoxLayout(self).addWidget(split)

    def set_game_data(
        self, server_dir: Path | None, tracks: list[Track], weathers: dict[str, str]
    ) -> None:
        self.server_dir = server_dir
        self.tracks = tracks
        self.weathers = weathers

    def active_loop(self) -> str:
        name = self.config.game.get("event loop name") if self.config else None
        return name if isinstance(name, str) else ""

    def load(self, config: ServerConfig, save_dir: Path) -> None:
        self.config = config
        self.save_dir = save_dir
        self.tree.clear()

        loops = self.group("Event loops")
        active = self.active_loop()
        self.loop_items = {
            name: self.entry(loops, name, lambda name=name: self.show_loop(name))
            for name in sorted({*event_loops(save_dir), active} - {""})
        }
        self.mark_active()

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
        self.tree.setCurrentItem(self.loop_items.get(active) or loops)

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

    def mark_active(self) -> None:
        for name, item in self.loop_items.items():
            item.setText(0, f"{name} (in use)" if name == self.active_loop() else name)

    def show_item(self, item: QTreeWidgetItem | None) -> None:
        self.shown_loop = None
        self.shown_track = None
        if item is not None:
            item.data(0, SHOW)()
        self.update_buttons()

    def show_loop(self, name: str) -> None:
        self.shown_loop = name
        self.show_events(name, "", self.save_dir / f"{name}.becl")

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
        count = f"{len(events)} race{'' if len(events) == 1 else 's'}"
        self.show_text(title, "\n\n".join(filter(None, (text, count))))
        tracks = {track.id: track for track in self.tracks}
        self.table.clearSelection()
        self.table.setRowCount(len(events))
        for row, event in enumerate(events):
            for column, value in enumerate(self.row(event, tracks.get(event.track))):
                item = QTableWidgetItem(str(row + 1) if column == 0 else value)
                item.setToolTip(f"{event.track}, weather {event.weather or 'not set'}")
                self.table.setItem(row, column, item)
        self.table.show()

    def row(self, event: Event, track: Track | None) -> list[str]:
        return [
            "",
            track.venue if track else event.track,
            track.layout if track else "",
            MODES.get(event.mode, event.mode) or "Default",
            self.weathers.get(event.weather, event.weather) or "Default",
            "–" if event.mode == "deathmatch" else event.laps,
            f"{event.minutes} min" if event.minutes else "",
            event.bots or "–",
        ]

    def use_loop(self) -> None:
        self.config.game["event loop name"] = self.shown_loop
        self.mark_active()
        self.update_buttons()
        self.changed.emit()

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
        )
        self.jump_button.setVisible(running_loop)
        self.jump_button.setEnabled(running_loop and bool(self.table.selectedItems()))
        self.jump_button.setToolTip("Select a race in the list first")
        in_use = self.shown_loop == self.active_loop()
        self.use_button.setVisible(self.shown_loop is not None)
        self.use_button.setText("In use" if in_use else "Use this event loop")
        self.use_button.setEnabled(not in_use and not self.locked)
