"""The window: the top bar, notices, tabs and bottom bar.

It looks at the server and the files every second, and sends what the tabs ask for to the server.
"""

import re
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import replace
from datetime import date, datetime
from functools import partial
from html import escape
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QCloseEvent,
    QDesktopServices,
    QKeySequence,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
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
    reset,
    steamcmd,
    update,
)
from wf2_servergui.core.events import loop_path, shipped_ai_sets
from wf2_servergui.core.export import export
from wf2_servergui.core.files import JsonFile, SaveRefused
from wf2_servergui.core.logfile import put_aside, summary
from wf2_servergui.core.process import find_server
from wf2_servergui.core.server_config import FILE_NAME, LOG_FILE, ServerConfig, section
from wf2_servergui.core.settings import load_settings, save_settings
from wf2_servergui.core.steam import INSTALL_LINK, TESTED_BUILD, is_tested, server_build
from wf2_servergui.core.tracks import (
    ai_sets,
    car_names,
    damage_types,
    names_missing,
    read_tracks,
)

from . import theme
from .backups_dialog import BackupsDialog, when
from .events_tab import EventsTab
from .keys import KeysDialog
from .log_tab import LogTab
from .notice import Notice, NoticeBar
from .players_dialog import PlayersDialog
from .race_dialog import RaceDialog
from .roles_tab import RolesTab
from .section import Scroll, resize_to, set_main, set_tone
from .server_tab import ServerTab
from .settings_tab import SettingsTab
from .wheel import WheelGuard

POLL_MS = 1000
MESSAGE_SECONDS = 8
START_SECONDS = 90  # a new Proton prefix takes a while
STOP_SECONDS = 15
STOP_AGAIN = 1000  # ms
MODES = ("local", "online")
LOGO = Path(__file__).parent / "logo.png"
LOGO_HEIGHT = 40


class MainWindow(QMainWindow):
    """Holds the opened files, what the server does, and what is not saved or applied yet."""

    answered = Signal(str, object)  # one command of a change, answer or None
    progressed = Signal(str)  # percent of a download
    finished = Signal(object)  # background work is done: what to do with the result

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{update.NAME} {update.VERSION}")
        resize_to(self, 1200, 860)
        self.setMinimumHeight(460)  # the pages can be lower than is of use, because they scroll
        self.config: ServerConfig | None = None
        self.running = False
        self.process = None  # what start() returned, until it ends
        self.starting_since: float | None = None
        self.stopping_since: float | None = None
        self.start_errors: list[str] = []
        self.finished.connect(self.finish)
        self.changing = False
        self.applying = False  # the settings are on their way to the running server
        self.close_after = False
        self.muted = False  # another window tells about the error
        self.refused: tuple[int, str, str] | None = None  # the cup that the server did not take
        self.not_applied = ""  # why the server did not take the saved files
        self.message_tone = ""
        self.message_state: tuple | None = None  # what was unsaved and not applied at that time
        self.changing_text = ""
        self.message = ""  # what just happened, in the foot for a moment
        self.message_since = 0.0
        self.check_error = ""
        self.answered.connect(self.show_answer)
        self.race_dialog: RaceDialog | None = None
        self.race_track = ""  # what the dialog was about
        self.players_dialog: PlayersDialog | None = None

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
        self.start_button.clicked.connect(self.start_server)
        self.race_button = QPushButton("Current race…")
        self.race_button.setToolTip("Change the weather, laps, bots and other rules while it runs")
        self.race_button.clicked.connect(self.read_race)
        self.players_button = QPushButton("Players…")
        self.players_button.setToolTip("See who is on the server, kick, ban or give a role")
        self.players_button.clicked.connect(self.open_players)
        self.stop_button = QPushButton("Stop server")
        self.stop_button.setObjectName("stop")
        self.stop_button.clicked.connect(self.stop_server)
        self.kill_button = QPushButton("Force stop…")
        self.kill_button.setObjectName("force")
        self.kill_button.clicked.connect(self.kill_server)
        bar = QFrame()
        bar.setObjectName("bar")
        top = QHBoxLayout(bar)
        top.setContentsMargins(16, 10, 16, 10)
        top.setSpacing(8)
        top.addWidget(logo)
        top.addSpacing(10)
        top.addWidget(self.state, 1)
        for widget in (
            self.mode,
            self.start_button,
            self.race_button,
            self.players_button,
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
        self.installing = False
        self.progress = ""  # percent
        self.progressed.connect(self.show_progress)
        self.newest_build = ""
        self.checking = False
        self.new_version: str | None = ""
        self.release_checked = False
        self.apply_button = QPushButton("Apply now")
        self.apply_button.setObjectName("primary")
        self.apply_button.clicked.connect(self.apply_events)
        self.missing = Notice(self.install_button, self.no_steam_button, problem=True)
        self.config_notice = Notice(problem=True)
        self.no_start = Notice(problem=True)
        self.reported = Notice(self.names_button, problem=True)
        self.unreachable = Notice(closable=True)
        self.found = Notice()
        self.downloading = Notice()
        self.untested = Notice()
        self.ids_shown = Notice(closable=True)
        self.notice = NoticeBar(
            self.missing,
            self.config_notice,
            self.no_start,
            self.reported,
            self.found,
            self.downloading,
        )
        self.news = NoticeBar(  # below the pages: these come at any time, and must move nothing
            self.unreachable, self.untested, self.ids_shown
        )

        self.server = ServerTab()
        self.events = EventsTab()
        self.roles = RolesTab()
        self.roles.live_role.connect(partial(self.change_roles, players.set_role))
        self.roles.live_ban.connect(partial(self.change_roles, players.set_ban))
        self.roles.unban.connect(partial(self.change_roles, players.unban))
        self.log = LogTab()
        self.log.command.connect(self.send_command)
        self.settings = SettingsTab()
        self.settings.update_server.connect(lambda: self.run_steamcmd(self.server_dir))
        self.settings.check_server.connect(self.ask_newest_build)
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
        theme.fit(
            self.changes,
            lambda: self.changes.setMinimumHeight(2 * self.changes.fontMetrics().lineSpacing()),
        )
        self.revert_button = QPushButton("Revert")
        self.revert_button.clicked.connect(self.reload)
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
        self.reload()
        self.server.changed.connect(self.refresh)
        self.events.changed.connect(self.refresh)
        self.roles.changed.connect(self.refresh)
        self.events.change.connect(lambda *values: self.change(*values))
        self.events.message.connect(self.tell)
        self.settings.changed.connect(self.refresh)
        self.tabs.currentChanged.connect(self.refresh)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(POLL_MS)

    def reload(self) -> None:
        """Read the settings and the server's files again. Unsaved changes are lost."""
        settings = load_settings()
        self.server_dir = settings.find_server()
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
        self.config_error = ""
        self.disk_state = self.read_disk_state()
        if self.save_dir is None:
            start = "Press Start server" if steamcmd.AVAILABLE else "Start the server from Steam"
            self.config_error = (
                f"The save folder was not found. {start} once to make it, or choose the folder in "
                "Settings."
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
                    f"{FILE_NAME} is missing. The server makes a new one, with its default "
                    "settings, when it starts."
                )
            except (OSError, ValueError) as error:
                self.config = None
                self.config_error = f"{self.save_dir / FILE_NAME} cannot be read: {error}"
        self.check_server()
        self.refresh()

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
        self.running = server is not None
        mode = f" ({server.mode})" if server and server.mode else ""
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

    def poll(self) -> None:
        """Each second: look at the server, its log and the files."""
        was_running = self.running
        self.check_server()
        self.log.update_text()
        self.check_start()
        if self.running:
            self.start_errors = self.log.errors()
        else:
            self.log.forget_reachable()  # the next start finds out again
        # The server also writes its files. Unsaved changes stay until reverted.
        stopped = was_running and not self.running
        if self.settings.has_update():  # until Steam or the user has updated it
            updated = self.server_dir is None or server_build(self.server_dir) != self.build
            stopped = stopped or updated
        changed = stopped or self.read_disk_state() != self.disk_state or self.folder_appeared()
        if changed and not self.dirty:
            self.reload()
        else:
            self.refresh()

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

    def changed_files(self) -> list[JsonFile]:
        config = [self.config] if self.config else []
        return [
            file for file in (*config, *self.events.files(), *self.roles.files()) if file.changed
        ]

    def new_save_dir(self) -> bool:
        """Whether the folders in Settings, not saved yet, lead to the server's files."""
        folder = self.settings.edited().find_save_dir()
        return folder is not None and folder != self.save_dir and (folder / FILE_NAME).is_file()

    def race_text(self) -> str:
        """What the second line of the top bar says while the server runs."""
        return self.log.current_race()

    def refresh(self) -> None:
        color = "#7ed08a" if self.running else "#a9bccb"  # on the blue bar
        reachable = self.running and self.log.reachable()
        lines = [self.state_text + (" · Reachable from the internet" if reachable else "")]
        if self.installing and self.server_dir:
            lines = [f"Updating the server{f': {self.progress} %' if self.progress else '…'}"]
        if self.running and (race := self.race_text()):
            lines.append(race)
        first, *others = (escape(self.shorten(line)) for line in lines)
        text = f'<span style="color:{color}">●</span> <b>{first}</b>'
        self.state.setText("<br>".join([text, *others]))
        self.state.setToolTip("\n".join(lines))
        self.show_notices()
        self.update_pages()

    def show_notices(self) -> None:
        """Each notice is told every time whether it applies, so none can be left behind."""
        settings = self.settings.edited()
        missing = settings.find_server() is None
        in_steam = replace(settings, server_dir="").find_server() is not None
        self.downloading.say(
            f"Downloading the server{f': {self.progress} %' if self.progress else '.'}"
            " This can take some minutes.",
            self.installing and self.server_dir is None,
        )
        self.missing.say(
            self.missing_text(bool(settings.server_dir), in_steam), missing and not self.installing
        )
        found = bool(self.config_error) and self.new_save_dir()
        self.found.say(
            "The server's files were found in the chosen folder. Save to open them.", found
        )
        server_first = missing and self.save_dir is None
        self.config_notice.say(self.config_error, not found and not server_first)
        problems = [problem for file in self.roles.files() for problem in file.problems()]
        self.no_start.say("\n".join(f"The server will not start: {each}." for each in problems))
        unreachable = self.running and self.log.reachable() is False
        self.unreachable.say(self.unreachable_text() if unreachable else "")
        self.reported.say(
            f"The server reported: {summary(self.start_errors)}", bool(self.start_errors)
        )
        warnings = [
            f"{file.prefix}{warning}"
            for file in {id(f): f for f in (*self.changed_files(), *self.roles.files())}.values()
            for warning in file.warnings()
        ]
        self.untested.say(
            f"The app was tested with server build {TESTED_BUILD}, and this is {self.build}. "
            "These can be saved, but the server may not accept them:\n" + "\n".join(warnings),
            bool(warnings),
        )
        self.ids_shown.say(
            "Some track or car names could not be read, so ids are shown. A server update may be "
            "the cause.",
            self.names_missing,
        )
        progress = self.progress if self.installing and self.server_dir else None
        self.settings.show_update(self.running, self.checking, progress, self.check_error)
        self.settings.show_release(self.new_version, self.release_checked)
        news = " (update)" if self.settings.has_update() or self.new_version else ""
        self.tabs.setTabText(self.tabs.indexOf(self.settings_page), f"Settings{news}")
        old_names = any("AI set path" in error for error in self.start_errors)
        self.names_button.setVisible(old_names and self.events.old_names_in_use())
        can_install = missing and not in_steam and not self.installing
        self.install_button.setVisible(can_install)
        self.no_steam_button.setVisible(can_install and steamcmd.AVAILABLE)

    def update_pages(self) -> None:
        """What can be edited, saved and pressed."""
        self.events.set_running(self.running)
        for page in (self.server_page, self.events, self.roles_page):
            self.tabs.setTabEnabled(self.tabs.indexOf(page), self.config is not None)
        starting = self.starting_since is not None or self.installing
        busy = self.running or starting
        can_send = self.running and self.server_dir is not None
        can_change = can_send and self.stopping_since is None and not self.applying
        self.server.set_locked(busy, can_change)
        self.events.set_locked(starting or self.applying)
        self.roles.set_locked(busy)
        self.settings.set_locked(busy)
        self.settings.export_button.setEnabled(self.config is not None and not self.dirty)
        self.settings.export_button.setToolTip("Save or revert first" if self.dirty else "")
        self.names_button.setEnabled(not starting)
        self.settings.check_button.setEnabled(
            bool(self.build) and not self.checking and not self.installing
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
            self.not_applied = ""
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
        elif self.not_applied and not dirty:
            tip = self.not_applied
            text = f"Not applied. {tip.splitlines()[0]}"
        elif self.running:
            if waits and not dirty:
                text = "Saved, but the server does not have it yet"
            text = f"{text}. {self.hint()}"
        tone = "bad" if tip else "warn" if dirty or waits else "quiet"
        if self.applying or self.changing:
            text = "Changing the server's settings…" if self.applying else self.changing_text
            tip = ""
            tone = ""
        elif self.message and tone != "bad" and self.message_is_new():
            tip, tone = self.message, self.message_tone
            room = max(200, self.changes.width() * 7 // 4)  # two lines, that wrap at a space
            text = self.changes.fontMetrics().elidedText(tip, Qt.TextElideMode.ElideMiddle, room)
            text = re.sub(r"([/\\])", "\\1\u200b", text)  # a path can wrap at its folders
        self.changes.setText(text)
        self.changes.setToolTip(tip)
        set_tone(self.changes, tone)
        self.revert_button.setEnabled(dirty and not self.applying)
        live = not self.settings_changed() and all(
            file.live or (file is self.config and can_change) for file in self.changed_files()
        )
        can_save = not starting and not self.applying and (live or not self.running)
        self.save_button.setEnabled(dirty and not problems and can_save)
        set_main(self.save_button, not waits)
        self.save_button.setToolTip("Ctrl+S" if can_save else "Stop the server first")

        seen = {
            self.mode: not self.running,  # the state says it then
            self.start_button: not self.running,
            self.race_button: can_send,
            self.players_button: can_send,
            self.stop_button: self.running,
            self.kill_button: can_send,
        }
        # Hide first: with all of them for a moment, a small window would grow and stay so.
        for button in sorted(seen, key=seen.get):
            button.setVisible(seen[button])
        self.mode.setEnabled(not busy)
        self.start_button.setEnabled(not busy and not dirty)
        self.start_button.setToolTip("Save or revert first" if dirty else "")
        self.stop_button.setEnabled(self.server_dir is not None and self.stopping_since is None)
        self.log.set_can_send(can_send)
        self.events.set_can_send(can_send and self.stopping_since is None, self.changing)
        self.apply_button.setVisible(bool(self.events.unapplied))
        can_apply = not dirty or (self.save_button.isEnabled() and not others)
        self.apply_button.setEnabled(self.events.can_send and not self.changing and can_apply)
        self.apply_button.setToolTip(
            "" if not dirty
            else "Saves your changes first" if can_apply
            else problems[0] if problems
            else "Save or revert the server's settings first"
        )
        self.race_button.setEnabled(self.stopping_since is None and not self.changing)
        self.roles.set_can_send(can_send and self.stopping_since is None)
        self.players_button.setEnabled(self.stopping_since is None)
        name = self.config.net.get("log file name") if self.config else None
        valid = self.save_dir and name and isinstance(name, str)
        self.log.set_file(self.save_dir / name if valid else None)

    def shorten(self, line: str) -> str:
        """Cut with an ellipsis where the buttons begin."""
        room = self.state.width() - 24  # the dot, and bold is wider
        return self.state.fontMetrics().elidedText(line, Qt.TextElideMode.ElideRight, room)

    def missing_text(self, chosen: bool, in_steam: bool) -> str:
        if chosen and in_steam:
            return (
                "The server is not in the folder chosen in Settings. Clear that field to use the "
                "one that Steam installed."
            )
        where = "is not in the folder chosen in Settings" if chosen else "was not found"
        how = "Wreckfest 2 Dedicated Server from Steam (Library → Tools)"
        if steamcmd.AVAILABLE:
            how = "it with one of the buttons"
        return (
            f"The server {where}. Install {how}, or choose {'another' if chosen else 'its'} "
            "folder in Settings."
        )

    def unreachable_text(self) -> str:
        net = self.config.net if self.config else {}
        if net.get("public address"):
            return (
                "Not reachable from the internet. That may not matter if players join through "
                "the public address."
            )
        address = network.local_address()
        return (
            f"Not reachable from the internet. Forward UDP port {net.get('game port', 30100)} on "
            f"your router to this computer{f', {address}' if address else ''}."
        )

    def check_update(self) -> None:
        self.in_background(update.newer_release, self.show_update)

    def show_update(self, found: str | None, error: str) -> None:
        self.new_version, self.release_checked = found, True
        self.refresh()

    def check_server_build(self) -> None:
        """When the app opens. Only if SteamCMD is there: it is a large download."""
        if self.build and steamcmd.checker(self.server_dir).is_file():
            self.find_newest_build()

    def ask_newest_build(self) -> None:
        """The button in Settings."""
        program = steamcmd.checker(self.server_dir)
        if not program.is_file():
            button = QMessageBox.StandardButton
            answer = QMessageBox.question(
                self,
                "Check for updates",
                "The app asks Steam with Valve's SteamCMD. It is downloaded once, takes about "
                f"260 MB and goes to {program.parent}.\n\nAfter that the app checks by itself when "
                "it opens. No account is needed. Download it?",
                button.Yes | button.Cancel,
                button.Yes,
            )
            if answer != button.Yes:
                return
        self.find_newest_build()

    def find_newest_build(self) -> None:
        self.checking, self.check_error = True, ""
        self.refresh()
        self.in_background(
            partial(steamcmd.newest_build, steamcmd.checker(self.server_dir)),
            self.show_newest_build,
        )

    def show_newest_build(self, found: str | None, error: str) -> None:
        self.checking = False
        self.check_error = f"Not checked: {error}" if error else ""
        self.newest_build = self.settings.newest = found or ""
        self.settings.checked = f"{datetime.now():%H:%M}"
        self.refresh()

    def reset_server(self) -> None:
        button = QMessageBox.StandardButton
        answer = QMessageBox.warning(
            self,
            "Reset server",
            "Start over with the server's own settings, default_loop and cups?\n\n"
            "The server's name, password and port are reset too. The old files go to "
            "the backups. Your other event loops, roles and bans stay.\n\n"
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
            self, "Restore", text, button.Yes | button.Cancel, button.Cancel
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
        self.installing = True
        self.progress = self.check_error = ""
        self.refresh()
        failed = "Not updated" if server_dir == self.server_dir else "Not installed"
        self.in_background(
            partial(steamcmd.install, server_dir, self.progressed.emit),
            partial(self.show_installed, failed),
        )

    def show_progress(self, percent: str) -> None:
        self.progress = percent
        self.refresh()

    def show_installed(self, failed: str, server_dir: Path | None, error: str) -> None:
        self.installing = False
        if error:
            self.check_error = f"{failed}: {error}"
            self.refresh()
            self.show_error(failed, error)
            return
        # Kept in the settings, because Steam does not know this server.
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
        self.not_applied = ""
        if send_config:
            self.apply_config()
        else:
            self.reload()
        return True

    def apply_config(self) -> None:
        """Send the changed settings to the running server, which writes the file itself."""
        self.applying = True
        self.refresh()
        self.in_background(
            partial(
                live_config.apply,
                self.server_dir,
                self.config.path,
                live_config.changes(self.config),
                self.answered.emit,
            ),
            self.show_config_applied,
        )

    def show_config_applied(self, _: None, error: str) -> None:
        self.applying = False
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
        """The mode is saved at once: it is not part of the form."""
        self.settings.settings = replace(self.settings.settings, mode=MODES[index])
        self.settings.show_command()
        try:
            save_settings(self.settings.settings)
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

    def start_server(self) -> None:
        """The config and the log are prepared first: a running server has both in use."""
        self.add_log_file()
        self.put_log_aside()
        try:
            self.process = control.start(self.settings.settings)
        except control.ControlError as error:
            self.show_error("Not started", str(error))
        else:
            self.starting_since = time.monotonic()
            self.start_errors = []
            self.log.forget_errors()
        self.poll()

    def check_start(self) -> None:
        """Notice a start that failed. Also collects the ended process."""
        code = self.process.poll() if self.process else None
        ended = code is not None
        if ended:
            self.process = None
        if self.starting_since is None:
            return
        if ended or time.monotonic() - self.starting_since > START_SECONDS:
            self.starting_since = None
            self.state_text = "Stopped"
            reason = f"It ended with code {code}." if ended else "It has not appeared."
            text = f"The server did not start. {reason}\n{summary(self.log.errors())}"
            self.show_error("Not started", text.strip())

    def stop_server(self) -> None:
        self.stopping_since = time.monotonic()
        self.send_command("shutdown")
        self.poll()

    def stop_again(self) -> None:
        """The server drops what is typed before it has started."""
        self.poll()
        since = self.stopping_since  # None once the server has stopped
        if since is not None and time.monotonic() - since < STOP_SECONDS:
            self.send_command("shutdown")

    def kill_server(self) -> None:
        """For a server that does not react to Stop server."""
        button = QMessageBox.StandardButton
        answer = QMessageBox.warning(
            self,
            "Force stop",
            "End the server at once? Players are disconnected.",
            button.Yes | button.Cancel,
            button.Cancel,
        )
        if answer == button.Yes:
            try:
                control.kill(self.server_dir)
            except control.ControlError as error:
                self.show_error("Not stopped", str(error))
            self.poll()

    def in_background(self, work: Callable, done: Callable[[object, str], None]) -> None:
        """The server's console takes a moment. `done` gets the result or None, and an error."""

        def run() -> None:
            try:
                result, error = work(), ""
            except control.ControlError as problem:
                result, error = None, str(problem)
            except Exception as problem:
                self.finished.emit(partial(self.work_failed, done, problem))
                return
            self.finished.emit(partial(done, result, error))

        threading.Thread(target=run, daemon=True).start()

    def work_failed(self, done: Callable[[object, str], None], problem: Exception) -> None:
        """An error that nobody expected. Whoever waits is told, and the error window shows it."""
        self.muted = True
        try:
            done(None, str(problem) or type(problem).__name__)
        finally:
            self.muted = False
        raise problem

    def finish(self, done: Callable[[], None]) -> None:
        """Runs in the window's own thread."""
        done()

    def send_command(self, command: str) -> None:
        self.in_background(
            partial(control.send, self.server_dir, command), partial(self.command_sent, command)
        )

    def command_sent(self, command: str, answer: str | None, error: str) -> None:
        if command == "shutdown" and answer is not None and not control.stopping(answer):
            QTimer.singleShot(STOP_AGAIN, self, self.stop_again)
        if error:
            if command == "shutdown":
                self.stopping_since = None
            self.show_error("Not sent", error)
            return
        if answer is not None:
            self.log.show_answer(command, answer)
        if command != "shutdown":  # the top bar shows that
            place = "the server's own window" if answer is None else "the Log tab"
            self.tell(f"Sent. The server's answer is in {place}.")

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
        self.change(commands, wanted, parts)

    def change(
        self, commands: list[str], wanted: dict, applied: set[str] | None = None
    ) -> None:
        """Send commands and check that the race then has the wanted values.

        `applied` is what the server reads again with them, as in EventsTab.unapplied.
        """
        self.changing = True
        self.changing_text = "Applying…" if applied else "Changing…"
        self.message = self.not_applied = ""
        self.refused = None
        self.refresh()
        self.in_background(
            partial(live.change, self.server_dir, commands, wanted, self.answered.emit),
            partial(self.show_change, wanted, applied or set()),
        )

    def show_answer(self, command: str, answer: str | None) -> None:
        self.log.update_text()
        if answer is not None:
            self.log.show_answer(command, answer)
            self.refused = live.refused_cup(answer) or self.refused
        self.refresh()

    def show_change(
        self,
        wanted: dict,
        applied: set[str],
        values: dict | None,
        error: str,
    ) -> None:
        """Show how a change went.

        `wanted` is what was asked for and `values` what the server has now, or None if its answer
        could not be read. `applied` names the files that it was told to read again.
        """
        self.changing = False
        self.log.update_text()
        failed = "Not applied" if applied else "Not changed"
        if error:
            if self.refused and (reason := self.events.show_refused(*self.refused)):
                self.tabs.setCurrentWidget(self.events)
                error = (
                    f"{reason}\n\nChoose another event loop under Races from, then press "
                    "Apply now. No cup can be started until then."
                )
                self.not_applied = reason
            elif applied:
                self.not_applied = error
            self.refresh()
            self.show_error(failed, error)
            return
        if values is None or values == wanted:
            self.events.unapplied.difference_update(applied)
        if values is None:
            self.tell("Sent. The answer is in the server's own window.")
            return
        track = values.get("track", "")
        kept = {field: value for field, value in values.items() if value != wanted[field]}
        if kept:
            text = ", ".join(self.describe(kept, track))
            self.refresh()
            text = f"The server did not take all of it. It has: {text}"
            self.not_applied = text if applied else ""
            self.refresh()
            self.show_error(failed, text)
            return
        if applied:
            names = {"loop": "races", "cups": "cups"}
            news = " and ".join(name for part, name in names.items() if part in applied)
            self.tell(f"Applied. The server has the new {news}.", "good")
            return
        self.tell("Done. " + ", ".join(self.describe(values, track)), "good")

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

    def describe(self, values: dict, track: str) -> list[str]:
        """The values of a race with their names, for showing."""
        tracks = {t.id: f"{t.venue}: {t.layout}" for t in self.events.tracks}
        names = {
            "track": tracks,
            "weather": self.events.weathers(track or self.race_track),
            "damage": self.events.damage,
            "runners": {0: "auto"} | {share: f"{share}%" for share in range(1, 101)},
        }
        labels = {"track": "", "weather": "", "damage": "damage ", "cars": "max cars "}
        return [
            f"{labels.get(field, field + ' ')}{names.get(field, {}).get(value, value)}"
            for field, value in values.items()
        ]

    def read_race(self) -> None:
        """The dialog opens at once and is filled when the server has answered."""
        dialog = self.race_dialog = RaceDialog(self)
        dialog.accepted.connect(self.change_race)
        dialog.end_race.connect(lambda: self.change(["race_end"], {}))
        dialog.open()
        self.in_background(
            partial(live.read_race, self.server_dir), partial(self.show_race, dialog)
        )

    def show_race(self, dialog: RaceDialog, race: live.Race | None, error: str) -> None:
        if dialog is not self.race_dialog or not dialog.isVisible():  # closed meanwhile
            return
        if race is None:
            dialog.reject()
            self.show_error("Current race", error)
            return
        (title,) = self.describe({"track": race.track}, "")
        weathers = self.events.weathers(race.track)
        dialog.show_race(race, title, weathers, self.events.damage)

    def change_race(self) -> None:
        race = self.race_dialog.old
        self.race_track = race.track
        if wanted := live.changes(race, self.race_dialog.race()):
            self.change(live.commands(wanted), wanted)

    def open_players(self) -> None:
        dialog = self.players_dialog = PlayersDialog(self)
        ask, answered = self.ask_players, self.answered.emit
        dialog.refresh.connect(lambda: ask("Reading the players…", players.read))
        dialog.kick.connect(lambda player: ask("Kicking…", players.kick, player, answered))
        dialog.set_role.connect(
            lambda *values: ask("Changing the role…", players.change_role, *values, answered)
        )
        dialog.ban.connect(lambda *values: ask("Banning…", players.ban, *values, answered))
        dialog.open()
        dialog.refresh.emit()

    def change_roles(self, action: Callable, *values: object) -> None:
        """Roles and bans while the server runs. It writes the file."""
        self.in_background(
            partial(action, self.server_dir, *values, self.answered.emit), self.show_roles_changed
        )

    def show_roles_changed(self, _: None, error: str) -> None:
        self.poll()  # reads the file again
        if error:
            self.show_error("Not changed", error)
        else:
            self.tell("Sent. The list shows the change.")

    def ask_players(self, text: str, action: Callable, *values: object) -> None:
        dialog = self.players_dialog
        dialog.set_busy(text)
        self.in_background(
            partial(action, self.server_dir, *values), partial(self.show_players, dialog)
        )

    def show_players(
        self, dialog: PlayersDialog, found: list[players.Player] | None, error: str
    ) -> None:
        if dialog is self.players_dialog and dialog.isVisible():
            dialog.show_players(found)
        elif not error:
            return
        if error:  # also when closed meanwhile: a kick or a ban may have failed
            self.show_error("Players", error)

    def show_error(self, title: str, text: str) -> None:
        if not self.muted:
            QMessageBox.critical(self, title, text)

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
            if self.applying and answer == button.Save:  # closes when the server has answered
                self.close_after = True
                event.ignore()
                return
        event.accept()


def scrolling(page: QWidget) -> QScrollArea:
    """So that a high page does not keep the window from being small."""
    area = Scroll(page)
    area.setFrameShape(QScrollArea.Shape.NoFrame)
    return area
