import sys
from pathlib import Path

import pytest
from PySide6.QtWidgets import QMessageBox

from wf2_servergui.core import platform

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the menu of a Linux desktop")


@pytest.fixture
def shortcut(tmp_path, monkeypatch):
    """Its path, for a copy that pipx installed."""
    if set('"`$\\%') & set(str(tmp_path)):
        pytest.skip("no shortcut from a folder with such letters")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "venv"))
    monkeypatch.setattr(sys, "argv", [str(tmp_path / "my bin/wf2-servergui")])
    (tmp_path / "venv").mkdir()
    (tmp_path / "venv/pipx_metadata.json").touch()
    return tmp_path / "data/applications/wf2-servergui.desktop"


@pytest.fixture
def asked(monkeypatch):
    """The questions so far. The first item is the answer to give."""
    found = [QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, "question", lambda *a: found.append(a[2]) or found[0])
    return found


def test_yes_at_the_first_start(shortcut, asked, window, tmp_path):
    tab = window.settings
    tab.offer_shortcut()
    lines = dict(line.split("=", 1) for line in shortcut.read_text("utf-8").splitlines()[1:])
    assert lines["Name"] == "Wreckfest 2 ServerGUI"
    assert lines["Exec"] == f'"{lines["TryExec"]}"' == f'"{tmp_path}/my bin/wf2-servergui"'
    icon = Path(lines["Icon"])
    assert icon.read_bytes()[16:24] == bytes([0, 0, 1, 0] * 2)  # 256 x 256
    assert tab.menu_button.text().startswith("Remove") and not tab.menu_button.isHidden()
    tab.menu_button.click()
    assert not shortcut.exists() and not icon.exists()
    tab.offer_shortcut()
    assert len(asked) == 2  # one question
    tab.menu_button.click()
    assert shortcut.exists() and icon.exists()


def test_no_at_the_first_start(shortcut, asked, window):
    asked[0] = QMessageBox.StandardButton.No
    window.settings.offer_shortcut()
    window.settings.offer_shortcut()
    assert len(asked) == 2 and not shortcut.exists()
    assert window.settings.menu_button.text().startswith("Add")


def test_no_question_if_it_is_there(shortcut, asked, window):
    shortcut.parent.mkdir(parents=True)
    shortcut.write_text("mine", "utf-8")
    window.settings.offer_shortcut()
    assert len(asked) == 1 and shortcut.read_text("utf-8") == "mine"


def test_one_that_cannot_be_written(shortcut, asked, window, tmp_path, monkeypatch):
    errors = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: errors.append(a[1]))
    (tmp_path / "data").write_text("a file", "utf-8")
    window.settings.offer_shortcut()
    assert errors == ["Not added"]


@pytest.mark.parametrize(
    "command", ["venv/bin/wf2-servergui", "x/__main__.py", "a%b/wf2-servergui"]
)
def test_not_for_other_ways_to_start(
    shortcut, asked, window, tmp_path, monkeypatch, command
):
    monkeypatch.setattr(sys, "argv", [str(tmp_path / command)])
    window.settings.offer_shortcut()
    window.settings.show_shortcut()
    assert platform.shortcut() is None
    assert len(asked) == 1 and window.settings.menu_button.isHidden()


def test_not_without_pipx(shortcut, tmp_path):
    (tmp_path / "venv/pipx_metadata.json").unlink()
    assert platform.shortcut() is None
