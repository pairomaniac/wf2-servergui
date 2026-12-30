"""All notices of the window, and when each of them applies."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from PySide6.QtWidgets import QPushButton

from wf2_servergui.core import network, steamcmd
from wf2_servergui.core.events import DEFAULT_LOOP, replaces_default
from wf2_servergui.core.logfile import NO_START
from wf2_servergui.core.steam import TESTED_BUILD

from .allow import allow, follow
from .notice import Notice, NoticeBar

if TYPE_CHECKING:
    from .main_window import MainWindow


class Notices:
    """`first` is under the top bar. `news` is below the pages: it comes at any time."""

    def __init__(self, window: MainWindow) -> None:
        self.window = window
        self.names_button = QPushButton("Update names")
        self.names_button.clicked.connect(window.update_names)
        self.install_button = QPushButton("Install in Steam")
        self.install_button.clicked.connect(window.install_server)
        self.no_steam_button = QPushButton("Install without Steam…")
        self.no_steam_button.setToolTip("Download the server from Valve. No account is needed.")
        self.no_steam_button.clicked.connect(window.install_without_steam)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(window.updates.cancel)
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
        settings = window.settings
        self.release_button = QPushButton(settings.release_button.text())
        self.release_button.clicked.connect(settings.release_button.click)
        self.steam_button = QPushButton(settings.steam_button.text())
        self.steam_button.clicked.connect(settings.steam_button.click)
        self.update_button = QPushButton(settings.update_button.text())
        self.update_button.clicked.connect(self.update_server)
        self.not_now = QPushButton("Not now"), QPushButton("Not now")
        self.new_version = Notice(self.release_button, self.not_now[0])
        self.new_build = Notice(self.steam_button, self.update_button, self.not_now[1])
        for button, notice in zip(self.not_now, (self.new_version, self.new_build), strict=True):
            button.setToolTip("Hide this until the app is opened again")
            button.clicked.connect(notice.close_row)
        self.first = NoticeBar(
            self.lost,
            self.missing,
            self.config_notice,
            self.no_start,
            self.no_loop,
            self.reported,
            self.found,
            self.downloading,
        )
        self.news = NoticeBar(
            self.crashed,
            self.unreachable,
            self.untested,
            self.ids_shown,
            self.new_build,
            self.new_version,
        )

    def show_notices(self) -> None:
        """Each notice is told every time whether it applies, so none can be left behind."""
        window, runner = self.window, self.window.runner
        settings, updates = window.settings.edited(), window.updates
        missing = settings.find_server() is None
        in_steam = missing and replace(settings, server_dir="").find_server() is not None
        self.downloading.say(
            f"Downloading the server{f': {updates.progress} %' if updates.progress else ''}",
            "This can take some minutes.",
            updates.installing and window.server_dir is None,
        )
        for button in (self.cancel_button, window.settings.cancel_button):
            allow(button, (updates.download.cancelled, "It is stopping"))
        self.lost.say(*window.settings_lost)
        self.missing.say(
            *self.missing_text(bool(settings.server_dir), in_steam),
            missing and not updates.installing,
        )
        found = any(window.config_error) and window.new_save_dir()
        self.found.say(
            "The server's files were found in the chosen folder", "Save to open them.", found
        )
        server_first = missing and window.save_dir is None
        self.config_notice.say(*window.config_error, not found and not server_first)
        problems = [problem for file in window.roles.files() for problem in file.problems()]
        self.no_start.say(
            "The server will not start",
            "\n".join(f"{each[0].upper()}{each[1:]}." for each in problems),
            bool(problems),
        )
        name = window.events.active_loop()
        self.no_loop.say(
            f"The event loop {name} does not exist",
            f"The server then replaces {DEFAULT_LOOP} with its own. Choose another event loop.",
            not runner.running and window.save_dir is not None
            and replaces_default(window.save_dir, name),
        )
        unreachable = runner.running and window.log.reachable() is False
        self.unreachable.say(
            "Not reachable from the internet", self.unreachable_text(), unreachable
        )
        self.reported.say(
            "The server reported a problem",
            runner.reason(runner.start_errors),
            bool(runner.start_errors),
        )
        # Its code is known a moment later, and 0 when it was told to stop elsewhere.
        crashed = runner.vanished and runner.process is None and runner.exit_code != 0
        how = f"by itself at {runner.vanished}, with code {runner.exit_code}"
        if runner.exit_code is None:  # started elsewhere, so perhaps also stopped there
            how = f"at {runner.vanished}, but not from this app"
        self.crashed.say(
            f"The server stopped {how}",
            "The end of the log may say why.",
            bool(crashed) and runner.starting_since is None and NO_START not in runner.start_errors,
        )
        files = {id(f): f for f in (*window.changed_files(), *window.roles.files())}
        warnings = [
            f"{file.prefix}{warning}"
            for file in files.values()
            for warning in file.warnings()
        ]
        self.untested.say(
            f"The app was tested with server build {TESTED_BUILD}, and this is {window.build}",
            "These can be saved, but the server may not accept them:\n" + "\n".join(warnings),
            bool(warnings),
        )
        self.ids_shown.say(
            "Some track or car names could not be read",
            "Their ids are shown. A server update may be the cause.",
            window.names_missing,
        )
        old_names = any("AI set path" in error for error in runner.start_errors)
        self.names_button.setVisible(old_names and window.events.old_names_in_use())
        can_install = missing and not in_steam and not updates.installing
        self.install_button.setVisible(can_install)
        self.no_steam_button.setVisible(can_install and steamcmd.AVAILABLE)

    def show_newer(self) -> None:
        """Newer versions, with the buttons of the Settings tab. Those are set before."""
        window, settings, updates = self.window, self.window.settings, self.window.updates
        version = updates.new_version
        self.new_version.say(f"Version {version} of the app is out" if version else "")
        self.new_build.say(
            "A newer build of the server is out",
            settings.how_to_update(window.runner.running),
            settings.has_update() and not updates.installing,
        )
        for button, source in (
            (self.steam_button, settings.steam_button),
            (self.update_button, settings.update_button),
        ):
            button.setVisible(not source.isHidden())
            follow(button, source)

    def update_server(self) -> None:
        """The Settings tab shows how far it is, and has Cancel."""
        self.window.tabs.setCurrentWidget(self.window.settings_page)
        self.window.settings.update_button.click()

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
        net = self.window.config.net if self.window.config else {}
        if net.get("public address"):
            return "That may not matter if players join through the public address."
        address = network.local_address()
        return (
            f"Forward UDP port {net.get('game port', 30100)} on your router to this computer"
            f"{f', {address}' if address else ''}."
        )
