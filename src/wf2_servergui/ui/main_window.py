"""The window: the top bar, notices, tabs and bottom bar.

It looks at the server and the files every second, and sends what the tabs ask for to the server.
"""

import re
import time
from contextlib import suppress
from dataclasses import replace
from datetime import date
from functools import partial
from html import escape
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import (
    QCloseEvent,
    QDesktopServices,
    QKeySequence,
    QPixmap,
    QResizeEvent,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from wf2_servergui.core import (
    backups,
    control,
    live,
    live_config,
    network,
    players,
    privileges,
    reset,
    steamcmd,
    update,
)
from wf2_servergui.core.events import (
    DEFAULT_LOOP,
    loop_path,
    replaces_default,
    shipped_ai_sets,
)
from wf2_servergui.core.export import export
from wf2_servergui.core.files import JsonFile, SaveRefused, back_up
from wf2_servergui.core.history import History, Tracked
from wf2_servergui.core.logfile import NO_START, put_aside, summary
from wf2_servergui.core.process import find_server
from wf2_servergui.core.server_config import FILE_NAME, LOG_FILE, ServerConfig, section
from wf2_servergui.core.settings import load_settings, put_aside_damaged, save_settings
from wf2_servergui.core.steam import INSTALL_LINK, TESTED_BUILD, is_tested, server_build
from wf2_servergui.core.tracks import (
    ai_sets,
    car_names,
    damage_types,
    names_missing,
    read_tracks,
)

from . import theme
from .addresses import Addresses
from .background import Background
from .backups_dialog import BackupsDialog, when
from .events_tab import EventsTab
from .keys import KeysDialog, UndoKey
from .live_commands import LiveCommands
from .log_tab import LogTab
from .notice import Notice, NoticeBar
from .plain import headed, plain
from .roles_tab import RolesTab
from .section import Scroll, resize_to, set_main, set_tone
from .server_tab import ServerTab
from .settings_tab import SettingsSteps, SettingsTab
from .updates import Updates
from .wheel import WheelGuard

POLL_MS = 1000
MESSAGE_SECONDS = 8
START_SECONDS = 90  # a new Proton prefix takes a while
READY_SECONDS = 30  # then commands are sent although the log does not say that it has started
STOP_SECONDS = 15
STOP_AGAIN = 1000  # ms
MODES = ("local", "online")
ROOM_FOR_ADDRESSES = 1100  # a narrower window has only the buttons to copy them
ROOM_FOR_LOGO = 900
BAR_WIDTH = 600  # room for the buttons and a little of the state
LOGO = Path(__file__).parent / "logo.png"
LOGO_HEIGHT = 40


class MainWindow(QMainWindow):
    """Holds the opened files, what the server does, and what is not saved or applied yet."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(update.NAME)
        resize_to(self, 1200, 860)
        self.setMinimumHeight(460)  # the pages can be lower than is of use, because they scroll
        self.config: ServerConfig | None = None
        self.running = False
        self.process = None  # what start() returned, until it ends
        self.starting_since: float | None = None
        self.stopping_since: float | None = None
        self.running_since = 0.0
        self.start_errors: list[str] = []
        self.told_to_stop = False  # by the user, in this app
        self.stop_failed = False
        self.server_mode = ""  # of the running server, as far as it can be told
        self.restart_mode: str | None = None  # to start with again when it has stopped
        self.config_error = "", ""  # the title and text of a notice
        self.vanished = ""  # when the server stopped without that
        self.exit_code: int | None = None  # of a server that this app started
        self.close_after = False
        self.settings_lost = "", ""  # the app's own settings could not be read
        self.message_tone = ""
        self.message_state: tuple | None = None  # what was unsaved and not applied at that time
        self.message = ""  # what just happened, in the foot for a moment
        self.message_since = 0.0
        self.events, self.log = EventsTab(), LogTab()
        self.background = Background(self)
        self.commands = LiveCommands(self, self.background, self.events, self.log)
        self.commands.changed.connect(self.refresh)
        self.commands.told.connect(self.tell)
        self.commands.failed.connect(lambda *text: self.show_error(*text))
        self.commands.show_events.connect(lambda: self.tabs.setCurrentWidget(self.events))
        self.commands.config_applied.connect(self.config_applied)
        self.commands.roles_changed.connect(self.roles_changed)
        self.updates = Updates(self, self.background)
        self.updates.changed.connect(self.refresh)
        self.updates.told.connect(self.tell)
        self.updates.failed.connect(lambda *text: self.show_error(*text))
        self.updates.installed.connect(self.use_installed)

        ratio = self.devicePixelRatioF()
        self.logo = logo = QLabel()

        def draw_logo() -> None:
            picture = QPixmap(str(LOGO)).scaledToHeight(
                round(theme.px(LOGO_HEIGHT) * ratio), Qt.TransformationMode.SmoothTransformation
            )
            picture.setDevicePixelRatio(ratio)
            logo.setPixmap(picture)

        theme.fit(logo, draw_logo)
        logo.setAccessibleName(update.NAME)
        self.state = QLabel()
        self.state.setTextFormat(Qt.TextFormat.RichText)
        self.state.setMinimumWidth(1)  # a long track name must not widen the window
        self.mode = QComboBox()
        self.mode.setAccessibleName("Local or online")
        self.mode.addItems(["Local (not listed)", "Online (listed)"])
        self.mode.currentIndexChanged.connect(self.save_mode)
        self.start_button = QPushButton("Start server")
        self.start_button.setObjectName("primary")
        self.start_button.clicked.connect(lambda: self.start_server())
        self.race_button = QPushButton("Current race…")
        self.race_button.setToolTip("Change the weather, laps, bots and other rules while it runs")
        self.race_button.clicked.connect(self.commands.read_race)
        self.players_button = QPushButton("Players…")
        self.players_button.setToolTip("See who is on the server, kick, ban or give a role")
        self.players_button.clicked.connect(self.commands.open_players)
        self.addresses = Addresses(self.background)
        self.addresses.told.connect(self.tell)
        self.restart_button = QPushButton("Restart")
        self.restart_button.clicked.connect(self.restart_server)
        self.stop_button = QPushButton("Stop server")
        self.stop_button.setObjectName("stop")
        self.stop_button.clicked.connect(self.stop_server)
        self.kill_button = QPushButton("Force stop…")
        self.kill_button.setObjectName("force")
        self.kill_button.clicked.connect(self.kill_server)
        bar = QFrame()
        bar.setObjectName("bar")
        # Else a wide window could not be made narrow. The logo and addresses go then.
        theme.fit(
            bar, lambda: bar.setMinimumSize(theme.px(BAR_WIDTH), theme.px(LOGO_HEIGHT) + 20)
        )
        top = QHBoxLayout(bar)
        top.setContentsMargins(16, 10, 16, 10)
        top.setSpacing(8)
        top.addWidget(logo)
        top.addSpacing(10)
        top.addWidget(self.state, 1)
        for widget in (
            self.addresses,
            self.mode,
            self.start_button,
            self.race_button,
            self.players_button,
            self.restart_button,
            self.stop_button,
            self.kill_button,
        ):
            top.addWidget(widget)
        self.names_button = QPushButton("Update names")
        self.names_button.clicked.connect(self.update_names)
        self.install_button = QPushButton("Install in Steam")
        self.install_button.clicked.connect(self.install_server)
        self.no_steam_button = QPushButton("Install without Steam…")
        self.no_steam_button.setToolTip("Download the server from Valve. No account is needed.")
        self.no_steam_button.clicked.connect(self.install_without_steam)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.updates.cancel)
        self.apply_button = QPushButton("Apply now")
        self.apply_button.setObjectName("primary")
        self.apply_button.clicked.connect(self.apply_events)
        self.missing = Notice(self.install_button, self.no_steam_button, problem=True)
        self.config_notice = Notice(problem=True)
        self.no_start = Notice(problem=True)
        self.no_loop = Notice(problem=True)
        self.reported = Notice(self.names_button, problem=True)
        self.unreachable = Notice(closable=True)
        self.found = Notice()
        self.downloading = Notice(self.cancel_button)
        self.lost = Notice(problem=True, closable=True)
        self.crashed = Notice(problem=True, closable=True)
        self.untested = Notice()
        self.ids_shown = Notice(closable=True)
        self.notice = NoticeBar(
            self.lost,
            self.missing,
            self.config_notice,
            self.no_start,
            self.no_loop,
            self.reported,
            self.found,
            self.downloading,
        )
        self.news = NoticeBar(  # below the pages: these come at any time, and must move nothing
            self.crashed, self.unreachable, self.untested, self.ids_shown
        )

        self.server = ServerTab()
        self.roles = RolesTab()
        self.roles.live_role.connect(partial(self.commands.change_roles, players.set_role))
        self.roles.live_ban.connect(partial(self.commands.change_roles, players.set_ban))
        self.roles.unban.connect(partial(self.commands.change_roles, players.unban))
        self.log.command.connect(self.send_command)
        self.settings = SettingsTab()
        self.settings.update_server.connect(lambda: self.run_steamcmd(self.server_dir))
        self.settings.check_server.connect(
            lambda: self.updates.ask_newest_build(self.server_dir)
        )
        self.settings.cancel_button.clicked.connect(self.updates.cancel)
        self.settings.reset_server.connect(self.reset_server)
        self.settings.export.connect(self.export_config)
        self.settings.backups.connect(self.open_backups)
        self.server_page = scrolling(self.server)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.server_page, "Server")
        self.tabs.addTab(self.events, "Events")
        self.roles_page = scrolling(self.roles)
        self.tabs.addTab(self.roles_page, "Roles && Bans")
        self.tabs.addTab(self.log, "Log")
        self.settings_page = scrolling(self.settings)
        self.tabs.addTab(self.settings_page, "Settings")
        self.keys_dialog = KeysDialog(self)
        self.settings.keys_button.clicked.connect(self.show_keys)
        QShortcut(QKeySequence("F1"), self).activated.connect(self.show_keys)
        for number in range(self.tabs.count()):
            keys = QShortcut(QKeySequence(f"Ctrl+{number + 1}"), self)
            keys.activated.connect(partial(self.tabs.setCurrentIndex, number))

        self.changes = QLabel()
        self.changes.setWordWrap(True)
        self.changes.setTextFormat(Qt.TextFormat.PlainText)
        theme.fit(
            self.changes,
            lambda: self.changes.setMinimumHeight(2 * self.changes.fontMetrics().lineSpacing()),
        )
        self.undo_button = QPushButton("Undo")
        self.undo_button.setToolTip("Take back the last change (Ctrl+Z)")
        self.undo_button.clicked.connect(self.undo)
        QShortcut(QKeySequence.StandardKey.Undo, self).activated.connect(self.undo_button.click)
        for page in (self.server, self.events, self.settings):
            UndoKey(page)
        QApplication.instance().focusChanged.connect(self.leave_field)
        self.revert_button = QPushButton("Revert all")
        self.revert_button.setToolTip("Drop all unsaved changes, on every tab")
        self.revert_button.clicked.connect(self.revert)
        self.save_button = QPushButton("Save")
        self.save_button.setObjectName("primary")
        self.save_button.clicked.connect(self.save)
        QShortcut(QKeySequence.StandardKey.Save, self).activated.connect(self.save_button.click)
        foot = QFrame()
        foot.setObjectName("bottom")
        bottom = QHBoxLayout(foot)
        bottom.setContentsMargins(16, 10, 16, 10)
        bottom.setSpacing(8)
        bottom.addWidget(self.changes, 1)
        bottom.addWidget(self.apply_button)
        bottom.addWidget(self.undo_button)
        bottom.addWidget(self.revert_button)
        bottom.addWidget(self.save_button)

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(bar)
        layout.addWidget(self.notice)
        layout.addWidget(self.tabs, 1)
        layout.addWidget(self.news)
        layout.addWidget(foot)
        self.setCentralWidget(body)
        self.tabs.setFocus()  # else the mode has it, and shows that
        WheelGuard(self)

        theme.text_size.follow(self)
        self.history = History()
        self.field: QWidget | None = None  # where the last change was typed
        self.reload()
        for page in (self.server, self.events, self.roles, self.settings):
            page.changed.connect(self.edited)
        self.events.change.connect(lambda *values: self.commands.change(*values))
        self.events.message.connect(self.tell)
        self.tabs.currentChanged.connect(self.refresh)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(POLL_MS)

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
        self.mode.blockSignals(True)
        self.mode.setCurrentIndex(1 if settings.mode == "online" else 0)
        self.mode.blockSignals(False)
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
        self.check_server()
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
        """Take the last change back, and go to where it was."""
        self.leave_field()
        self.history.record(self.tracked())  # without those that were read again meanwhile
        if not self.history.steps:
            self.refresh()
            return
        loop = self.events.active_loop()
        page: QWidget = self.events
        what, rest = "", []
        for each in self.history.undo():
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
        self.tell(f"The last change to {what} is undone.")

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

    def is_running(self) -> bool:
        return find_server(self.server_dir) is not None

    def check_server(self) -> None:
        """Find out whether the server runs, and what the top bar says about it."""
        try:
            server = find_server(self.server_dir)
        except OSError as error:  # not known, so nothing may be saved
            self.running = True
            self.state_text = f"Cannot tell whether the server is running: {error}"
            return
        was_running, self.running = self.running, server is not None
        if self.running:
            if not was_running:
                self.running_since = time.monotonic()
            self.vanished = ""
            if not was_running and self.process is None:  # started elsewhere
                self.exit_code = None
        elif was_running:
            self.vanished = "" if self.told_to_stop else time.strftime("%H:%M")
            self.told_to_stop = self.stop_failed = False
        self.server_mode = server.mode if server else ""
        mode = f" ({self.server_mode})" if self.server_mode else ""
        self.state_text = f"Running{mode}" if self.running else "Stopped"
        if self.running:
            self.starting_since = None
            if self.stopping_since is not None:
                late = time.monotonic() - self.stopping_since > STOP_SECONDS
                self.state_text = "Still running after shutdown was sent" if late else "Stopping…"
        else:
            self.stopping_since = None
            if self.starting_since is not None:
                self.state_text = "Starting…"

    def is_ready(self) -> bool:
        """Whether the running server takes commands. Online it first asks the router."""
        waited = time.monotonic() - self.running_since
        return self.running and (self.log.started() or waited > READY_SECONDS)

    def poll(self) -> None:
        """Each second: look at the server, its log and the files."""
        was_running = self.running
        self.check_server()
        self.log.update_text()
        self.check_start()
        if self.running:
            self.start_errors = self.log.errors()
        else:
            self.log.server_stopped()
            self.addresses.forget()
        # The server also writes its files. Unsaved changes stay until reverted.
        stopped = was_running and not self.running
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
        self.commands.follow_players(reader.players if reader and self.running else None)
        self.updates.check_daily(self.server_dir, self.build)
        if self.restart_mode is not None and not self.running:
            self.start_again()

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

    def race_text(self) -> str:
        """What the second line of the top bar says while the server runs."""
        return self.log.current_race()

    def refresh(self) -> None:
        updates = self.updates
        color = "#7ed08a" if self.running else "#a9bccb"  # on the blue bar
        reachable = self.running and self.log.reachable()
        waiting = self.running and self.stopping_since is None and not self.is_ready()
        state = "Starting…" if waiting else self.state_text
        if self.restart_mode is not None and self.stopping_since is not None:
            state = "Restarting…"
        lines = [state + self.players_text()]
        if reachable:
            lines[0] += " · Reachable"
        if updates.installing and self.server_dir:
            lines = [f"Updating the server{f': {updates.progress} %' if updates.progress else '…'}"]
        if self.running and (race := self.race_text()):
            lines.append(race)
        first, *others = (escape(self.shorten(line)) for line in lines)
        text = f'<span style="color:{color}">●</span> <b>{first}</b>'
        self.state.setText("<br>".join([text, *others]))
        self.state.setToolTip(plain("\n".join(lines)))
        self.fit_bar()
        self.show_notices()
        self.update_pages()

    def fit_bar(self) -> None:
        """In a narrow window what the server does matters more than the logo and the addresses."""
        self.logo.setVisible(self.width() >= ROOM_FOR_LOGO)
        net = self.config.net if self.config else {}
        port = net.get("game port", 30100)
        here = network.local_address() if self.running else ""
        self.addresses.update_from(
            f"{here}:{port}" if here else "",
            str(net.get("public address") or self.log.address()),
            port,
            self.width() >= ROOM_FOR_ADDRESSES,
        )

    def players_text(self) -> str:
        """Bots are not counted."""
        ready = self.is_ready() and self.stopping_since is None
        count = self.log.players() if ready else None
        if count is None:
            return ""
        return f" · {count} player{'' if count == 1 else 's'}"

    def show_notices(self) -> None:
        """Each notice is told every time whether it applies, so none can be left behind."""
        settings, updates = self.settings.edited(), self.updates
        missing = settings.find_server() is None
        in_steam = replace(settings, server_dir="").find_server() is not None
        self.downloading.say(
            f"Downloading the server{f': {updates.progress} %' if updates.progress else ''}",
            "This can take some minutes.",
            updates.installing and self.server_dir is None,
        )
        for button in (self.cancel_button, self.settings.cancel_button):
            button.setEnabled(not updates.download.cancelled)
        self.lost.say(*self.settings_lost)
        self.missing.say(
            *self.missing_text(bool(settings.server_dir), in_steam),
            missing and not updates.installing,
        )
        found = any(self.config_error) and self.new_save_dir()
        self.found.say(
            "The server's files were found in the chosen folder", "Save to open them.", found
        )
        server_first = missing and self.save_dir is None
        self.config_notice.say(*self.config_error, not found and not server_first)
        problems = [problem for file in self.roles.files() for problem in file.problems()]
        self.no_start.say(
            "The server will not start",
            "\n".join(f"{each[0].upper()}{each[1:]}." for each in problems),
            bool(problems),
        )
        name = self.events.active_loop()
        self.no_loop.say(
            f"The event loop {name} does not exist",
            f"The server then replaces {DEFAULT_LOOP} with its own. Choose another event loop.",
            not self.running and self.save_dir is not None
            and replaces_default(self.save_dir, name),
        )
        unreachable = self.running and self.log.reachable() is False
        self.unreachable.say(
            "Not reachable from the internet", self.unreachable_text(), unreachable
        )
        self.reported.say(
            "The server reported a problem", self.reason(self.start_errors), bool(self.start_errors)
        )
        # Its code is known a moment later, and 0 when it was told to stop elsewhere.
        crashed = self.vanished and self.process is None and self.exit_code != 0
        how = f"by itself at {self.vanished}, with code {self.exit_code}"
        if self.exit_code is None:  # started elsewhere, so perhaps also stopped there
            how = f"at {self.vanished}, but not from this app"
        self.crashed.say(
            f"The server stopped {how}",
            "The end of the log may say why.",
            bool(crashed) and self.starting_since is None and NO_START not in self.start_errors,
        )
        warnings = [
            f"{file.prefix}{warning}"
            for file in {id(f): f for f in (*self.changed_files(), *self.roles.files())}.values()
            for warning in file.warnings()
        ]
        self.untested.say(
            f"The app was tested with server build {TESTED_BUILD}, and this is {self.build}",
            "These can be saved, but the server may not accept them:\n" + "\n".join(warnings),
            bool(warnings),
        )
        self.ids_shown.say(
            "Some track or car names could not be read",
            "Their ids are shown. A server update may be the cause.",
            self.names_missing,
        )
        self.settings.newest, self.settings.checked = updates.newest_build, updates.checked
        progress = updates.progress if updates.installing and self.server_dir else None
        self.settings.show_update(self.running, updates.checking, progress, updates.check_error)
        self.settings.show_release(updates.new_version, updates.release_checked)
        news = " (update)" if self.settings.has_update() or updates.new_version else ""
        self.tabs.setTabText(self.tabs.indexOf(self.settings_page), f"Settings{news}")
        old_names = any("AI set path" in error for error in self.start_errors)
        self.names_button.setVisible(old_names and self.events.old_names_in_use())
        can_install = missing and not in_steam and not updates.installing
        self.install_button.setVisible(can_install)
        self.no_steam_button.setVisible(can_install and steamcmd.AVAILABLE)

    def reason(self, errors: list[str]) -> str:
        """Why the server did not start. It does not say so when another program has its port."""
        text = summary(errors)
        port = self.config.net.get("game port") if self.config else None
        if NO_START in errors and not self.running and type(port) is int:
            if network.port_in_use(port):
                text += (
                    f" Another program uses UDP port {port}. Close it, or change the port in the "
                    "Server tab."
                )
        return text

    def update_pages(self) -> None:
        """What can be edited, saved and pressed."""
        self.events.set_running(self.running)
        for page in (self.server_page, self.events, self.roles_page):
            self.tabs.setTabEnabled(self.tabs.indexOf(page), self.config is not None)
        starting = self.starting_since is not None or self.updates.installing
        busy = self.running or starting
        can_send = self.is_ready() and self.server_dir is not None
        can_change = can_send and self.stopping_since is None and not self.commands.applying
        self.server.set_locked(busy, can_change)
        self.events.set_locked(starting or self.commands.applying)
        self.roles.set_locked(busy)
        self.settings.set_locked(busy)
        self.settings.export_button.setEnabled(self.config is not None and not self.dirty)
        self.settings.export_button.setToolTip("Save or revert first" if self.dirty else "")
        self.names_button.setEnabled(not starting)
        self.settings.check_button.setEnabled(
            bool(self.build) and not self.updates.checking and not self.updates.installing
        )
        can_reset = not busy and not self.dirty and self.save_dir and reset.files(self.save_dir)
        self.settings.reset_button.setEnabled(bool(can_reset))
        first = "Stop the server first" if busy else "Save or revert first" if self.dirty else ""
        self.settings.reset_button.setToolTip(first)
        self.settings.backups_button.setEnabled(self.save_dir is not None and not first)
        self.settings.backups_button.setToolTip(first)

        dirty = self.dirty
        problems = self.settings.problems()
        for file in self.changed_files():
            found = file.problems()
            if file is self.config and self.running and not found:
                found = live_config.problems(file)
            problems += [f"{file.prefix}{each}" for each in found]
        waits = self.running and bool(self.events.unapplied)
        if not waits:
            self.commands.not_applied = ""
        others = self.config is not None and self.config.changed  # they go another way
        self.apply_button.setText("Save and apply" if dirty and not others else "Apply now")
        state = dirty, frozenset(self.events.unapplied)
        if self.message_state is None:
            self.message_state = state
        elif self.message_state != state:  # there is something newer to say
            self.message = ""
        text = "Unsaved changes" if dirty else "No unsaved changes"
        tip = ""
        if dirty and problems:
            more = f" (and {len(problems) - 1} more)" if len(problems) > 1 else ""
            text, tip = f"Cannot save. {problems[0]}{more}", "\n".join(problems)
        elif self.commands.not_applied and not dirty:
            tip = self.commands.not_applied
            text = f"Not applied. {tip.splitlines()[0]}"
        elif self.running:
            if waits and not dirty:
                text = "Saved, but the server does not have it yet"
            text = f"{text}. {self.hint()}"
        tone = "bad" if tip else "warn" if dirty or waits else "quiet"
        if self.commands.applying or self.commands.changing:
            text, tip, tone = self.commands.changing_text, "", ""
            if self.commands.applying:
                text = "Changing the server's settings…"
        elif self.message and tone != "bad" and self.message_is_new():
            tip, tone = self.message, self.message_tone
            room = max(200, self.changes.width() * 7 // 4)  # two lines, that wrap at a space
            text = self.changes.fontMetrics().elidedText(tip, Qt.TextElideMode.ElideMiddle, room)
            text = re.sub(r"([/\\])", "\\1\u200b", text)  # a path can wrap at its folders
        self.changes.setText(text)
        self.changes.setToolTip(plain(tip))
        set_tone(self.changes, tone)
        self.undo_button.setEnabled(
            bool(self.history.steps) and not starting and not self.commands.applying
        )
        self.revert_button.setEnabled(dirty and not self.commands.applying)
        live = not self.settings_changed() and all(
            file.live or (file is self.config and can_change) for file in self.changed_files()
        )
        can_save = not starting and not self.commands.applying and (live or not self.running)
        self.save_button.setEnabled(dirty and not problems and can_save)
        set_main(self.save_button, not waits)
        waiting = self.running and not self.is_ready()
        self.save_button.setToolTip(
            "Ctrl+S" if can_save
            else "The server is still starting" if waiting else "Stop the server first"
        )

        ending = self.stopping_since is not None or self.stop_failed
        seen = {
            self.mode: not self.running,  # the state says it then
            self.start_button: not self.running,
            self.race_button: can_send,
            self.players_button: can_send,
            self.addresses: self.is_ready(),
            self.restart_button: can_send and not ending,
            self.stop_button: self.running,
            self.kill_button: self.running and self.server_dir is not None and (
                ending or not can_send
            ),
        }
        # Hide first: with all of them for a moment, a small window would grow and stay so.
        for button in sorted(seen, key=seen.get):
            button.setVisible(seen[button])
        self.mode.setEnabled(not busy)
        self.start_button.setEnabled(not busy and not dirty)
        self.start_button.setToolTip("Save or revert first" if dirty else "")
        self.stop_button.setEnabled(self.server_dir is not None and self.stopping_since is None)
        self.restart_button.setEnabled(not dirty and can_change)
        self.restart_button.setToolTip(
            "Save or revert first" if dirty else "Stop the server and start it again"
        )
        self.log.set_can_send(can_send)
        self.events.set_can_send(can_send and self.stopping_since is None, self.commands.changing)
        self.apply_button.setVisible(bool(self.events.unapplied))
        can_apply = not dirty or (self.save_button.isEnabled() and not others)
        ready = self.events.can_send and not self.commands.changing
        self.apply_button.setEnabled(ready and can_apply)
        self.apply_button.setToolTip(
            "" if not dirty
            else "Saves your changes first" if can_apply
            else plain(problems[0]) if problems
            else "Save or revert the server's settings first"
        )
        self.race_button.setEnabled(self.stopping_since is None and not self.commands.changing)
        self.roles.set_can_send(can_send and self.stopping_since is None)
        self.players_button.setEnabled(self.stopping_since is None)
        name = self.config.net.get("log file name") if self.config else None
        valid = self.save_dir and name and isinstance(name, str)
        self.log.set_file(self.save_dir / name if valid else None)

    def shorten(self, line: str) -> str:
        """Cut with an ellipsis where the buttons begin."""
        room = self.state.width() - 24  # the dot, and bold is wider
        return self.state.fontMetrics().elidedText(line, Qt.TextElideMode.ElideRight, room)

    def missing_text(self, chosen: bool, in_steam: bool) -> tuple[str, str]:
        where = "is not in the folder chosen in Settings" if chosen else "was not found"
        title = f"The server {where}"
        if chosen and in_steam:
            return title, "Clear that field to use the one that Steam installed."
        how = "Wreckfest 2 Dedicated Server from Steam (Library → Tools)"
        if steamcmd.AVAILABLE:
            how = "it with one of the buttons"
        folder = "another folder" if chosen else "its folder"
        return title, f"Install {how}, or choose {folder} in Settings."

    def unreachable_text(self) -> str:
        net = self.config.net if self.config else {}
        if net.get("public address"):
            return "That may not matter if players join through the public address."
        address = network.local_address()
        return (
            f"Forward UDP port {net.get('game port', 30100)} on your router to this computer"
            f"{f', {address}' if address else ''}."
        )

    def reset_server(self) -> None:
        button = QMessageBox.StandardButton
        answer = QMessageBox.warning(
            self,
            "Reset server",
            "Start over with the server's own settings, default_loop and cups?\n\n"
            "The name, password and port are reset too. Your other event loops, roles and bans "
            "stay. Copies of the old files are kept under Backups.\n\n"
            "The app switches to Local, so that the server is not listed without a password.",
            button.Yes | button.Cancel,
            button.Cancel,
        )
        if answer != button.Yes:
            return
        try:
            reset.reset(self.save_dir, self.is_running)
        except (SaveRefused, OSError) as error:
            self.show_error("Not reset", str(error))
        else:
            self.mode.setCurrentIndex(MODES.index("local"))
            self.tell("Done. Start the server to make its new files.", "good")
        self.reload()

    def open_backups(self) -> None:
        try:
            dialog = BackupsDialog(self, self.save_dir)
        except OSError as error:
            self.show_error("Backups", str(error))
            return
        if not dialog.exec() or not (backup := dialog.backup()):
            return
        button = QMessageBox.StandardButton
        text = f"Put back {backup.name} as it was until {when(backup)}?"
        if backup.target.exists():
            text += "\n\nThe file as it is now becomes a backup."
        answer = QMessageBox.question(
            self, "Restore", plain(text), button.Yes | button.Cancel, button.Cancel
        )
        if answer != button.Yes:
            return
        try:
            backups.restore(backup, self.is_running)
        except (SaveRefused, OSError) as error:
            self.show_error("Not restored", str(error))
        else:
            self.tell(f"Restored {backup.name} as it was until {when(backup)}.", "good")
        self.reload()

    def export_config(self) -> None:
        password = False
        if self.config.net.get("password"):
            button = QMessageBox.StandardButton
            answer = QMessageBox.question(
                self,
                "Export",
                "Include the server password? It is stored as plain text.",
                button.Yes | button.No | button.Cancel,
                button.No,
            )
            if answer not in (button.Yes, button.No):
                return
            password = answer == button.Yes
        name = Path.home() / f"wreckfest2-server-{date.today()}.zip"
        target, _ = QFileDialog.getSaveFileName(self, "Export", str(name), "Zip files (*.zip)")
        if not target:
            return
        try:
            files = export(self.save_dir, Path(target), password)
        except (OSError, ValueError) as error:
            self.show_error("Not exported", str(error))
            return
        self.tell(f"Exported {len(files)} files to {target}", "good")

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
        send_config = self.running and self.config is not None and self.config.changed
        try:
            for file in self.changed_files():
                if file is self.config and send_config:
                    continue
                file.save(self.is_running)
                if self.running:
                    self.events.saved(file)
            if self.settings_changed():
                save_settings(self.settings.edited())
        except (SaveRefused, OSError) as error:
            self.show_error("Not saved", str(error))
            return False
        self.start_errors = []  # from the files as they were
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
        versions = {"Server build": self.build, "Server running": str(self.running)}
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

    def add_log_file(self) -> None:
        """The server names none by default. Errors, the current track and weather come from it."""
        if self.config is None or self.config.net.get("log file name") not in (None, ""):
            return
        self.config.net["log file name"] = LOG_FILE
        try:
            self.config.save(self.is_running)
        except (SaveRefused, OSError) as error:  # the server can run without it
            self.tell(f"No log file: {error}", "bad")
        self.reload()

    def put_log_aside(self) -> None:
        path = self.log.reader.path if self.log.reader else None
        try:
            if path and path.parent == self.save_dir and not self.is_running():
                put_aside(path, date.today())
        except OSError as error:  # the server can go on with the old one
            self.tell(f"The old log was not put aside: {error}", "bad")

    def start_server(self, mode: str = "") -> None:
        """The config and the log are prepared first: a running server has both in use."""
        self.add_log_file()
        self.put_log_aside()
        settings = self.settings.settings
        try:
            if self.save_dir and replaces_default(self.save_dir, self.events.active_loop()):
                back_up(loop_path(self.save_dir, DEFAULT_LOOP))
            self.process = control.start(replace(settings, mode=mode or settings.mode))
        except (control.ControlError, OSError) as error:
            self.show_error("Not started", str(error))
        else:
            self.starting_since = time.monotonic()
            self.vanished, self.exit_code = "", None
            self.start_errors = []
            self.log.forget_errors()
        self.poll()

    def check_start(self) -> None:
        """Notice a start that failed. Also collects the ended process."""
        code = self.process.poll() if self.process else None
        ended = code is not None
        if ended:
            self.process, self.exit_code = None, code
        if self.starting_since is None:
            return
        if ended or time.monotonic() - self.starting_since > START_SECONDS:
            self.starting_since = None
            self.state_text = "Stopped"
            reason = f"It ended with code {code}." if ended else "It has not appeared."
            text = f"The server did not start. {reason}\n{self.reason(self.log.errors())}"
            self.show_error("Not started", text.strip())

    def stop_server(self) -> None:
        if self.sure_about_players("Stop server", "Stop the server?"):
            self.send_stop()

    def restart_server(self) -> None:
        """A stop and a start, in the mode that it runs in."""
        if self.sure_about_players("Restart", "Restart the server?"):
            self.restart_mode = self.server_mode
            self.send_stop()

    def start_again(self) -> None:
        mode, self.restart_mode = self.restart_mode, None
        if self.dirty:
            self.tell("Not started again. Save or revert your changes first.", "bad")
        else:
            self.start_server(mode or "")

    def sure_about_players(self, title: str, question: str) -> bool:
        """Asks only if somebody is on the server, as far as the log tells."""
        self.log.update_text()
        count = self.log.players()
        if not count:
            return True
        who = "1 player is" if count == 1 else f"{count} players are"
        return self.sure_to_end(title, f"{question}\n\n{who} on it and will be disconnected.")

    def send_stop(self) -> None:
        self.stop_failed = False
        self.stopping_since = time.monotonic()
        self.told_to_stop = True
        self.commands.send("shutdown", self.shutdown_sent)
        self.poll()

    def stop_again(self) -> None:
        """The server drops what is typed before it has started."""
        self.poll()
        since = self.stopping_since  # None once the server has stopped
        if since is not None and time.monotonic() - since < STOP_SECONDS:
            self.commands.send("shutdown", self.shutdown_sent)

    def shutdown_sent(self, answer: str | None, error: str) -> None:
        """The top bar shows how it goes on."""
        if answer is not None and not control.stopping(answer):
            QTimer.singleShot(STOP_AGAIN, self, self.stop_again)
        if error:
            self.stopping_since = self.restart_mode = None
            self.told_to_stop = False
            self.stop_failed = True
            self.refresh()
            self.show_error("Not sent", error)
        elif answer is not None:
            self.log.show_answer("shutdown", answer)

    def send_command(self, command: str) -> None:
        """From the Log tab."""
        command = command.strip()
        if command.lower() in ("exit", "quit"):
            text = f"{command} ends the server at once. Players are disconnected."
            if not self.sure_to_end("Send", text):
                return
        if command.lower() not in ("shutdown", "exit", "quit"):
            self.commands.send(command)
            return
        self.told_to_stop = True
        self.commands.send(command, self.shutdown_sent if command == "shutdown" else self.exit_sent)

    def exit_sent(self, answer: str | None, error: str) -> None:
        if error:
            self.told_to_stop = False
            self.show_error("Not sent", error)

    def kill_server(self) -> None:
        """For a server that does not react to Stop server."""
        if self.sure_to_end("Force stop", "End the server at once? Players are disconnected."):
            self.told_to_stop = True
            self.restart_mode = None
            try:
                control.kill(self.server_dir)
            except control.ControlError as error:
                self.told_to_stop = False
                self.show_error("Not stopped", str(error))
            self.poll()

    def sure_to_end(self, title: str, text: str) -> bool:
        button = QMessageBox.StandardButton
        answer = QMessageBox.warning(
            self, title, text, button.Yes | button.Cancel, button.Cancel
        )
        return answer == button.Yes

    def hint(self) -> str:
        """For the foot, while the server runs."""
        if "loop" in self.events.unapplied:
            return f"{self.apply_button.text()} starts the event loop again from race 1."
        if self.events.unapplied:
            return f"{self.apply_button.text()} does not interrupt the race."
        loop = self.events.loops.get(self.events.active_loop())
        if loop and loop.changed:
            return "After Save, Apply now starts the event loop again from race 1."
        page = self.tabs.currentWidget()
        page = page.widget() if isinstance(page, QScrollArea) else page
        return getattr(page, "HINT", "")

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
        """What just happened, for some seconds in the foot or until the next edit or save.

        `tone` as in set_tone().
        """
        self.message_state = None
        self.message_tone = tone
        self.message, self.message_since = text.strip(), time.monotonic()
        self.refresh()

    def message_is_new(self) -> bool:
        return time.monotonic() - self.message_since < MESSAGE_SECONDS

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
        self.fit_bar()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.dirty:
            button = QMessageBox.StandardButton
            choices = button.Discard | button.Cancel
            if self.save_button.isEnabled():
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
