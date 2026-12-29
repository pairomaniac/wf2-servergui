"""The Settings tab: the app's own settings, updates, export, backups and reset."""

from __future__ import annotations

import sys
from dataclasses import asdict, replace
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core import platform, steamcmd
from wf2_servergui.core.control import command_line
from wf2_servergui.core.files import KEEP
from wf2_servergui.core.process import EXECUTABLE
from wf2_servergui.core.settings import Settings, ask_for_shortcut, settings_path
from wf2_servergui.core.steam import (
    DOWNLOADS_LINK,
    TESTED_BUILD,
    is_steams,
    protons,
    server_build,
)
from wf2_servergui.core.steamcmd import is_newer
from wf2_servergui.core.update import LATEST, NAME, PROJECT, VERSION

from .allow import STOP, allow
from .plain import headed
from .section import ROWS, Section, labelled, panel, set_tone

ICON = Path(__file__).parent / "icon.ico"
FOLDERS = [
    ("server_dir", "Server", Settings.find_server, "Show the server's program folder"),
    (
        "save_dir", "Save folder", Settings.find_save_dir,
        "Show the folder with the settings, event loops, cups, roles, log and backups",
    ),
]


class SettingsSteps:
    """The fields of the Settings tab, as Undo wants them. The mode is not one: it saves itself."""

    new = False

    def __init__(self, tab: SettingsTab) -> None:
        self.tab, self.path = tab, settings_path()
        self._loaded = self.data

    @property
    def data(self) -> dict:
        return self.values(self.tab.edited())

    @property
    def loaded(self) -> dict:
        """The same object as long as nothing is saved."""
        if (now := self.values(self.tab.settings)) != self._loaded:
            self._loaded = now
        return self._loaded

    def values(self, settings: Settings) -> dict:
        return {key: value for key, value in asdict(settings).items() if key != "mode"}

    def same(self, one: dict, other: dict) -> bool:
        return one == other

    def restore(self, data: dict) -> None:
        self.tab.show_settings(replace(self.tab.settings, **data))


class SettingsTab(QWidget):
    """`settings` is what is saved, `edited()` what is in the fields."""

    changed = Signal()
    HINT = "Stop the server to edit these settings."
    update_server = Signal()
    check_server = Signal()
    reset_server = Signal()
    export = Signal()
    import_export = Signal()
    backups = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.edits: dict[str, QLineEdit] = {}
        self.buttons = []
        self.open_buttons: dict[str, QPushButton] = {}
        folders = Section("Folders")
        fields = QVBoxLayout(folders)
        fields.setSpacing(ROWS)
        for key, label, _, tip in FOLDERS:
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
            opens = self.open_buttons[key] = QPushButton("Open")
            opens.setToolTip(tip)
            opens.clicked.connect(lambda _, key=key: self.open_folder(key))
            row.addWidget(opens)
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
        self.checked = ""  # at what time
        self.can_check = False  # without a download first
        self.by_steam = self.by_steamcmd = self.by_user = False  # who updates the server
        self.found_build = ""
        self.update_text = QLabel()
        self.update_text.setWordWrap(True)
        self.update_text.setTextFormat(Qt.TextFormat.PlainText)
        self.steam_button = QPushButton("Open Steam")
        self.steam_button.setToolTip("Shows Steam's downloads. The app never opens it by itself.")
        self.steam_button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(DOWNLOADS_LINK)))
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setToolTip("Stop the download")
        self.check_button = QPushButton("Check for updates")
        self.check_button.setToolTip("Ask Steam for the newest build, with SteamCMD")
        self.check_button.clicked.connect(self.check_server)
        version = Section("Server version")
        row = QHBoxLayout(version)
        texts = QVBoxLayout()
        texts.setSpacing(4)
        texts.addWidget(self.build)
        texts.addWidget(self.update_text)
        row.addLayout(texts, 1)
        for button in (
            self.steam_button, self.update_button, self.cancel_button, self.check_button
        ):
            row.addWidget(button)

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

        files = Section("Export, import, backups and reset")
        rows = QVBoxLayout(files)
        rows.setSpacing(ROWS)
        row = QHBoxLayout()
        rows.addLayout(row)
        text = QLabel(
            "The settings, event loops, cups, roles, bans and your presets in one zip file."
        )
        text.setWordWrap(True)
        row.addWidget(text, 1)
        self.export_button = QPushButton("Export…")
        self.export_button.clicked.connect(self.export)
        row.addWidget(self.export_button)
        self.import_button = QPushButton("Import…")
        self.import_button.setToolTip("Go back to what is in such a zip file")
        self.import_button.clicked.connect(self.import_export)
        row.addWidget(self.import_button)

        row = QHBoxLayout()
        rows.addLayout(row)
        text = QLabel(
            f"Each save keeps the old file. The newest {KEEP} of each stay."
        )
        text.setWordWrap(True)
        row.addWidget(text, 1)
        self.backups_button = QPushButton("Backups…")
        self.backups_button.clicked.connect(self.backups)
        row.addWidget(self.backups_button)

        row = QHBoxLayout()
        rows.addLayout(row)
        text = QLabel(
            "Start over with the server's own settings, default_loop and cups. "
            "The old files are kept as backups."
        )
        text.setWordWrap(True)
        row.addWidget(text, 1)
        self.reset_button = QPushButton("Reset server…")
        self.reset_button.setObjectName("danger")
        self.reset_button.clicked.connect(self.reset_server)
        row.addWidget(self.reset_button)

        about = Section("About")
        rows = QVBoxLayout(about)
        rows.setSpacing(ROWS)
        row = QHBoxLayout()
        rows.addLayout(row)
        self.about = QLabel(f'{NAME} {VERSION} · <a href="{PROJECT}">Project page on GitHub</a>')
        self.about.setOpenExternalLinks(True)
        self.release_text = QLabel()
        self.release_button = QPushButton("Open download page")
        self.release_button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(LATEST)))
        row.addWidget(self.about, 1)
        self.menu_button = QPushButton()
        self.menu_button.clicked.connect(self.change_shortcut)
        row.addWidget(self.menu_button)
        self.show_shortcut()
        self.keys_button = QPushButton("Keyboard shortcuts")
        self.keys_button.setToolTip("F1")
        row.addWidget(self.keys_button)
        row = QHBoxLayout()  # last, so that nothing moves when it comes
        rows.addLayout(row)
        row.addWidget(self.release_text, 1)
        row.addWidget(self.release_button)
        self.show_release("", False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.addWidget(panel(folders, version, launch, files, about), 1)

    def show_shortcut(self) -> None:
        """The button does the one that is possible. Hidden if this copy cannot have a shortcut."""
        path = platform.shortcut()
        self.menu_button.setVisible(path is not None)
        there = path is not None and path.exists()
        self.menu_button.setText(
            "Remove from application menu" if there else "Add to application menu"
        )
        self.menu_button.setToolTip("Do this before you uninstall the app" if there else "")

    def change_shortcut(self) -> None:
        path = platform.shortcut()
        there = path is not None and path.exists()
        try:
            if there:
                platform.remove_shortcut()
            else:
                platform.add_shortcut(NAME, ICON)
        except OSError as error:
            title = "Not removed" if there else "Not added"
            QMessageBox.critical(self, title, headed(title, str(error)))
        self.show_shortcut()

    def offer_shortcut(self) -> None:
        """At the first start."""
        try:
            if not ask_for_shortcut():
                return
        except OSError:  # it could not be remembered, and would ask at each start
            return
        button = QMessageBox.StandardButton
        text = (
            f"Add {NAME} to your application menu?\n\n"
            "You can add or remove it later under Settings."
        )
        if QMessageBox.question(self, "Application menu", text) == button.Yes:
            self.change_shortcut()

    def load(self, settings: Settings) -> None:
        self.settings = settings
        self.show_settings(settings)

    def show_settings(self, settings: Settings) -> None:
        """In the fields. They are not saved with that."""
        for edit, text in (
            *((self.edits[key], getattr(settings, key)) for key, *_ in FOLDERS),
            (self.extra, settings.extra_arguments),
        ):
            with QSignalBlocker(edit):
                edit.setText(text)
        self.fill_protons(settings.proton_dir)
        self.show_found()

    def open_folder(self, key: str) -> None:
        """The one in the field, or else the one that the app found."""
        (find,) = (find for name, _, find, _ in FOLDERS if name == key)
        if folder := find(self.edited()):
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def fill_protons(self, chosen: str) -> None:
        self.protons = protons() if sys.platform != "win32" else {}
        with QSignalBlocker(self.proton):
            self.proton.clear()
            self.proton.addItem("", "")  # show_found() names it
            for folder, name in self.protons.items():
                self.proton.addItem(name, str(folder))
            if chosen and self.proton.findData(chosen) < 0:
                self.proton.addItem(self.protons.get(Path(chosen), chosen), chosen)
            self.proton.setCurrentIndex(self.proton.findData(chosen))

    def show_found(self) -> None:
        """What the entered folders lead to, also before they are saved."""
        settings = self.edited()
        for key, _, find, _ in FOLDERS:
            found = find(replace(settings, **{key: ""}))
            self.edits[key].setPlaceholderText(f"Automatic: {found or 'not found'}")
            there = (folder := find(settings)) is not None and folder.is_dir()
            allow(self.open_buttons[key], (not there, "The folder was not found"))
        proton = replace(settings, proton_dir="").find_proton()
        name = self.protons.get(proton, proton.name) if proton else "not found"
        self.proton.setItemText(0, f"Automatic: {name}")
        server = settings.find_server()
        self.by_steamcmd = (
            steamcmd.AVAILABLE and server is not None and steamcmd.program(server).is_file()
        )
        self.by_steam = server is not None and is_steams(server) and not self.by_steamcmd
        self.by_user = server is not None and not self.by_steam and not self.by_steamcmd
        self.can_check = steamcmd.checker(server).is_file()
        self.found_build = build = server_build(server) if server else ""
        if build == TESTED_BUILD:
            text = f"Build {build} (tested with this version of the app)"
        else:
            known = f"Build {build}" if build else "Not known"
            text = f"{known} (the app was last tested with {TESTED_BUILD})"
        self.build.setText(text)
        self.show_command()

    def has_update(self) -> bool:
        return is_newer(self.newest, self.found_build)

    def how_to_update(self, running: bool) -> str:
        if running:
            return "Stop the server to update it."
        if self.by_steam:
            return "Steam installs it, not this app."
        return "Update it with your own SteamCMD." if self.by_user else ""

    def show_update(self, running: bool, checking: bool, progress: str | None, error: str) -> None:
        """Beside the buttons: what is known about a newer server. `progress` of a download."""
        new, busy = self.has_update(), progress is not None or checking
        if progress is not None:
            text = f"Downloading{f': {progress} %' if progress else '…'}"
        elif checking:
            text = "Asking Steam for the newest build… The first time takes a while."
        elif error:
            text = error
        elif new:
            text = f"Build {self.newest} is out. {self.how_to_update(running)}".rstrip()
        elif self.newest and self.found_build:
            text = f"Up to date. Steam had no newer build at {self.checked}."
        elif self.by_steam:
            text = "Steam updates this server."
        elif self.by_user:
            text = "Your own SteamCMD updates it."
        else:
            text = ""
        if text and not self.can_check and not (busy or error or self.newest):
            text += " Press Check for updates once to turn this on."
        self.update_text.setText(text)
        self.update_text.setVisible(bool(text))
        newest = bool(self.newest and self.found_build)
        tone = "bad" if error else "warn" if new else "good" if newest else "quiet"
        set_tone(self.update_text, "quiet" if busy else tone)
        self.steam_button.setVisible(new and self.by_steam)
        self.update_button.setVisible(self.by_steamcmd and progress is None)
        self.cancel_button.setVisible(progress is not None)

    def show_release(self, version: str | None, checked: bool) -> None:
        """A newer version of the app. Empty if there is none, None if that is not known."""
        if version:
            text, tone = f"Version {version} is out.", "warn"
        elif not checked:
            text, tone = "Looking for a newer version…", "quiet"
        elif version is None:
            text, tone = "Not checked for a newer version: GitHub did not answer.", "bad"
        else:
            text, tone = "Up to date. This is the newest version.", "good"
        self.release_text.setText(text)
        set_tone(self.release_text, tone)
        self.release_button.setVisible(bool(version))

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
            for key, label, *_ in FOLDERS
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
            allow(button, (locked, STOP))
