"""Layout mockup for wf2-servergui. Dummy data only: reads and writes no server files.

Run:          python ui_mockup.py
Screenshots:  python ui_mockup.py --shots DIR
"""
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

SERVER_FLAGS = [
    ("leader enabled", "Race director"),
    ("idle kicker disabled", "Don't kick idle players"),
    ("race end timer disabled", "No timeout after the first finisher"),
    ("event loop disabled", "Don't advance through the event loop"),
    ("hide default user liveries", "Hide custom liveries of normal users"),
    ("disable auto-admin", "Don't make the host's Steam account admin"),
    ("cup auto rotate", "Run cups back to back without voting"),
]
RULE_FLAGS = [
    ("disable car resets", "No car resets"),
    ("disable wrong way limiter", "No wrong-way limiter"),
    ("disable upgrades", "No upgrades"),
    ("disable tuning", "No tuning"),
]
MODES = ["bangerrace", "deathmatch", "suiciderace", "waypointrace"]
START_ORDERS = ["random", "points", "points reversed", "last race", "last race reversed"]
# Tracks without an entry fall back to their id. Real names come from the installed game files.
TRACK_NAMES = {"track01_1": "FinnCross Circuit", "track10_1": "Crash Canyon - Waypoint Race"}
OWN_ARGUMENTS = ("--server", "--local-server", "--save-dir")
EVENTS = [
    ("track01_1", "bangerrace", "track01_1", 5, 5, 8),
    ("track07_1_rev", "bangerrace", "track07_1_bluesky_2", 4, 5, 8),
    ("track06_2", "deathmatch", "track06_1", 1, 5, 12),
    ("track09_5", "suiciderace", "track09_1_sunset_2", 6, 3, 8),
    ("track10_1", "waypointrace", "track10_1", 1, 10, 8),
]


def spin(low, high, value, suffix="", step=1):
    box = QSpinBox()
    box.setRange(low, high)
    box.setValue(value)
    box.setSuffix(suffix)
    box.setSingleStep(step)
    return box


def combo(items, current=None, editable=False):
    box = QComboBox()
    box.addItems(items)
    box.setEditable(editable)
    if editable:  # long names must not widen the panel
        box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        box.setMinimumContentsLength(16)
    if current is not None:
        box.setCurrentText(current)
    return box


def row(*widgets, stretch=True):
    layout = QHBoxLayout()
    for widget in widgets:
        layout.addWidget(widget)
    if stretch:
        layout.addStretch()
    return layout


def table(headers, stretch_column):
    widget = QTableWidget(0, len(headers))
    widget.setHorizontalHeaderLabels(headers)
    widget.verticalHeader().hide()
    widget.setSelectionBehavior(QAbstractItemView.SelectRows)
    widget.setSelectionMode(QAbstractItemView.SingleSelection)
    widget.setEditTriggers(QAbstractItemView.NoEditTriggers)
    header = widget.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeToContents)
    header.setSectionResizeMode(stretch_column, QHeaderView.Stretch)
    return widget


def track_label(track):
    name = TRACK_NAMES.get(track)
    return f"{name} ({track})" if name else track


def add_row(widget, values):
    index = widget.rowCount()
    widget.insertRow(index)
    for column, value in enumerate(values):
        widget.setItem(index, column, QTableWidgetItem(str(value)))


def flag_box(title, flags, checked=()):
    group = QGroupBox(title)
    layout = QVBoxLayout(group)
    for token, label in flags:
        check = QCheckBox(label)
        check.setToolTip(f"Writes the flag: {token}")
        check.setChecked(token in checked)
        layout.addWidget(check)
    layout.addStretch()
    return group


def scrollable(widget):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.NoFrame)
    area.setWidget(widget)
    return area


def restriction_box():
    group = QGroupBox("Car restrictions")
    layout = QVBoxLayout(group)
    cars = table(["Car", "Rule"], 0)
    cars.setMinimumHeight(90)
    layout.addWidget(cars)
    layout.addLayout(row(QPushButton("Add car"), QPushButton("Remove")))
    return group, cars


class ServerTab(QWidget):
    def __init__(self):
        super().__init__()
        identity = QGroupBox("Identity")
        form = QFormLayout(identity)
        self.name = QLineEdit("Test Server")
        self.name.setMaxLength(48)
        password = QLineEdit("dummy")
        password.setMaxLength(32)
        password.setEchoMode(QLineEdit.Password)
        show = QCheckBox("Show")
        show.toggled.connect(
            lambda on: password.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password)
        )
        description = QPlainTextEdit("Internal test")
        description.setFixedHeight(64)
        log_file = QLineEdit("server.log")
        log_file.setPlaceholderText("Empty = no log file")
        form.addRow("Name", self.name)
        form.addRow("Description", description)
        form.addRow("Password", row(password, show, stretch=False))
        form.addRow("Game port (UDP)", spin(1, 65535, 30100))
        form.addRow("Log file name", log_file)

        rotation = QGroupBox("Lobby and rotation")
        form = QFormLayout(rotation)
        form.addRow("Event loop", combo(["default_loop", "my_loop"]))
        form.addRow("Countdown", spin(30000, 500000, 100000, " ms", 1000))
        form.addRow("Voting time", spin(10000, 30000, 20000, " ms", 1000))

        bans = QGroupBox("Moderation")
        grid = QGridLayout(bans)
        for column, title in enumerate(("Censor", "Silence", "Suspend"), 1):
            grid.addWidget(QLabel(title), 0, column)
        rows = [("Auto-ban after reports", None), ("Automatic bans", 1), ("Admin bans", 1),
                ("Other bans", 1)]
        for index, (title, is_duration) in enumerate(rows, 1):
            grid.addWidget(QLabel(title), index, 0)
            for column, (limit, minutes) in enumerate(((4, 1440), (8, 1440), (12, 525600)), 1):
                if is_duration:
                    box = spin(1, 525600, minutes, " min", 60)
                else:
                    box = spin(0, 1000, limit)
                    box.setSpecialValueText("Off")
                grid.addWidget(box, index, column)
        grid.setColumnStretch(4, 1)

        layout = QGridLayout(self)
        layout.addWidget(identity, 0, 0)
        layout.addWidget(rotation, 1, 0)
        flags = flag_box("Server flags", SERVER_FLAGS, {"idle kicker disabled"})
        layout.addWidget(flags, 0, 1, 2, 1)
        layout.addWidget(bans, 2, 0, 1, 2)
        layout.setRowStretch(3, 1)
        layout.setColumnStretch(0, 3)
        layout.setColumnStretch(1, 2)


class EventsTab(QWidget):
    def __init__(self):
        super().__init__()
        self.events = table(["#", "Track", "Mode", "Weather", "Laps", "Min", "Bots"], 1)
        for index, event in enumerate(EVENTS, 1):
            add_row(self.events, (index, track_label(event[0]), *event[1:]))

        left = QWidget()
        layout = QVBoxLayout(left)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(row(QLabel("Event loop file"), combo(["default_loop", "my_loop"]),
                             QPushButton("New…"), QPushButton("Save as…")))
        layout.addWidget(self.events)
        layout.addLayout(row(*(QPushButton(text) for text in
                               ("Add", "Duplicate", "Remove", "Move up", "Move down"))))

        self.track = combo([track_label(event[0]) for event in EVENTS], editable=True)
        self.preview = QLabel("No preview")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setFixedSize(224, 126)
        self.preview.setFrameShape(QLabel.StyledPanel)
        self.mode = combo(MODES, editable=True)
        self.weather = combo([event[2] for event in EVENTS], editable=True)
        self.laps = spin(1, 500, 1)
        self.minutes = spin(1, 1440, 1, " min")
        self.bots = spin(0, 24, 0)
        self.selected = QGroupBox("Selected event")
        form = QFormLayout(self.selected)
        form.addRow("", self.preview)
        form.addRow("Track", self.track)
        form.addRow("Mode", self.mode)
        form.addRow("Weather", self.weather)
        form.addRow("Laps", self.laps)
        form.addRow("Time limit", self.minutes)
        form.addRow("Max cars (with bots)", spin(1, 24, 24))
        form.addRow("Bots", self.bots)
        form.addRow("AI set", combo(["career/ai-class-all.aist"], editable=True))
        form.addRow("Damage", combo(["Game default"], editable=True))
        form.addRow("Car reset delay", spin(0, 20, 2, " s"))

        right = QWidget()
        layout = QVBoxLayout(right)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.selected)
        layout.addWidget(flag_box("Event flags", RULE_FLAGS))
        layout.addWidget(restriction_box()[0])
        layout.addStretch()

        split = QSplitter()
        split.addWidget(left)
        split.addWidget(scrollable(right))
        split.setSizes([620, 400])
        split.setChildrenCollapsible(False)
        QVBoxLayout(self).addWidget(split)

        self.events.currentCellChanged.connect(lambda index, *_: self.show_event(index))
        self.events.selectRow(0)

    def show_event(self, index):
        if index < 0:
            return
        track, mode, weather, laps, minutes, bots = EVENTS[index]
        self.selected.setTitle(f"Selected event: {index + 1}")
        self.track.setCurrentText(track_label(track))
        self.mode.setCurrentText(mode)
        self.weather.setCurrentText(weather)
        self.laps.setValue(laps)
        self.minutes.setValue(minutes)
        self.bots.setValue(bots)


class CupsTab(QWidget):
    def __init__(self):
        super().__init__()
        cups = QListWidget()
        cups.addItems(["Friday Cup", "Derby Night", "Motorhome Mayhem"])
        cups.setCurrentRow(0)
        left = QWidget()
        layout = QVBoxLayout(left)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel("Cups (3 of 9)"))
        layout.addWidget(cups)
        layout.addLayout(row(QPushButton("Add"), QPushButton("Remove"), QPushButton("Up"),
                             QPushButton("Down")))

        details = QGroupBox("Cup")
        form = QFormLayout(details)
        form.addRow("Name", QLineEdit("Friday Cup"))
        form.addRow("Description", QLineEdit("Five races, points reversed"))
        form.addRow("Event loop", combo(["my_loop.becl", "Built-in: speed_tracks"]))
        form.addRow("Start order", combo(START_ORDERS, "points reversed"))

        scoring = QGroupBox("Scoring")
        form = QFormLayout(scoring)
        points = QLineEdit("30;27;25;20;19;18;17;16;15;14;13;12;11;10;9;8;7;6;5;4;3;2;1;0")
        points.setMaxLength(128)
        points.setCursorPosition(0)
        form.addRow("Points by position", points)
        form.addRow("Best lap bonus", spin(0, 1000, 3))
        form.addRow("Highest score bonus", spin(0, 1000, 0))
        form.addRow("Last race multiplier", spin(1, 4, 2, "×"))
        form.addRow("", QCheckBox("No points for bots"))

        group, cars = restriction_box()
        add_row(cars, ("motorhome", "Banned"))
        add_row(cars, ("school_bus", "Banned"))

        right = QWidget()
        layout = QVBoxLayout(right)
        layout.setContentsMargins(0, 0, 0, 0)
        for widget in (details, scoring, group):
            layout.addWidget(widget)
        layout.addStretch()
        split = QSplitter()
        split.addWidget(left)
        split.addWidget(scrollable(right))
        split.setSizes([300, 720])
        split.setChildrenCollapsible(False)
        QVBoxLayout(self).addWidget(split)


class RolesTab(QWidget):
    def __init__(self):
        super().__init__()
        roles = QGroupBox("Roles")
        layout = QVBoxLayout(roles)
        entries = table(["Steam ID", "Role"], 0)
        add_row(entries, ("76561190000000001", "admin"))
        layout.addWidget(entries)
        layout.addLayout(row(QPushButton("Add…"), QPushButton("Remove")))

        bans = QGroupBox("Bans")
        layout = QVBoxLayout(bans)
        layout.addWidget(table(["Steam ID", "Type", "Expires"], 0))
        note = QLabel("Columns are a guess: no real ban entry has been seen yet.")
        note.setEnabled(False)
        layout.addWidget(note)
        layout.addLayout(row(QPushButton("Remove ban")))

        layout = QVBoxLayout(self)
        layout.addWidget(roles)
        layout.addWidget(bans)


class LogTab(QWidget):
    def __init__(self):
        super().__init__()
        log = QPlainTextEdit("(mockup: server.log is shown here)")
        log.setReadOnly(True)
        follow = QCheckBox("Follow")
        follow.setChecked(True)
        command = QLineEdit()
        command.setPlaceholderText("Console command: only if the Proton console test succeeds")
        command.setEnabled(False)
        send = QPushButton("Send")
        send.setEnabled(False)
        layout = QVBoxLayout(self)
        layout.addLayout(row(follow, QPushButton("Open save folder")))
        layout.addWidget(log)
        layout.addLayout(row(command, send, stretch=False))


class SettingsTab(QWidget):
    def __init__(self):
        super().__init__()
        windows = sys.platform == "win32"
        example = r"C:\Steam" if windows else "/data/SteamLibrary"

        paths = QGroupBox("Folders")
        form = QFormLayout(paths)
        for label, value, hint in (
            ("Server", f"{example}/steamapps/common/Wreckfest 2 Dedicated Server", ""),
            ("Save folder", "", "Automatic: the server's default folder"),
            ("Game (optional)", "", "Not found: track ids or server names, no previews"),
        ):
            edit = QLineEdit(str(Path(value)) if value else "")
            edit.setPlaceholderText(hint)
            form.addRow(label, row(edit, QPushButton("Browse…"), stretch=False))
        form.addRow("", row(QPushButton("Detect from Steam")))

        launch = QGroupBox("Launch")
        form = QFormLayout(launch)
        if not windows:
            form.addRow("Proton", combo(["Automatic (as set in Steam)", "Choose folder…"]))
        self.arguments = QLineEdit()
        self.arguments.setPlaceholderText("Example: --disable-eventloop")
        self.arguments.textChanged.connect(self.show_command)
        self.command = QLabel()
        self.command.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.command.setWordWrap(True)
        self.error = QLabel()
        self.error.setStyleSheet("color: #c0392b;")
        form.addRow("Extra parameters", self.arguments)
        form.addRow("", self.error)
        form.addRow("Runs", self.command)
        self.mode_flag = "--local-server"
        self.show_command()

        layout = QVBoxLayout(self)
        layout.addWidget(paths)
        layout.addWidget(launch)
        layout.addStretch()

    def show_command(self):
        extra = self.arguments.text().split()
        taken = [arg for arg in extra if arg.split("=")[0] in OWN_ARGUMENTS]
        self.error.setText(f"{taken[0]} is set elsewhere in this window" if taken else "")
        self.error.setVisible(bool(taken))
        self.command.setText(" ".join(["Wreckfest2.exe", self.mode_flag, *extra]))

    def set_mode(self, local):
        self.mode_flag = "--local-server" if local else "--server"
        self.show_command()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Wreckfest 2 Server (mockup)")
        self.resize(1080, 760)
        self.running = False
        self.dirty = False

        self.state = QLabel()
        self.state.setTextFormat(Qt.RichText)
        self.mode = combo(["Local (LAN only)", "Online (listed)"])
        self.toggle = QPushButton()
        self.toggle.clicked.connect(self.toggle_server)
        top = QHBoxLayout()
        top.addWidget(self.state)
        top.addStretch()
        top.addWidget(QLabel("Mode"))
        top.addWidget(self.mode)
        top.addWidget(self.toggle)

        self.locked = QLabel("The server is running. Stop it to edit: it overwrites these files on "
                             "shutdown.")
        self.locked.setStyleSheet("background: #ffe8a3; color: #3b2f00; padding: 6px;")

        self.server = ServerTab()
        self.settings = SettingsTab()
        self.editors = [self.server, EventsTab(), CupsTab(), RolesTab()]
        self.tabs = QTabWidget()
        for title, widget in zip(("Server", "Events", "Cups", "Roles && Bans"), self.editors):
            page = scrollable(widget) if widget is self.server else widget
            self.tabs.addTab(page, title)
        self.tabs.addTab(LogTab(), "Log")
        self.tabs.addTab(self.settings, "Settings")
        self.editors.append(self.settings)
        self.mode.currentIndexChanged.connect(lambda index: self.settings.set_mode(index == 0))

        self.changes = QLabel()
        self.revert = QPushButton("Revert")
        self.save = QPushButton("Save")
        for button in (self.revert, self.save):
            button.clicked.connect(lambda: self.set_dirty(False))
        bottom = QHBoxLayout()
        bottom.addWidget(self.changes)
        bottom.addStretch()
        bottom.addWidget(self.revert)
        bottom.addWidget(self.save)

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.addLayout(top)
        layout.addWidget(self.locked)
        layout.addWidget(self.tabs, 1)
        layout.addLayout(bottom)
        self.setCentralWidget(body)
        # The mockup only tracks changes to the name field.
        self.server.name.textEdited.connect(lambda: self.set_dirty(True))
        self.refresh()

    def toggle_server(self):
        self.running = not self.running
        self.refresh()

    def set_dirty(self, dirty):
        self.dirty = dirty
        self.refresh()

    def refresh(self):
        mode = "local" if self.mode.currentIndex() == 0 else "online"
        color, text = ("#2e9e4f", f"Running ({mode})") if self.running else ("#888888", "Stopped")
        self.state.setText(f'<span style="color:{color}">●</span> <b>{text}</b>')
        self.toggle.setText("Stop server" if self.running else "Start server")
        self.toggle.setEnabled(self.running or not self.dirty)
        self.toggle.setToolTip("Save or revert first" if self.dirty else "")
        self.mode.setEnabled(not self.running)
        self.locked.setVisible(self.running)
        for editor in self.editors:
            editor.setEnabled(not self.running)
        self.changes.setText("Unsaved changes" if self.dirty else "No unsaved changes")
        self.revert.setEnabled(self.dirty)
        self.save.setEnabled(self.dirty)


def take_shots(app, window, folder):
    folder.mkdir(parents=True, exist_ok=True)
    for index, name in enumerate(("server", "events", "cups", "roles", "log", "settings")):
        window.tabs.setCurrentIndex(index)
        app.processEvents()
        window.grab().save(str(folder / f"mockup-{name}.png"))
    window.tabs.setCurrentIndex(0)
    window.toggle_server()
    app.processEvents()
    window.grab().save(str(folder / "mockup-running.png"))


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    if "--shots" in sys.argv:
        take_shots(app, window, Path(sys.argv[sys.argv.index("--shots") + 1]))
        return 0
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
