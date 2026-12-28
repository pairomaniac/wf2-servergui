from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QModelIndex, QSignalBlocker, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTreeWidget,
    QTreeWidgetItem,
    QTreeWidgetItemIterator,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core import live
from wf2_servergui.core.cups import FILE_NAME as CUPS_FILE
from wf2_servergui.core.cups import MAX_CUPS, CupFile, cup_loop_path, cup_loops, reset_cups
from wf2_servergui.core.events import (
    DEFAULT_LOOP,
    Event,
    EventLoop,
    create_loop,
    current_ai_set,
    delete_loop,
    event_loops,
    loop_path,
    read_events,
)
from wf2_servergui.core.files import ListFile
from wf2_servergui.core.server_config import ServerConfig
from wf2_servergui.core.track_map import read_map
from wf2_servergui.core.tracks import DERBIES, Track, weathers

from .cup_editor import CupEditor
from .event_editor import MODES, EventEditor, mode_name
from .notice import running_note
from .track_map import TrackMapView

HEADERS = ["#", "Track", "Layout", "Race", "Laps", "Time", "Bots"]
TYPES = 3  # the column of the race types
SHOW = Qt.ItemDataRole.UserRole  # function that shows the entry on the right
KEY = SHOW + 1  # tells the entries apart, also after the files are read again


class Title(QLabel):
    """One line that is cut with an ellipsis, so that a long name does not widen the window."""

    def minimumSizeHint(self) -> QSize:
        return QSize(1, super().minimumSizeHint().height())

    def paintEvent(self, _event) -> None:  # noqa: N802
        text = self.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideRight, self.width()
        )
        flags = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        QPainter(self).drawText(self.rect(), flags, text)


class EventsTab(QWidget):
    """Event loops, cups and all tracks on the left, the selected one on the right."""

    changed = Signal()
    # Commands for the server's console, and the values that the race should have after them.
    change = Signal(list, dict)
    message = Signal(str)  # for the status bar

    def __init__(self) -> None:
        super().__init__()
        self.config: ServerConfig | None = None
        self.server_dir: Path | None = None
        self.tracks: list[Track] = []
        self.ai_sets: dict[str, str] = {}
        self.damage: dict[str, str] = {}
        self.loops: dict[str, EventLoop] = {}  # opened ones, with their unsaved changes
        self.locked = False
        self.can_send = False
        self.changing = False  # a command is on its way
        self.loop_items: dict[str, QTreeWidgetItem] = {}
        self.shown_loop: str | None = None
        self.shown_track: Track | None = None
        self.tracks_shown = False
        self.shown_tracks: list[Track] = []  # the rows of the Tracks page
        self.cups: CupFile | None = None
        self.shown_cup = -1
        self.cups_shown = False  # the Cups heading or one of the cups
        self.loops_shown = False  # the Event loops heading or one of the loops
        self.loop_at_load = ""  # the loop in use according to the saved file

        self.tree = QTreeWidget()
        self.tree.setObjectName("sidebar")
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(False)
        self.tree.setItemsExpandable(False)
        self.tree.setIndentation(12)
        self.tree.setMinimumWidth(150)
        self.tree.currentItemChanged.connect(self.show_item)

        self.title = Title()
        font = self.title.font()
        font.setPointSizeF(font.pointSizeF() * 1.4)
        font.setBold(True)
        self.title.setFont(font)
        self.use_button = QPushButton("Use this event loop")
        self.use_button.clicked.connect(self.use_loop)
        self.play_button = QPushButton("Play now")
        self.play_button.clicked.connect(self.play_track)
        self.type_filter = QComboBox()
        self.type_filter.setToolTip("Show only the layouts that allow a race type")
        self.type_filter.currentIndexChanged.connect(self.filter_tracks)
        self.weather = QComboBox()
        self.weather.setToolTip("Weather for Play now. It lasts until the next track.")
        self.jump_button = QPushButton("Jump to this race")
        self.jump_button.clicked.connect(self.jump)
        self.add_button = QPushButton()
        self.add_button.setToolTip("Choose the event loop to add to")
        self.add_menu = QMenu(self)
        self.add_menu.aboutToShow.connect(self.fill_add_menu)
        self.add_button.setMenu(self.add_menu)
        self.copy_button = QPushButton("Copy…")
        self.copy_button.setToolTip("Make a new event loop from this one")
        self.copy_button.clicked.connect(
            lambda: self.create(loop_path(self.save_dir, self.shown_loop))
        )
        self.new_loop_button = QPushButton("New…")
        self.new_loop_button.setToolTip("Make an empty event loop")
        self.new_loop_button.clicked.connect(lambda: self.create(None))
        self.delete_button = QPushButton()
        self.delete_button.setObjectName("danger")
        self.delete_button.clicked.connect(self.delete_loop)
        self.reset_cups_button = QPushButton("Reset…")
        self.reset_cups_button.setObjectName("danger")
        self.reset_cups_button.setToolTip("Go back to the cups that come with the server")
        self.reset_cups_button.clicked.connect(self.reset_cups)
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
        self.edit_buttons["Remove"].setObjectName("danger")
        self.edit_races_button = QPushButton("Edit races…")
        self.edit_races_button.clicked.connect(self.edit_cup_races)
        self.cup_buttons = {}
        for label, action in (
            ("Move cup up", lambda: self.move_cup(-1)),
            ("Move cup down", lambda: self.move_cup(1)),
            ("Duplicate cup", self.duplicate_cup),
            ("Remove cup", self.remove_cup),
        ):
            button = QPushButton(label)
            button.clicked.connect(action)
            self.cup_buttons[label] = button
        self.cup_buttons["Remove cup"].setObjectName("danger")
        self.cup_editor = CupEditor()
        self.cup_editor.changed.connect(self.cup_edited)
        self.start_cup_button = QPushButton("Start this cup")
        self.start_cup_button.clicked.connect(
            lambda: self.change.emit([f"cup start {self.shown_cup + 1}"], {})  # counted from 1
        )
        self.end_cup_button = QPushButton("End cup")
        self.end_cup_button.setToolTip("Ends the cup that is being played, whichever it is")
        self.end_cup_button.clicked.connect(lambda: self.change.emit(["cup abandon"], {}))
        self.new_cup_button = QPushButton("New cup")
        self.new_cup_button.clicked.connect(self.new_cup)
        self.ai_note = QLabel()
        self.ai_note.setWordWrap(True)
        self.ai_button = QPushButton("Update names")
        self.ai_button.clicked.connect(self.fix_ai_sets)
        self.editor = EventEditor()
        self.editor.changed.connect(self.edited)
        self.text = QLabel()
        self.about = QLabel()  # the selected track
        for label in (self.title, self.text, self.about):
            label.setTextFormat(Qt.TextFormat.PlainText)
        for label in (self.text, self.about):
            label.setWordWrap(True)
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self.map = TrackMapView()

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
            self.type_filter,
            self.weather,
            self.play_button,
            self.add_button,
            self.jump_button,
            self.new_loop_button,
            self.copy_button,
            self.delete_button,
            self.use_button,
            self.reset_cups_button,
            self.new_cup_button,
            self.start_cup_button,
            self.end_cup_button,
        ):
            button.hide()  # or the window opens wide enough for all of them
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
        layout.addWidget(self.about)
        layout.addWidget(self.map, 1)
        edit_row = QHBoxLayout()
        for button in self.edit_buttons.values():
            edit_row.addWidget(button)
        edit_row.addWidget(self.editor.apply_button)
        edit_row.addWidget(self.edit_races_button)
        edit_row.addStretch()
        layout.addLayout(edit_row)
        layout.addWidget(self.editor)
        layout.addWidget(self.cup_editor)
        cup_row = QHBoxLayout()
        for button in self.cup_buttons.values():
            cup_row.addWidget(button)
        cup_row.addStretch()
        layout.addLayout(cup_row)
        layout.addStretch()
        split = QSplitter()
        split.addWidget(self.tree)
        split.addWidget(right)
        split.setSizes([260, 780])
        split.setStretchFactor(1, 1)
        split.setChildrenCollapsible(False)
        self.running_note = running_note("event loops and cups")
        layout = QVBoxLayout(self)
        layout.addWidget(self.running_note)
        layout.addWidget(split, 1)

    def set_game_data(
        self,
        server_dir: Path | None,
        tracks: list[Track],
        ai_sets: dict[str, str],
        cars: dict[str, str],
        damage: dict[str, str],
    ) -> None:
        self.server_dir = server_dir
        self.tracks = tracks
        self.ai_sets = ai_sets
        self.damage = damage
        allowed = {mode for track in tracks for mode in track.modes}
        with QSignalBlocker(self.type_filter):
            chosen = self.type_filter.currentData()
            self.type_filter.clear()
            self.type_filter.addItem("All race types", "")
            for mode in [*(m for m in MODES if m in allowed), *sorted(allowed - MODES.keys())]:
                self.type_filter.addItem(mode_name(mode), mode)
            self.type_filter.setCurrentIndex(max(self.type_filter.findData(chosen), 0))
        self.editor.set_game_data(tracks, ai_sets, damage)
        self.cup_editor.car_names = cars
        self.editor.car_names = cars

    def active_loop(self) -> str:
        name = self.config.game.get("event loop name") if self.config else None
        return name if isinstance(name, str) else ""

    def load(self, config: ServerConfig, save_dir: Path) -> None:
        self.config = config
        self.save_dir = save_dir
        current = self.tree.currentItem()
        shown = current.data(0, KEY) if current else ""
        row, position = self.table.currentRow(), self.table.verticalScrollBar().value()
        with QSignalBlocker(self.tree):
            self.tree.clear()
        self.show_item(None)
        self.loops = {}
        self.loop_at_load = self.active_loop()

        loops = self.loop_group = self.group("Event loops")
        loops.setData(0, SHOW, self.show_loops)
        active = self.active_loop()
        self.loop_items = {
            name: self.loop_entry(name)
            for name in sorted({*event_loops(save_dir), active} - {""})
        }
        self.mark_loops()

        self.cup_group = self.group("Cups")
        self.cup_group.setData(0, SHOW, self.show_cups)
        try:
            self.cups = CupFile(save_dir)
            self.cups.strict = config.strict
            self.cups_error = ""
        except (OSError, ValueError) as error:
            self.cups = None
            self.cups_error = f"The cups cannot be read: {error}"
        self.fill_cups()

        self.group("Tracks").setData(0, SHOW, self.show_tracks)
        same = self.find(shown)
        self.tree.setCurrentItem(same or self.loop_items.get(active) or loops)
        if same and (self.loop() or self.tracks_shown) and 0 <= row < self.table.rowCount():
            self.table.selectRow(row)
            self.table.verticalScrollBar().setValue(position)

    def find(self, key: str) -> QTreeWidgetItem | None:
        entries = QTreeWidgetItemIterator(self.tree)
        while item := entries.value():
            if item.data(0, KEY) == key:
                return item
            entries += 1
        return None

    def group(self, title: str) -> QTreeWidgetItem:
        item = QTreeWidgetItem(self.tree, [title])
        font = item.font(0)
        font.setBold(True)
        item.setFont(0, font)
        item.setData(0, SHOW, lambda: self.show_text(title, "Choose an entry on the left."))
        item.setData(0, KEY, f"group {title}")
        item.setExpanded(True)
        return item

    def entry(
        self, parent: QTreeWidgetItem, text: str, show: Callable, key: str
    ) -> QTreeWidgetItem:
        item = QTreeWidgetItem(parent, [text])
        item.setData(0, SHOW, show)
        item.setData(0, KEY, key)
        return item

    def loop_entry(self, name: str) -> QTreeWidgetItem:
        return self.entry(self.loop_group, name, lambda: self.show_loop(name), f"loop {name}")

    def mark_loops(self) -> None:
        for name, item in self.loop_items.items():
            in_use = " (in use)" if name == self.active_loop() else ""
            changed = " *" if name in self.loops and self.loops[name].changed else ""
            item.setText(0, name + in_use + changed)

    def show_item(self, item: QTreeWidgetItem | None) -> None:
        self.shown_loop = None
        self.shown_track = None
        self.tracks_shown = False
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.shown_cup = -1
        self.cups_shown = False
        self.loops_shown = False
        if item is not None:
            item.data(0, SHOW)()
        self.update_buttons()

    def fill_cups(self) -> None:
        with QSignalBlocker(self.tree):
            self.cup_group.takeChildren()
            for index in range(len(self.cups.items) if self.cups else 0):
                self.entry(
                    self.cup_group, "", lambda index=index: self.show_cup(index), f"cup {index}"
                )
        self.mark_cups()

    def mark_cups(self) -> None:
        for index in range(self.cup_group.childCount()):
            text = self.cups.get(index, "name") or "(no name)"
            self.cup_group.child(index).setText(0, text)
        self.cup_group.setText(0, "Cups *" if self.cups and self.cups.changed else "Cups")

    def show_cups(self) -> None:
        self.cups_shown = True
        count = len(self.cups.items) if self.cups else 0
        text = f"{count} of at most {MAX_CUPS} cups."
        if not self.cups_error and not (self.save_dir / CUPS_FILE).exists():
            text += " The server makes its own cups when it starts without any."
        self.show_text("Cups", self.cups_error or text)

    def show_cup(self, index: int) -> None:
        self.cups_shown = True
        self.shown_cup = index
        self.cup_editor.load(self.cups, index, cup_loops(self.save_dir, self.server_dir))
        self.show_cup_races()

    def show_cup_races(self) -> None:
        name = self.cups.get(self.shown_cup, "name")
        loop = self.cups.get(self.shown_cup, "loop")
        path = cup_loop_path(loop, self.save_dir, self.server_dir)
        if path.parent == self.save_dir and path.stem in self.loops:  # with unsaved changes
            self.show_rows(name, "", self.loops[path.stem].rows())
        elif loop and not path.exists():
            text = "No cup can be started until this one gets other races."
            self.show_text(name, f"{path.name} is missing. {text}")
        elif loop:
            self.show_events(name, "", path)
        else:
            text = "This cup has no races yet. Choose an event loop below: the cup runs its races."
            self.show_text(name, text)

    def cup_edited(self) -> None:
        self.show_cup_races()
        self.mark_cups()
        self.update_buttons()
        self.changed.emit()

    def new_cup(self) -> None:
        self.cups_restructured(self.cups.append_default())

    def cups_restructured(self, index: int) -> None:
        self.fill_cups()
        item = self.cup_group.child(min(index, len(self.cups.items) - 1)) or self.cup_group
        self.tree.setCurrentItem(item)
        self.show_item(item)
        self.changed.emit()

    def show_loop(self, name: str) -> None:
        self.shown_loop = name
        self.loops_shown = True
        if not loop_path(self.save_dir, name).exists() and name not in self.loops:
            text = f"{name}.becl is missing. Choose another event loop."
            if name == DEFAULT_LOOP:
                text = "The server makes this event loop when it starts."
            self.show_text(name, text)
            return
        try:
            loop = self.open(name)
        except (OSError, ValueError) as error:
            self.show_text(name, f"{name}.becl cannot be read: {error}")
            return
        self.show_rows(name, self.used_by(name), loop.rows())
        self.table.selectRow(0)

    def show_loops(self) -> None:
        self.loops_shown = True
        self.show_text("Event loops", "The races that the server runs, in order. One is in use.")

    def open(self, name: str) -> EventLoop:
        """Raises OSError or ValueError."""
        if name not in self.loops:
            self.loops[name] = EventLoop(loop_path(self.save_dir, name))
            self.loops[name].strict = self.config.strict
        return self.loops[name]

    def loop(self) -> EventLoop | None:
        return self.loops.get(self.shown_loop)

    def show_tracks(self) -> None:
        """All layouts, or those that allow the chosen race type."""
        self.tracks_shown = True
        mode = self.type_filter.currentData() or ""
        self.shown_tracks = [track for track in self.tracks if not mode or mode in track.modes]
        rows = [Event(track.id, mode, "", "", "") for track in self.shown_tracks]
        self.show_rows("Tracks", "", rows)
        for row, track in enumerate(self.shown_tracks):
            self.table.item(row, TYPES).setText(", ".join(map(mode_name, track.modes)))
        self.table.setColumnHidden(TYPES, bool(mode))
        count = f"{len(rows)} layout{'' if len(rows) == 1 else 's'}"
        self.text.setText(f"{count}. Select one for its map, or several with Ctrl or Shift.")
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)

    def filter_tracks(self) -> None:
        if self.tracks_shown:
            self.show_item(self.tree.currentItem())

    def selected_tracks(self) -> list[Track]:
        rows = sorted(index.row() for index in self.table.selectionModel().selectedRows())
        return [self.shown_tracks[row] for row in rows]

    def show_track(self) -> None:
        """The map and text of the selected layout, if it is only one."""
        selected = self.selected_tracks()
        self.shown_track = track = selected[0] if len(selected) == 1 else None
        self.about.setVisible(track is not None)
        self.map.show_map(read_map(self.server_dir, track) if track and self.server_dir else None)
        if track:
            place = " · ".join(filter(None, (track.country, f"Id: {track.id}")))
            text = track.description or track.venue_description
            self.about.setText("\n\n".join(filter(None, (text, place))))
            self.weather.clear()
            self.weather.addItem("Any weather", "")
            for weather, name in self.weathers(track.id).items():
                self.weather.addItem(name, weather)
            # The map takes room from the list, which can hide the selected row.
            QTimer.singleShot(0, self.table, lambda: self.table.scrollTo(self.table.currentIndex()))

    def weathers(self, track_id: str) -> dict[str, str]:
        track = next((track for track in self.tracks if track.id == track_id), None)
        return weathers(self.server_dir, track) if track and self.server_dir else {}

    def show_text(self, title: str, text: str) -> None:
        self.title.setText(title)
        self.text.setText(text)
        self.text.setVisible(bool(text))
        self.map.show_map(None)
        self.about.hide()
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
        # Otherwise Qt selects another row when the current one goes away.
        self.table.setCurrentIndex(QModelIndex())
        self.table.clearSelection()
        for column in range(len(HEADERS)):  # on the Tracks page there are no rules to show
            self.table.setColumnHidden(column, self.tracks_shown and column not in (1, 2, TYPES))
        self.table.horizontalHeaderItem(TYPES).setText(
            "Race types" if self.tracks_shown else HEADERS[TYPES]
        )
        self.table.setRowCount(len(events))
        for row, event in enumerate(events):
            for column, value in enumerate(self.row(event, tracks.get(event.track))):
                item = QTableWidgetItem(str(row + 1) if column == 0 else value)
                item.setToolTip(event.track)
                self.table.setItem(row, column, item)
        self.table.show()

    def row(self, event: Event, track: Track | None) -> list[str]:
        mode = event.mode or (track.modes[0] if track and track.modes else "")
        return [
            "",
            track.venue if track else event.track,
            track.layout if track else "",
            MODES.get(mode, mode),
            "–" if mode in DERBIES else event.laps,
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
                self.show_rows(self.shown_loop, self.used_by(self.shown_loop), loop.rows())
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
        if self.tracks_shown:
            self.show_track()
        loop, row = self.loop(), self.table.currentRow()
        selected = loop is not None and 0 <= row < len(loop.items)
        self.editor.load(loop if selected else None, row)
        self.update_buttons()

    def move_cup(self, step: int) -> None:
        index = self.shown_cup
        self.cups.move(index, index + step)
        self.cups_restructured(index + step)

    def duplicate_cup(self) -> None:
        self.cups_restructured(self.cups.duplicate(self.shown_cup))

    def remove_cup(self) -> None:
        index = self.shown_cup
        self.cups.remove(index)
        self.cups_restructured(index)

    def edit_cup_races(self) -> None:
        """Open the cup's event loop. One of the server's own is copied first, for this cup."""
        cup, loop = self.shown_cup, self.cups.get(self.shown_cup, "loop")
        path = cup_loop_path(loop, self.save_dir, self.server_dir)
        if path.stem in self.loop_items and path.parent == self.save_dir:
            self.tree.setCurrentItem(self.loop_items[path.stem])
            return
        name = self.create(path, "These races come with the server. Name for your own copy:")
        if name:
            self.cups.set(cup, "loop", f"{name}.becl")
            self.mark_cups()
            self.changed.emit()
            self.message.emit("The cup now uses this copy. Not saved yet.")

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

    def fill_add_menu(self) -> None:
        """All event loops, the one in use first."""
        self.add_menu.clear()
        for name in sorted(self.loop_items, key=lambda name: name != self.active_loop()):
            text = self.loop_items[name].text(0).replace("&", "&&")
            self.add_menu.addAction(text, lambda name=name: self.add_races(name))

    def add_races(self, target: str) -> None:
        try:
            loop = self.open(target)
        except (OSError, ValueError) as error:
            self.message.emit(f"{target} cannot be read: {error}")
            return
        mode = self.type_filter.currentData()
        tracks = self.selected_tracks() or self.shown_tracks
        numbers = [loop.add(track, mode) + 1 for track in tracks]
        races = f"race {numbers[0]}"
        if len(numbers) > 1:
            races = f"races {numbers[0]}-{numbers[-1]}"
        self.message.emit(f"Added to {target} as {races}. Not saved yet.")
        self.edited()

    def create(self, source: Path | None, label: str = "Name of the new event loop") -> str:
        """Returns the new event loop's name, or an empty text."""
        title = "Copy event loop" if source else "New event loop"
        name, ok = QInputDialog.getText(self, title, label)
        if not ok:
            return ""
        try:
            create_loop(self.save_dir, name.strip(), source)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Not created", str(error))
            return ""
        name = name.strip()
        self.loop_items[name] = self.loop_entry(name)
        self.tree.setCurrentItem(self.loop_items[name])
        if not source:
            self.message.emit("Add races to it from Tracks, on the left.")
        return name

    def delete_loop(self) -> None:
        name = self.shown_loop
        text = f"Delete {name}? Its file is renamed to a .bak file in the save folder."
        if name == DEFAULT_LOOP:
            text = (
                f"Go back to the server's own {name}? The server writes it when it starts with "
                "this event loop in use. The current file is renamed to a .bak file."
            )
        if not self.confirmed("Event loop", text):
            return
        try:
            delete_loop(self.save_dir, name)
        except OSError as error:
            QMessageBox.critical(self, "Not deleted", str(error))
            return
        self.loops.pop(name, None)
        if name == self.active_loop():
            self.show_item(self.loop_items[name])
        else:
            item = self.loop_items.pop(name)
            self.tree.setCurrentItem(self.loop_group)
            self.loop_group.removeChild(item)
        self.mark_loops()
        self.changed.emit()

    def reset_cups(self) -> None:
        text = (
            "Go back to the server's own cups? The server writes them when it starts. The current "
            "file is renamed to a .bak file."
        )
        if not self.confirmed("Cups", text):
            return
        try:
            reset_cups(self.save_dir)
            self.cups = CupFile(self.save_dir)
            self.cups.strict = self.config.strict
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Not reset", str(error))
            return
        self.cups_error = ""
        self.fill_cups()
        self.show_item(self.cup_group)
        self.changed.emit()

    def confirmed(self, title: str, text: str) -> bool:
        button = QMessageBox.StandardButton
        choices = button.Yes | button.Cancel
        return QMessageBox.question(self, title, text, choices, button.Cancel) == button.Yes

    def used_by(self, name: str) -> str:
        """Which cups use the event loop. Without its loop, one cup stops them all."""
        cups = [
            self.cups.get(cup, "name") or "(no name)"
            for cup in range(len(self.cups.items) if self.cups else 0)
            if self.cups.get(cup, "loop").lower() == f"{name}.becl".lower()
        ]
        return f"Used by the cup{'s' if len(cups) > 1 else ''} {', '.join(cups)}" if cups else ""

    def old_names_in_use(self) -> bool:
        """Whether the event loop in use names bot cars that the server does not know."""
        name = self.active_loop()
        if name not in self.loop_items:
            return False
        try:
            return bool(self.bad_ai_sets(self.open(name)))
        except (OSError, ValueError):
            return False

    def fix_loop_in_use(self) -> None:
        """Show the event loop in use and update its names. Saving is left to the user."""
        self.tree.setCurrentItem(self.loop_items[self.active_loop()])
        self.fix_ai_sets()

    def bad_ai_sets(self, loop: EventLoop | None = None) -> list[int]:
        """Races whose bot cars the server does not know. It uses all cars for them."""
        loop = loop or self.loop()
        if not loop or not self.ai_sets:
            return []
        return [
            index
            for index in range(len(loop.items))
            if (path := loop.get(index, "ai_set"))
            and path not in self.ai_sets
            and not (self.server_dir / path).is_file()
        ]

    def fix_ai_sets(self) -> None:
        for index in self.bad_ai_sets():
            self.loop().set(index, "ai_set", current_ai_set(self.loop().get(index, "ai_set")))
        self.edited()
        self.select_race()

    def files(self) -> list[ListFile]:
        return [*self.loops.values(), *([self.cups] if self.cups else [])]

    def clear(self) -> None:
        """Forget the opened files and their unsaved changes."""
        self.loops = {}
        self.cups = None

    def play_track(self) -> None:
        weather = self.weather.currentData()
        wanted = {"weather": weather} if weather else {}
        self.change.emit(
            [f"level {self.shown_track.id}", *live.commands(wanted)],
            {"track": self.shown_track.id, **wanted},
        )

    def jump(self) -> None:
        row = self.table.currentRow()  # counted from 0
        self.change.emit([f"eventloop select {row}"], {"track": self.loop().get(row, "track")})

    def set_locked(self, locked: bool) -> None:
        self.locked = locked
        self.update_buttons()

    def set_can_send(self, can_send: bool, changing: bool) -> None:
        self.can_send = can_send
        self.changing = changing
        self.update_buttons()

    def update_buttons(self) -> None:
        loop = self.loop()
        self.type_filter.setVisible(self.tracks_shown)
        self.play_button.setVisible(self.tracks_shown)
        ready = self.can_send and not self.changing
        self.play_button.setEnabled(ready and self.shown_track is not None)
        self.play_button.setText("Changing…" if self.changing else "Play now")
        self.jump_button.setText("Changing…" if self.changing else "Jump to this race")
        self.start_cup_button.setEnabled(ready)
        self.start_cup_button.setText("Changing…" if self.changing else "Start this cup")
        self.end_cup_button.setEnabled(ready)
        self.weather.setVisible(self.shown_track is not None and self.can_send)
        self.play_button.setToolTip(
            "Changes the track. Laps and other rules stay as they are, and so does the race type "
            "if the track allows it."
            if self.can_send and self.shown_track
            else "Select one track in the list first"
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
        self.jump_button.setEnabled(running_loop and ready and bool(self.table.selectedItems()))
        self.jump_button.setToolTip(
            "" if self.table.selectedItems() else "Select a race in the list first"
        )
        row = self.table.currentRow() if loop and self.table.selectedItems() else -1
        count = len(loop.items) if loop else 0
        can_edit = loop is not None and not self.locked
        self.editor.setVisible(row >= 0)
        self.editor.setEnabled(can_edit)
        self.editor.apply_button.setVisible(loop is not None)
        self.editor.apply_button.setEnabled(can_edit and row >= 0)

        cup = self.shown_cup if self.cups else -1  # without a config the cups are gone
        cups = len(self.cups.items) if self.cups else 0
        for buttons, shown, position, length in (
            (self.edit_buttons, loop is not None, row, count),
            (self.cup_buttons, cup >= 0, cup, cups),
        ):
            up, down, *others = buttons.values()
            for button in buttons.values():
                button.setVisible(shown)
                button.setEnabled(position >= 0 and not self.locked)
            up.setEnabled(position > 0 and not self.locked)
            down.setEnabled(0 <= position < length - 1 and not self.locked)
            if buttons is self.cup_buttons and self.cups and self.cups.full:
                others[0].setEnabled(False)
        self.edit_races_button.setVisible(cup >= 0 and bool(self.cups.get(cup, "loop")))
        self.edit_races_button.setEnabled(not self.locked)
        self.cup_editor.setVisible(cup >= 0)
        self.cup_editor.set_locked(self.locked)
        self.new_cup_button.setVisible(self.cups_shown and self.cups is not None)
        self.new_cup_button.setEnabled(not self.locked and not (self.cups and self.cups.full))
        cups_running = self.can_send and not (self.cups and self.cups.changed)
        self.start_cup_button.setVisible(cup >= 0 and cups_running)
        self.end_cup_button.setVisible(self.cups_shown and self.can_send)
        self.add_button.setVisible(self.tracks_shown and bool(self.shown_tracks))
        chosen = len(self.selected_tracks()) if self.tracks_shown else 0
        what = {0: "all ", 1: ""}.get(chosen, f"{chosen} ")
        self.add_button.setText(f"Add {what}to")
        self.add_button.setEnabled(not self.locked and bool(self.loop_items))
        self.update_loop_buttons()
        self.reset_cups_button.setVisible(
            self.cups_shown and cup < 0 and (self.save_dir / CUPS_FILE).exists()
        )
        self.reset_cups_button.setEnabled(not self.locked)
        self.copy_button.setVisible(loop is not None)
        self.copy_button.setEnabled(can_edit and not loop.changed)
        bad = len(self.bad_ai_sets())
        self.ai_note.setText(
            f"{bad} of {count} races name bot cars that the server does not know. It uses all cars."
        )
        self.ai_note.setVisible(bad > 0)
        self.ai_button.setVisible(bad > 0)
        self.ai_button.setEnabled(can_edit)

        in_use = self.shown_loop == self.active_loop()
        self.use_button.setVisible(self.shown_loop is not None)
        self.use_button.setText("In use" if in_use else "Use this event loop")
        self.use_button.setEnabled(not in_use and not self.locked)

    def update_loop_buttons(self) -> None:
        name = self.shown_loop
        self.new_loop_button.setVisible(self.loops_shown)
        self.new_loop_button.setEnabled(not self.locked)
        exists = name is not None and loop_path(self.save_dir, name).exists()
        default = name == DEFAULT_LOOP
        # Both the saved and the unsaved choice count, so that Revert cannot lead to a missing loop.
        in_use = not default and name in (self.active_loop(), self.loop_at_load)
        in_cup = self.used_by(name) if exists else ""
        self.delete_button.setVisible(exists)
        self.delete_button.setText("Reset…" if default else "Delete…")
        self.delete_button.setEnabled(not (self.locked or in_use or in_cup))
        self.delete_button.setToolTip(in_cup or ("It is in use" if in_use else ""))
