"""The window: the top bar, notices, tabs and bottom bar.

It looks at the server and the files every second, and sends what the tabs ask for to the server.
"""

from collections.abc import Callable
from contextlib import suppress
from dataclasses import replace
from functools import partial
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import (
    QCloseEvent,
    QDesktopServices,
    QKeySequence,
    QResizeEvent,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core import (
    backups,
    live,
    live_config,
    players,
    privileges,
    reset,
    steamcmd,
    update,
)
from wf2_servergui.core.events import (
    loop_path,
    shipped_ai_sets,
)
from wf2_servergui.core.files import JsonFile, SaveRefused
from wf2_servergui.core.history import History, Tracked, Undone
from wf2_servergui.core.server_config import FILE_NAME, ServerConfig, section
from wf2_servergui.core.settings import load_settings, put_aside_damaged, save_settings
from wf2_servergui.core.steam import INSTALL_LINK, is_tested, server_build
from wf2_servergui.core.tracks import (
    ai_sets,
    car_names,
    damage_types,
    names_missing,
    read_tracks,
)

from . import theme
from .allow import SAVE, STOP, WAIT, allow
from .background import Background
from .events_tab import EventsTab
from .foot import Foot
from .keys import REDO, KeysDialog, UndoKey
from .live_commands import LiveCommands
from .log_tab import LogTab
from .notices import Notices
from .plain import headed, plain
from .roles_tab import RolesTab
from .save_folder import SaveFolder
from .section import Scroll, resize_to
from .server_runner import ServerRunner
from .server_tab import ServerTab
from .settings_tab import SettingsSteps, SettingsTab
from .top_bar import TopBar
from .updates import Updates
from .wheel import WheelGuard

POLL_MS = 1000
MODES = ("local", "online")


class MainWindow(QMainWindow):
    """Holds the opened files, what the server does, and what is not saved or applied yet."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(update.NAME)
        resize_to(self, 1200, 860)
        self.setMinimumHeight(460)  # the pages can be lower than is of use, because they scroll
        self.config: ServerConfig | None = None
        self.config_error = "", ""  # the title and text of a notice
        self.settings_lost = "", ""  # the app's own settings could not be read
        self.close_after = False
        self.history = History()
        self.field: QWidget | None = None  # where the last change was typed
        self.make_pages()
        self.make_parts()
        self.lay_out()
        self.set_keys()
        self.reload()
        self.follow_pages()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(POLL_MS)

    def make_pages(self) -> None:
        self.server, self.events, self.roles = ServerTab(), EventsTab(), RolesTab()
        self.log, self.settings = LogTab(), SettingsTab()
        self.tabs = QTabWidget()
        self.server_page = scrolling(self.server)
        self.roles_page = scrolling(self.roles)
        self.settings_page = scrolling(self.settings)
        for page, title in (
            (self.server_page, "Server"),
            (self.events, "Events"),
            (self.roles_page, "Roles && Bans"),
            (self.log, "Log"),
            (self.settings_page, "Settings"),
        ):
            self.tabs.addTab(page, title)
        self.update_tag = QWidget(self.tabs)  # beside the title of the Settings tab
        row = QHBoxLayout(self.update_tag)
        row.setContentsMargins(0, 0, 14, 0)
        row.setSpacing(5)
        for name, text in (("sign", ""), ("news", "Update")):
            label = QLabel(text)
            label.setObjectName(name)
            row.addWidget(label)
        self.update_tag.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.update_tag.hide()

    def make_parts(self) -> None:
        """What works in the background, and the bars around the pages."""
        self.background = Background(self)
        self.commands = commands = LiveCommands(self, self.background, self.events, self.log)
        commands.changed.connect(self.refresh)
        commands.told.connect(self.tell)
        commands.failed.connect(lambda *text: self.show_error(*text))
        commands.show_events.connect(lambda: self.tabs.setCurrentWidget(self.events))
        commands.config_applied.connect(self.config_applied)
        commands.roles_changed.connect(self.roles_changed)
        self.updates = Updates(self, self.background)
        self.updates.changed.connect(self.refresh)
        self.updates.told.connect(self.tell)
        self.updates.failed.connect(lambda *text: self.show_error(*text))
        self.updates.installed.connect(self.use_installed)
        self.runner = ServerRunner(self)
        self.folder = SaveFolder(self)
        self.notices = Notices(self)
        self.notice, self.news = self.notices.first, self.notices.news
        self.bar, self.foot = TopBar(self), Foot(self)
        self.keys_dialog = KeysDialog(self)

    def lay_out(self) -> None:
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.bar)
        layout.addWidget(self.notice)
        layout.addWidget(self.tabs, 1)
        layout.addWidget(self.news)
        layout.addWidget(self.foot)
        self.setCentralWidget(body)
        self.tabs.setFocus()  # else the mode has it, and shows that
        WheelGuard(self)
        theme.text_size.follow(self)

    def set_keys(self) -> None:
        keys = QKeySequence.StandardKey
        for key, act in (
            (keys.Save, self.foot.save_button.click),
            (keys.Undo, self.foot.undo_button.click),
            *((key, self.foot.redo_button.click) for key in REDO),
            ("F1", self.show_keys),
            *(
                (f"Ctrl+{number + 1}", partial(self.tabs.setCurrentIndex, number))
                for number in range(self.tabs.count())
            ),
        ):
            QShortcut(QKeySequence(key), self).activated.connect(act)
        for page in (self.server, self.events, self.settings):
            UndoKey(page)

    def follow_pages(self) -> None:
        """Only after the files are read: that is no change."""
        for page in (self.server, self.events, self.roles, self.settings):
            page.changed.connect(self.edited)
        QApplication.instance().focusChanged.connect(self.leave_field)
        self.tabs.currentChanged.connect(self.refresh)
        self.events.change.connect(lambda *values: self.commands.change(*values))
        self.events.message.connect(self.tell)
        self.log.command.connect(self.runner.send_command)
        for signal, action in (
            (self.roles.live_role, players.set_role),
            (self.roles.live_ban, players.set_ban),
            (self.roles.unban, players.unban),
        ):
            signal.connect(partial(self.commands.change_roles, action))
        settings = self.settings
        settings.update_server.connect(lambda: self.run_steamcmd(self.server_dir))
        settings.check_server.connect(lambda: self.updates.ask_newest_build(self.server_dir))
        settings.cancel_button.clicked.connect(self.updates.cancel)
        settings.reset_server.connect(self.folder.reset_server)
        settings.export.connect(self.folder.export_config)
        settings.import_export.connect(self.folder.import_export)
        settings.backups.connect(self.folder.open_backups)
        settings.keys_button.clicked.connect(self.show_keys)

    def reload(self) -> None:
        """Read the settings and the server's files again. Unsaved changes are lost."""
        self.keep_damaged_settings()
        settings = load_settings()
        self.server_dir = self.commands.server_dir = settings.find_server()
        self.save_dir = settings.find_save_dir()
        if self.server_dir:
            names = (
                read_tracks(self.server_dir)[0],
                ai_sets(self.server_dir),
                car_names(self.server_dir),
                damage_types(self.server_dir),
            )
            shipped = shipped_ai_sets(self.server_dir)
            self.events.set_game_data(
                self.server_dir, names[0], {**names[1], **shipped}, *names[2:]
            )
            self.names_missing = names_missing(*names)
        else:
            self.names_missing = False
            self.events.set_game_data(None, [], {}, {}, {})
        self.build = server_build(self.server_dir) if self.server_dir else ""
        self.settings.load(settings)
        self.bar.mode.blockSignals(True)
        self.bar.mode.setCurrentIndex(1 if settings.mode == "online" else 0)
        self.bar.mode.blockSignals(False)
        self.config = None
        self.events.clear()
        self.roles.file = None
        self.config_error = "", ""
        self.disk_state = self.read_disk_state()
        if self.save_dir is None:
            start = "Press Start server" if steamcmd.AVAILABLE else "Start the server from Steam"
            self.config_error = (
                "The save folder was not found",
                f"{start} once to make it, or choose the folder in Settings.",
            )
        else:
            backups.gather(self.save_dir)
            try:
                self.config = ServerConfig(self.save_dir)
                self.config.strict = is_tested(self.build)
                self.server.load(self.config)
                self.events.load(self.config, self.save_dir)
                self.roles.load(self.save_dir, is_tested(self.build))
            except FileNotFoundError:
                self.config = None
                self.config_error = (
                    f"{FILE_NAME} is missing",
                    "The server makes a new one, with its default settings, when it starts.",
                )
            except (OSError, ValueError) as error:
                self.config = None
                self.config_error = f"{FILE_NAME} cannot be read", f"{self.save_dir}: {error}"
        self.settings_steps = SettingsSteps(self.settings)
        self.history.reset(self.tracked())
        self.runner.check_server()
        self.refresh()

    def edited(self) -> None:
        """After each change to a file. What is typed into one field is one step for Undo."""
        field = QApplication.focusWidget()
        typed = isinstance(field, QLineEdit | QAbstractSpinBox | QPlainTextEdit)
        self.history.record(self.tracked(), same_field=typed and field is self.field)
        self.field = field if typed else None
        self.refresh()

    def leave_field(self) -> None:
        self.field = None

    def undo(self) -> None:
        self.go_back(self.history.undo, "undone")

    def redo(self) -> None:
        self.go_back(self.history.redo, "made again")

    def go_back(self, step: Callable[[], list[Undone]], done: str) -> None:
        """Take the last change back or make it again, and go to where it was."""
        self.leave_field()
        history = self.history
        history.record(self.tracked())  # without those that were read again meanwhile
        if not (history.steps if step == history.undo else history.undone):
            self.refresh()
            return
        loop = self.events.active_loop()
        page: QWidget = self.events
        what, rest = "", []
        for each in step():
            if self.config and each.path == self.config.path:
                self.server.load(self.config)
                what = "the server settings"
                if self.events.active_loop() == loop:
                    page = self.server_page
            elif each.path == self.settings_steps.path:
                what, page = "the app's settings", self.settings_page
            elif each.path.name == privileges.FILE_NAME:
                self.roles.show_file()
                what, page = "the roles and bans", self.roles_page
            else:
                rest.append(each)
                in_cups = self.events.cups and each.path == self.events.cups.path
                what = "the cups" if in_cups else what or each.path.stem
        self.events.undone(rest)
        self.tabs.setCurrentWidget(page)
        self.tell(f"The last change to {what} is {done}.")

    def revert(self) -> None:
        """Covers all tabs, so it names what would be lost."""
        places = [file.path.name for file in self.changed_files()]
        if self.settings_changed():
            places.append("the app's settings")
        button = QMessageBox.StandardButton
        answer = QMessageBox.question(
            self,
            "Revert",
            plain("Drop all unsaved changes?\n\nThey are in:\n" + "\n".join(places)),
            button.Discard | button.Cancel,
            button.Cancel,
        )
        if answer == button.Discard:
            self.reload()

    def keep_damaged_settings(self) -> None:
        lost, usual = "The app's own settings could not be read", "It uses the usual ones."
        try:
            if kept := put_aside_damaged():
                self.settings_lost = lost, f"{usual} The old file is kept as {kept}."
        except OSError as error:
            self.settings_lost = lost, f"{usual} {error}"

    def read_disk_state(self) -> dict[str, int]:
        """When each of the server's files was last written."""
        files = {}
        for suffix in ("scnf", "becl", "ccnl", "sprv"):
            for path in self.save_dir.glob(f"*.{suffix}") if self.save_dir else ():
                with suppress(OSError):  # removed meanwhile
                    files[path.name] = path.stat().st_mtime_ns
        return files

    def poll(self) -> None:
        """Each second: look at the server, its log and the files."""
        was_running = self.runner.running
        self.runner.check_server()
        self.log.update_text()
        self.runner.check_start()
        if self.runner.running:
            self.runner.start_errors = self.log.errors()
        else:
            self.log.server_stopped()
            self.bar.addresses.forget()
        # The server also writes its files. Unsaved changes stay until reverted.
        stopped = was_running and not self.runner.running
        # Steam or the user can update the server, or remove it.
        updated = self.server_dir is not None and server_build(self.server_dir) != self.build
        written = self.read_disk_state() != self.disk_state
        changed = stopped or updated or written or self.folder_appeared()
        if changed and not self.dirty:
            self.reload()
        else:
            if changed:
                self.reload_roles()
            self.refresh()
        self.roles.show_ended()
        reader = self.log.reader
        self.commands.follow_players(reader.players if reader and self.runner.running else None)
        if self.runner.restart_mode is not None and not self.runner.running:
            self.runner.start_again()

    def reload_roles(self) -> None:
        """The server writes them after a role or a ban, also while something else is unsaved."""
        if self.config and not any(file.changed for file in self.roles.files()):
            name, now = privileges.FILE_NAME, self.read_disk_state()
            if now.get(name) != self.disk_state.get(name):
                self.roles.load(self.save_dir, is_tested(self.build))
                self.disk_state[name] = now.get(name)

    def folder_appeared(self) -> bool:
        """Whether Steam has installed the server, or its first start has made the save folder."""
        settings = self.settings.settings
        if self.server_dir is None:
            return settings.find_server() is not None
        return self.save_dir is None and settings.find_save_dir() is not None

    @property
    def dirty(self) -> bool:
        return bool(self.changed_files()) or self.settings_changed()

    def settings_changed(self) -> bool:
        return self.settings.edited() != self.settings.settings

    def files(self) -> list[JsonFile]:
        config = [self.config] if self.config else []
        return [*config, *self.events.files(), *self.roles.files()]

    def tracked(self) -> list[Tracked]:
        """What Undo covers: the same as Save and Revert."""
        return [*self.files(), self.settings_steps]

    def changed_files(self) -> list[JsonFile]:
        return [file for file in self.files() if file.changed]

    def new_save_dir(self) -> bool:
        """Whether the folders in Settings, not saved yet, lead to the server's files."""
        folder = self.settings.edited().find_save_dir()
        return folder is not None and folder != self.save_dir and (folder / FILE_NAME).is_file()

    def refresh(self) -> None:
        self.bar.show_state()
        self.notices.show_notices()
        self.show_updates()
        self.update_pages()
        self.notices.show_newer()

    def show_updates(self) -> None:
        """On the Settings tab, and beside its title."""
        updates, settings = self.updates, self.settings
        settings.newest, settings.checked = updates.newest_build, updates.checked
        progress = updates.progress if updates.installing and self.server_dir else None
        settings.show_update(self.runner.running, updates.checking, progress, updates.check_error)
        settings.show_release(updates.new_version, updates.release_checked)
        news = settings.has_update() or bool(updates.new_version)
        bar, tab = self.tabs.tabBar(), self.tabs.indexOf(self.settings_page)
        side = bar.ButtonPosition.RightSide
        if news != (bar.tabButton(tab, side) is not None):  # else all is laid out again each time
            bar.setTabButton(tab, side, self.update_tag if news else None)
            self.update_tag.setVisible(news)
            bar.setAccessibleTabName(tab, "Settings, update available" if news else "")

    def problems(self) -> list[str]:
        """Why the changes cannot be saved."""
        found = self.settings.problems()
        for file in self.changed_files():
            problems = file.problems()
            if file is self.config and self.runner.running and not problems:
                problems = live_config.problems(file)
            found += [f"{file.prefix}{each}" for each in problems]
        return found

    def update_pages(self) -> None:
        """What can be edited, saved and pressed."""
        running, dirty = self.runner.running, self.dirty
        stopping = self.runner.stopping_since is not None
        starting = self.runner.starting_since is not None or self.updates.installing
        can_send = self.runner.is_ready() and self.server_dir is not None
        can_change = can_send and not stopping and not self.commands.applying
        self.events.set_running(running)
        for page in (self.server_page, self.events, self.roles_page):
            tab, usable = self.tabs.indexOf(page), self.config is not None
            locked_here = not usable and tab == self.tabs.currentIndex()  # Qt then leaves it
            # Not each time: the tabs would be drawn again.
            if self.tabs.isTabEnabled(tab) != usable or locked_here:
                self.tabs.setTabEnabled(tab, usable)
        self.server.set_locked(running or starting, can_change)
        self.events.set_locked(starting or self.commands.applying)
        self.roles.set_locked(running or starting)
        self.settings.set_locked(running or starting)
        allow(self.notices.names_button, (starting, WAIT))
        self.update_folder_buttons(dirty, running or starting)
        self.log.set_can_send(can_send)
        self.events.set_can_send(can_send and not stopping, self.commands.changing)
        self.roles.set_can_send(can_send and not stopping)
        self.foot.update_buttons(dirty, starting, can_change)
        self.bar.update_buttons(dirty, running or starting, can_change)
        name = self.config.net.get("log file name") if self.config else None
        valid = self.save_dir and name and isinstance(name, str)
        self.log.set_file(self.save_dir / name if valid else None)

    def update_folder_buttons(self, dirty: bool, busy: bool) -> None:
        settings, updates = self.settings, self.updates
        no_folder = self.save_dir is None, "The save folder was not found"
        no_files = not (self.save_dir and reset.files(self.save_dir)), "There are no files yet"
        allow(settings.export_button, (self.config is None, "There are no settings yet"),
              (dirty, SAVE))
        allow(settings.import_button, no_folder, (busy, STOP), (dirty, SAVE))
        allow(settings.backups_button, no_folder, (busy, STOP), (dirty, SAVE))
        allow(settings.reset_button, (busy, STOP), (dirty, SAVE), no_files)
        allow(settings.check_button, (not self.build, "The server was not found"),
              (updates.checking or updates.installing, "It is busy already"))

    def install_server(self) -> None:
        """Steam asks the rest. The window goes on by itself when the server is there."""
        if not QDesktopServices.openUrl(QUrl(INSTALL_LINK)):
            self.show_error(
                "Steam did not open",
                "Open Steam and install Wreckfest 2 Dedicated Server from Library → Tools.",
            )

    def install_without_steam(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose where to put the server (2.5 GB)")
        if folder:
            self.run_steamcmd(Path(folder) / steamcmd.FOLDER)

    def run_steamcmd(self, server_dir: Path) -> None:
        """Install or update the server in the background."""
        if self.dirty:
            self.show_error("Not started", "Save or revert your changes first.")
            return
        self.updates.install(server_dir, server_dir == self.server_dir)

    def use_installed(self, server_dir: Path) -> None:
        """Kept in the settings, because Steam does not know this server."""
        self.settings.edits["server_dir"].setText(str(server_dir))
        if self.save():
            self.tell("The server is installed and up to date.", "good")

    def update_names(self) -> None:
        self.tabs.setCurrentWidget(self.events)
        self.events.fix_loop_in_use()

    def save(self) -> bool:
        """The settings of a running server are not saved here but changed by its commands."""
        send_config = self.runner.running and self.config is not None and self.config.changed
        try:
            for file in self.changed_files():
                if file is self.config and send_config:
                    continue
                file.save(self.runner.is_running)
                if self.runner.running:
                    self.events.saved(file)
            if self.settings_changed():
                save_settings(self.settings.edited())
        except (SaveRefused, OSError) as error:
            self.show_error("Not saved", str(error))
            return False
        self.runner.start_errors = []  # from the files as they were
        self.commands.not_applied = ""
        if send_config:
            self.commands.apply_config(self.config)
        else:
            self.reload()
        return True

    def config_applied(self, error: str) -> None:
        close, self.close_after = self.close_after, False
        if error:  # the changes stay in the fields
            self.refresh()
            self.show_error("Not changed", error)
            return
        self.reload()
        self.tell("Done. The server has the new settings.", "good")
        if close:
            self.close()

    def about(self) -> tuple[dict[str, str], list[str]]:
        """For the text of an unexpected error: versions, and what must not be in it."""
        parts = [section(data, live_config.NET) for data in (
            (self.config.loaded, self.config.data) if self.config else ()
        )]
        versions = {"Server build": self.build, "Server running": str(self.runner.running)}
        return versions, [text for part in parts if isinstance(text := part.get("password"), str)]

    def save_mode(self, index: int) -> None:
        """The mode is saved at once: it is not part of the form.

        Only the mode: another window may have saved the rest.
        """
        self.settings.settings = replace(self.settings.settings, mode=MODES[index])
        self.settings.show_command()
        try:
            save_settings(replace(load_settings(), mode=MODES[index]))
        except OSError as error:
            self.show_error("Not saved", str(error))

    def apply_events(self) -> None:
        """Have the server read the event loop and cups. It reads the files, so save them first."""
        if self.dirty and not self.save():
            return
        parts = set(self.events.unapplied)
        path = loop_path(self.save_dir, self.events.active_loop()) if "loop" in parts else None
        try:
            commands, wanted = live.apply(path, "cups" in parts)
        except (OSError, ValueError) as error:
            self.show_error("Not applied", str(error))
            return
        self.commands.change(commands, wanted, parts)

    def show_keys(self) -> None:
        self.keys_dialog.show()
        self.keys_dialog.activateWindow()

    def tell(self, text: str, tone: str = "") -> None:
        """What just happened, in the foot. `tone` as in set_tone()."""
        self.foot.tell(text, tone)
        self.refresh()

    def roles_changed(self, error: str) -> None:
        self.poll()  # reads the file again
        if error:
            self.show_error("Not changed", error)
        else:
            self.tell("Sent. The list shows the change.")

    def show_error(self, title: str, text: str) -> None:
        if not self.background.muted:
            QMessageBox.critical(self, title, headed(title, text))

    def stop_download(self) -> bool:
        """Before the window closes. Else SteamCMD would go on without it."""
        button = QMessageBox.StandardButton
        answer = QMessageBox.question(
            self,
            "Download",
            "The server is being downloaded. Stop that and close?",
            button.Yes | button.Cancel,
            button.Cancel,
        )
        if answer == button.Yes:
            self.updates.cancel()
        return answer == button.Yes

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.bar.fit_bar()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.dirty:
            button = QMessageBox.StandardButton
            choices = button.Discard | button.Cancel
            if self.foot.save_button.isEnabled():
                choices |= button.Save
            answer = QMessageBox.question(self, "Unsaved changes", "Close without saving?", choices)
            if answer == button.Cancel or (answer == button.Save and not self.save()):
                event.ignore()
                return
            # It closes when the server has answered.
            if self.commands.applying and answer == button.Save:
                self.close_after = True
                event.ignore()
                return
        if self.updates.installing and not self.stop_download():
            event.ignore()
            return
        event.accept()


def scrolling(page: QWidget) -> QScrollArea:
    """So that a high page does not keep the window from being small."""
    area = Scroll(page)
    area.setFrameShape(QScrollArea.Shape.NoFrame)
    return area
