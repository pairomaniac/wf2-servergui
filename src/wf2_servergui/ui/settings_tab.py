import sys
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core import steamcmd
from wf2_servergui.core.control import command_line
from wf2_servergui.core.process import EXECUTABLE
from wf2_servergui.core.settings import Settings
from wf2_servergui.core.steam import TESTED_BUILD, is_steams, protons, server_build
from wf2_servergui.core.steamcmd import is_newer
from wf2_servergui.core.update import NAME, PROJECT, VERSION

from .section import ROWS, Section, labelled, panel

FOLDERS = [
    ("server_dir", "Server", Settings.find_server),
    ("save_dir", "Save folder", Settings.find_save_dir),
]


class SettingsTab(QWidget):
    changed = Signal()
    HINT = "Stop the server to edit these settings."
    update_server = Signal()
    check_server = Signal()
    reset_server = Signal()
    export = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.edits: dict[str, QLineEdit] = {}
        self.buttons = []
        folders = Section("Folders")
        fields = QVBoxLayout(folders)
        fields.setSpacing(ROWS)
        for key, label, _ in FOLDERS:
            edit = QLineEdit()
            edit.setClearButtonEnabled(True)
            edit.setToolTip("Leave it empty to let the app find the folder")
            edit.textChanged.connect(self.changed)
            button = QPushButton("Browse…")
            button.clicked.connect(lambda _, key=key: self.browse(key))
            place = QWidget()
            row = QHBoxLayout(place)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(8)
            row.addWidget(edit)
            row.addWidget(button)
            fields.addWidget(labelled(label, place))
            edit.setAccessibleName(label)
            self.edits[key] = edit
            self.buttons.append(button)

        self.proton = QComboBox()
        self.proton.setToolTip("The Proton versions that are installed in Steam")
        self.proton.currentIndexChanged.connect(self.changed)
        if sys.platform != "win32":
            fields.addWidget(labelled("Proton", self.proton))

        self.build = QLabel()
        self.build.setWordWrap(True)
        self.build.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.update_button = QPushButton("Update server")
        self.update_button.setToolTip("Download the newest version with SteamCMD")
        self.update_button.clicked.connect(self.update_server)
        self.buttons.append(self.update_button)
        self.newest = ""  # Steam's newest build, once it is known
        self.check_button = QPushButton("Check for updates")
        self.check_button.setToolTip("Ask Steam for the newest build, with SteamCMD")
        self.check_button.clicked.connect(self.check_server)
        version = Section("Server version")
        row = QHBoxLayout(version)
        row.addWidget(self.build, 1)
        row.addWidget(self.check_button)
        row.addWidget(self.update_button)

        launch = Section("Launch")
        fields = QVBoxLayout(launch)
        fields.setSpacing(ROWS)
        self.extra = QLineEdit()
        self.extra.setPlaceholderText("Example: --disable-eventloop")
        self.extra.textChanged.connect(self.changed)
        self.runs = QLabel()
        self.runs.setWordWrap(True)
        self.runs.setTextFormat(Qt.TextFormat.PlainText)
        self.runs.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        fields.addWidget(labelled("Extra parameters", self.extra))
        fields.addWidget(labelled("The whole command", self.runs))
        self.changed.connect(self.show_found)

        files = Section("Export and reset")
        rows = QVBoxLayout(files)
        rows.setSpacing(ROWS)
        row = QHBoxLayout()
        rows.addLayout(row)
        text = QLabel("The settings, event loops, cups, roles and bans in one zip file.")
        text.setWordWrap(True)
        row.addWidget(text, 1)
        self.export_button = QPushButton("Export…")
        self.export_button.clicked.connect(self.export)
        row.addWidget(self.export_button)

        row = QHBoxLayout()
        rows.addLayout(row)
        text = QLabel(
            "Start over with the server's own settings, default_loop and cups. The old files are "
            "kept as backups. Your other event loops, roles and bans stay."
        )
        text.setWordWrap(True)
        row.addWidget(text, 1)
        self.reset_button = QPushButton("Reset server…")
        self.reset_button.setObjectName("danger")
        self.reset_button.clicked.connect(self.reset_server)
        row.addWidget(self.reset_button)

        about = Section("About")
        row = QHBoxLayout(about)
        self.about = QLabel(f'{NAME} {VERSION} · <a href="{PROJECT}">Project page on GitHub</a>')
        self.about.setOpenExternalLinks(True)
        row.addWidget(self.about)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.addWidget(panel(folders, version, launch, files, about), 1)

    def load(self, settings: Settings) -> None:
        self.settings = settings
        for edit, text in (
            *((self.edits[key], getattr(settings, key)) for key, _, _ in FOLDERS),
            (self.extra, settings.extra_arguments),
        ):
            with QSignalBlocker(edit):
                edit.setText(text)
        self.fill_protons()
        self.show_found()

    def fill_protons(self) -> None:
        self.protons = protons() if sys.platform != "win32" else {}
        with QSignalBlocker(self.proton):
            self.proton.clear()
            self.proton.addItem("", "")  # show_found() names it
            for folder, name in self.protons.items():
                self.proton.addItem(name, str(folder))
            chosen = self.settings.proton_dir
            if chosen and self.proton.findData(chosen) < 0:
                self.proton.addItem(self.protons.get(Path(chosen), chosen), chosen)
            self.proton.setCurrentIndex(self.proton.findData(chosen))

    def show_found(self) -> None:
        """What the entered folders lead to, also before they are saved."""
        settings = self.edited()
        for key, _, find in FOLDERS:
            found = find(replace(settings, **{key: ""}))
            self.edits[key].setPlaceholderText(f"Automatic: {found or 'not found'}")
        proton = replace(settings, proton_dir="").find_proton()
        name = self.protons.get(proton, proton.name) if proton else "not found"
        self.proton.setItemText(0, f"Automatic: {name}")
        server = settings.find_server()
        by_steamcmd = server is not None and steamcmd.program(server).is_file()
        self.update_button.setVisible(steamcmd.AVAILABLE and by_steamcmd)
        build = server_build(server) if server else ""
        if build == TESTED_BUILD:
            text = f"Build {build} (tested with this version of the app)"
        else:
            known = f"Build {build}" if build else "Not known"
            text = f"{known} (the app was last tested with {TESTED_BUILD})"
        if self.newest and build:
            newer = is_newer(self.newest, build)
            text += f" · Newest on Steam: {self.newest}" if newer else " · The newest build"
        if server and is_steams(server):
            text += "\nUpdated by Steam"
        elif server and self.update_button.isHidden():
            text += "\nUpdate it with your own SteamCMD"
        self.build.setText(text)
        self.show_command()

    def edited(self) -> Settings:
        folders = {key: edit.text() for key, edit in self.edits.items()}
        return replace(
            self.settings,
            **folders,
            proton_dir=self.proton.currentData() or "",
            extra_arguments=self.extra.text(),
        )

    def show_command(self) -> None:
        try:
            command = command_line(self.edited())
        except ValueError as error:
            command = f"Extra parameters: {error}"
        self.runs.setText(command)

    def problems(self) -> list[str]:
        found = [
            f"{label}: not a folder"
            for key, label, _ in FOLDERS
            if self.edits[key].text() and not Path(self.edits[key].text()).is_dir()
        ]
        server = self.edits["server_dir"].text()
        if server and Path(server).is_dir() and not (Path(server) / EXECUTABLE).is_file():
            found.append(f"Server: the folder has no {EXECUTABLE}")
        proton = self.proton.currentData()
        if proton and not (Path(proton) / "proton").is_file():
            found.append("Proton: the chosen version is not installed")
        try:
            command_line(self.edited())
        except ValueError as error:
            found.append(f"Extra parameters: {error}")
        return found

    def browse(self, key: str) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose folder", self.edits[key].text())
        if folder:
            self.edits[key].setText(str(Path(folder)))

    def set_locked(self, locked: bool) -> None:
        for edit in (*self.edits.values(), self.extra):
            edit.setReadOnly(locked)
        self.proton.setEnabled(not locked)
        for button in self.buttons:
            button.setEnabled(not locked)
