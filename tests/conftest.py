import os
import sys
from pathlib import Path

import pytest
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

from wf2_servergui.core import control, platform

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
