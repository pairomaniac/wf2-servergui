"""The app starts the way people start it. All other tests open the window themselves."""

import os
import subprocess
import sys
import threading

import shiboken6
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication

from wf2_servergui import __main__
from wf2_servergui.core import update
from wf2_servergui.ui.background import Background
from wf2_servergui.ui.main_window import MainWindow
from wf2_servergui.ui.settings_tab import SettingsTab


def test_the_command_starts(tmp_path):
    folders = ("HOME", "USERPROFILE", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "APPDATA", "LOCALAPPDATA")
    result = subprocess.run(
        [sys.executable, "-m", "wf2_servergui", "--selfcheck"],
        env={**os.environ, **dict.fromkeys(folders, str(tmp_path))},
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0 and "Traceback" not in result.stderr, result.stderr


def test_the_whole_start(window, monkeypatch):
    """Also what the check above leaves out: the updates and the question about a shortcut."""
    asked, opened = [], []

    class App:
        """The app that the tests have already: there can be only one."""

        def __init__(self, _):
            self.app = QApplication.instance()

        def __getattr__(self, name):
            return getattr(self.app, name)

        def exec(self):
            opened.extend(
                each for each in self.app.topLevelWidgets()
                if isinstance(each, MainWindow) and each.isVisible() and each is not window
            )
            return 0

    monkeypatch.setattr(sys, "argv", ["wf2-servergui"])
    monkeypatch.setattr(__main__, "QApplication", App)
    monkeypatch.setattr(__main__, "follow_system", lambda _: None)
    monkeypatch.setattr(update, "newer_release", lambda: asked.append("release"))
    monkeypatch.setattr(
        SettingsTab, "offer_shortcut", lambda _: asked.append("shortcut")
    )
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)  # put back afterwards
    assert __main__.main() == 0
    assert "shortcut" in asked and len(opened) == 1
    opened[0].timer.stop()
    opened[0].close()


def test_work_that_ends_after_the_window_is_gone(monkeypatch):
    """The app crashed when the thread told an object that was being deleted."""
    parent, go, told, wrong = QObject(), threading.Event(), [], []
    monkeypatch.setattr(threading, "excepthook", lambda args: wrong.append(args.exc_value))
    background = Background(parent)
    before = set(threading.enumerate())
    background.run(go.wait, lambda *_: told.append(1))
    (thread,) = set(threading.enumerate()) - before
    shiboken6.delete(parent)
    go.set()
    thread.join(10)
    assert background.closed and not told and not wrong and not thread.is_alive()
