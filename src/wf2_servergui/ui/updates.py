"""Newer versions of the server and of the app, and installing the server without Steam."""

import time
from datetime import datetime
from functools import partial
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QMessageBox, QWidget

from wf2_servergui.core import steamcmd, update

from .background import Background
from .plain import plain

DAY = 24 * 60 * 60  # seconds


class Updates(QObject):
    """What is known about newer versions, and the download that runs. The window shows it."""

    changed = Signal()
    failed = Signal(str, str)  # title and text
    told = Signal(str)  # for the foot of the window
    installed = Signal(object)  # the server's folder
    progressed = Signal(str)  # percent, from the thread of the download

    def __init__(self, window: QWidget, background: Background) -> None:
        super().__init__(window)
        self.window, self.background = window, background
        self.installing = False
        self.download = steamcmd.Download()  # the running one, or the last
        self.progress = ""  # percent
        self.checking = False
        self.check_error = ""
        self.newest_build = ""  # Steam's, once it is known
        self.checked = ""  # at what time
        self.new_version: str | None = ""  # of the app, None if that is not known
        self.release_checked = False
        self.last_check: float | None = None
        self.progressed.connect(self.show_progress)

    def check(self, server_dir: Path | None, build: str) -> None:
        """When the app opens, and each day that it stays open."""
        self.last_check = time.monotonic()
        self.check_release()
        self.check_build(server_dir, build)

    def check_daily(self, server_dir: Path | None, build: str) -> None:
        due = self.last_check is not None and time.monotonic() - self.last_check > DAY
        if due and not self.checking and not self.installing:
            self.check(server_dir, build)

    def check_release(self) -> None:
        self.background.run(update.newer_release, self.show_release)

    def show_release(self, found: str | None, error: str) -> None:
        self.new_version, self.release_checked = found, True
        self.changed.emit()

    def check_build(self, server_dir: Path | None, build: str) -> None:
        """Only if SteamCMD is there: it is a large download."""
        if build and steamcmd.checker(server_dir).is_file():
            self.find_newest_build(server_dir)

    def ask_newest_build(self, server_dir: Path | None) -> None:
        """The button in Settings."""
        program = steamcmd.checker(server_dir)
        if not program.is_file():
            button = QMessageBox.StandardButton
            answer = QMessageBox.question(
                self.window,
                "Check for updates",
                plain(
                    "The app asks Steam with Valve's SteamCMD. It is downloaded once, takes about "
                    f"260 MB and goes to {program.parent}.\n\nAfter that the app checks by itself "
                    "when it opens. No account is needed. Download it?"
                ),
                button.Yes | button.Cancel,
                button.Yes,
            )
            if answer != button.Yes:
                return
        self.find_newest_build(server_dir)

    def find_newest_build(self, server_dir: Path | None) -> None:
        self.checking, self.check_error = True, ""
        self.changed.emit()
        self.background.run(
            partial(steamcmd.newest_build, steamcmd.checker(server_dir)), self.show_newest_build
        )

    def show_newest_build(self, found: str | None, error: str) -> None:
        self.checking = False
        self.check_error = f"Not checked: {error}" if error else ""
        self.newest_build = found or ""
        self.checked = f"{datetime.now():%H:%M}"
        self.changed.emit()

    def install(self, server_dir: Path, is_update: bool) -> None:
        """Install or update the server in the background."""
        self.installing = True
        self.download = steamcmd.Download()
        self.progress = self.check_error = ""
        self.changed.emit()
        self.background.run(
            partial(steamcmd.install, server_dir, self.progressed.emit, self.download),
            partial(self.show_installed, "Not updated" if is_update else "Not installed"),
        )

    def cancel(self) -> None:
        self.download.cancel()
        self.changed.emit()

    def show_progress(self, percent: str) -> None:
        self.progress = percent
        self.changed.emit()

    def show_installed(self, failed: str, server_dir: Path | None, error: str) -> None:
        self.installing = False
        if server_dir is not None:  # also when Cancel came too late
            self.installed.emit(server_dir)
        elif self.download.cancelled:
            self.told.emit(f"{failed}. {error}")
        else:
            self.check_error = f"{failed}: {error}"
            self.changed.emit()
            self.failed.emit(failed, error)
