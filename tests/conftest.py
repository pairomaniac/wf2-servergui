import json
import os
import shutil
import sys
from pathlib import Path

import pytest
from helpers import DAMAGE, FIXTURE, RACES, SERVER, group
from PySide6.QtCore import QEvent
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QMessageBox,
)

from wf2_servergui.core import (
    control,
    platform,
    steam,
)
from wf2_servergui.core.tracks import BUILT_IN_AI_SETS, DERBIES, Track
from wf2_servergui.ui import theme
from wf2_servergui.ui.main_window import MainWindow

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True, scope="session")
def usual_text():
    """Without a screen Qt finds no fonts on Windows, and measures each letter as a wide box."""
    app = QApplication.instance() or QApplication([])
    if sys.platform == "win32":
        folder = Path(os.environ["WINDIR"]) / "Fonts"
        for file in ("segoeui.ttf", "segoeuib.ttf"):
            assert QFontDatabase.addApplicationFont(str(folder / file)) >= 0, f"no {file}"
        app.setFont(QFont("Segoe UI", 9))
    return app


@pytest.fixture(autouse=True)
def own_config(tmp_path, monkeypatch):
    """No test may touch the real settings and presets."""
    monkeypatch.setattr(platform, "config_dir", lambda: tmp_path / "config")


@pytest.fixture(autouse=True)
def raised(monkeypatch):
    """Errors in what Qt calls, such as a button's code or a dialog's stand-in: Qt only prints them.

    They fail the test. One that expects an error takes it out of the list.
    """
    found = []
    monkeypatch.setattr(sys, "excepthook", lambda *error: found.append(error))
    yield found
    if found:
        raise found[0][1]


@pytest.fixture(autouse=True)
def send_all(monkeypatch):
    """Tests stand in for control.send(), and that answers here too. Returns the real one."""

    def one_by_one(folder, commands):
        answers = [control.send(folder, command) for command in commands]
        return None if None in answers else answers

    real = control.send_all
    monkeypatch.setattr(control, "send_all", one_by_one)
    return real


@pytest.fixture
def library(tmp_path, monkeypatch):
    """A Steam install whose server is in a second library."""
    root = tmp_path / "steam"
    library = tmp_path / "Second library"
    (root / "steamapps").mkdir(parents=True)
    (library / "steamapps/common/Wreckfest 2 Dedicated Server").mkdir(parents=True)
    (library / "steamapps/common/Wreckfest 2 Dedicated Server/Wreckfest2.exe").touch()
    escaped = str(library).replace("\\", "\\\\")
    (root / "steamapps/libraryfolders.vdf").write_text(f'"0" {{ "path" "{escaped}" }}', "utf-8")
    (library / "steamapps/appmanifest_3519390.acf").write_text(
        '"installdir" "Wreckfest 2 Dedicated Server"', "utf-8"
    )
    monkeypatch.setattr(platform, "steam_roots", lambda: [root])
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    return library


@pytest.fixture
def processes(monkeypatch):
    running = []
    monkeypatch.setattr(platform, "processes", lambda *_: iter(running))
    monkeypatch.setattr(platform, "process_arguments", lambda _: [])  # the ids are made up
    return running


@pytest.fixture
def save_dir(library, processes):
    server = library / "steamapps/common/Wreckfest 2 Dedicated Server"
    folder = platform.local_appdata(server, steam.SERVER_APP) / "Wreckfest 2"
    folder.mkdir(parents=True)
    shutil.copy(FIXTURE, folder)
    event = {"level": [{"level id": "track10_1", "weather path": "data/x/rain.weat"}]}
    (folder / "default_loop.becl").write_text(json.dumps({"events": [event]}), "utf-8")
    (folder / "other.becl").write_text("{}", "utf-8")
    return folder


@pytest.fixture
def window(save_dir):
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.timer.stop()
    window.show()
    app.processEvents()
    yield window
    window.hide()
    window.deleteLater()
    # Without an event loop it would stay, and every change of style would do them all.
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture
def errors(window, monkeypatch):
    found = []
    monkeypatch.setattr(window, "show_error", lambda title, text: found.append(text))
    return found


@pytest.fixture
def editing(window, save_dir):
    """A loop of three races, open in the editor."""
    events = [
        {
            "level": [{"level id": track, "ai set path": "old.aist", "game mode id": mode}],
            "rules": [{"laps": 3, "time limit": 5, "flags": "", "new key": 1}],
            "bot count": 8,
        }
        for track, mode in RACES
    ]
    events[0] = {"bbmeta": "ecnf v0 n3", **events[0]}
    (save_dir / "default_loop.becl").write_text(json.dumps({"events": events}), "utf-8")
    race = ("bangerrace", "gauntlet")
    kinds = {"Main": race, "Oval": race, "Derby": DERBIES, "Waypoint": ("waypointrace",)}
    found = [
        Track(f"track0{n}_1", f"track0{n}", f"Venue {n}", name, "", "", "", modes)
        for n, (name, modes) in enumerate(kinds.items(), 1)
    ]
    window.events.set_game_data(
        save_dir, found, {**BUILT_IN_AI_SETS, "good.aist": "Good Cars"}, {}, DAMAGE
    )
    window.events.load(window.config, save_dir)
    window.refresh()
    return window.events


@pytest.fixture
def console(window, processes, monkeypatch):
    """A running server that takes every command. Its answers, and what was typed."""
    answers = {"cup": "Cup is inactive. Cup commands:"}
    typed = []

    def send(folder, command):
        typed.append(command)
        return answers.get(command, "")

    monkeypatch.setattr(control, "send", send)
    processes.append((5, [SERVER]))
    window.poll()
    return answers, typed


@pytest.fixture
def cups(window, save_dir):
    """Two cups, the first one open."""
    data = {
        "cups": [
            {
                "bbmeta": "ccnf v2 n2",
                "race settings": [
                    {"flags": "", "start order": "random", "last race multiplier": 1}
                ],
                "event loop": "default_loop.becl",
                "cup name": "One",
                "icon": "",
                "car restriction": [
                    {"bbmeta": "ccre v0 n2", "allowed car type": "bus", "flags": "reverse rule"},
                    {"allowed car type": "car01", "flags": "reverse rule"},
                ],
            },
            {"event loop": "other.becl", "cup name": "Two", "car restriction": []},
        ]
    }
    (save_dir / "server_cup_config.ccnl").write_text(json.dumps(data), "utf-8")
    cars = {"bus": "Bus", "car01": "Slayer", "car02": "Hornet"}
    window.events.set_game_data(None, [], {}, cars, {})
    window.events.load(window.config, save_dir)
    window.events.tree.setCurrentItem(group(window, 1)[0])
    return window.events


@pytest.fixture
def styled(window):
    """The app's own style, which the other tests go without."""
    app = QApplication.instance()
    style, palette = app.style().name(), app.palette()
    theme.apply(app, False)
    yield
    app.setStyleSheet("")
    app.setStyle(style)
    app.setPalette(palette)


@pytest.fixture
def chosen(tmp_path, monkeypatch):
    """The files that the file window returns, the folder of a friend, and the messages."""
    files, messages = [], []
    folder = tmp_path / "friend"
    folder.mkdir()
    monkeypatch.setattr(
        QFileDialog, "getOpenFileNames", lambda *_: ([str(path) for path in files], "")
    )
    monkeypatch.setattr(QMessageBox, "information", lambda *args: messages.append(args[2]))
    return files, folder, messages
