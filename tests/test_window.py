import json
import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from wf2_servergui.core import platform, steam
from wf2_servergui.core.settings import load_settings
from wf2_servergui.core.tracks import Track
from wf2_servergui.ui.main_window import MainWindow

FIXTURE = Path(__file__).parent / "fixtures/server_config.scnf"
SERVER = r"S:\common\Wreckfest 2 Dedicated Server\Wreckfest2.exe"


@pytest.fixture
def processes(monkeypatch):
    running = []
    monkeypatch.setattr(platform, "processes", lambda: iter(running))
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


def stored(save_dir):
    return json.loads((save_dir / FIXTURE.name).read_text("utf-8"))


def test_shows_the_file(window):
    assert window.server.name.text() == "Test Server"
    assert window.server.countdown.text() == "100 s"
    assert "Stopped" in window.state.text()
    assert not window.dirty
    assert not window.save_button.isEnabled()


def test_edit_save(window, save_dir):
    expected = stored(save_dir)
    net, game = expected["net server config"][0], expected["game server config"][0]
    window.server.description.setPlainText("New")
    window.server.port.setValue(30200)
    window.server.countdown.setValue(45.5)
    window.server.flags["cup auto rotate"].setChecked(True)
    net.update({"description": "New", "game port": 30200})
    game.update({"countdown time": 45500, "flags": "cup auto rotate"})
    window.save_button.click()
    assert stored(save_dir) == expected
    assert not window.dirty


def test_undone_edit_is_not_a_change(window):
    window.server.flags["cup auto rotate"].setChecked(True)
    assert window.dirty
    window.server.flags["cup auto rotate"].setChecked(False)
    assert not window.dirty


def test_revert(window):
    window.server.port.setValue(1)
    window.revert_button.click()
    assert window.server.port.value() == 30100
    assert not window.dirty


def test_problem_blocks_saving(window):
    window.server.description.setPlainText("x" * 513)
    assert not window.save_button.isEnabled()
    assert "description" in window.changes.text()


def test_running_server_locks_fields(window, processes):
    window.server.port.setValue(30200)
    processes.append([SERVER, "--local-server"])
    window.poll()
    assert "Running (local)" in window.state.text()
    assert window.server.name.isReadOnly() and window.server.name.isEnabled()
    assert not window.server.flags["cup auto rotate"].isEnabled()
    assert not window.save_button.isEnabled()
    processes.clear()
    window.poll()
    assert not window.server.name.isReadOnly()
    assert window.server.port.value() == 30200  # the unsaved edit is kept


def test_server_started_after_last_poll(window, processes, save_dir, monkeypatch):
    errors = []
    monkeypatch.setattr(window, "show_error", errors.append)
    before = stored(save_dir)
    window.server.port.setValue(30200)
    processes.append([SERVER])
    window.save_button.click()
    assert len(errors) == 1
    assert stored(save_dir) == before
    assert window.dirty


def test_shutdown_reloads_what_the_server_wrote(window, processes, save_dir):
    processes.append([SERVER])
    window.poll()
    data = stored(save_dir)
    data["net server config"][0]["name"] = "Written by server"
    (save_dir / FIXTURE.name).write_text(json.dumps(data), "utf-8")
    processes.clear()
    window.poll()
    assert window.server.name.text() == "Written by server"


def test_unknown_server_state_locks(window, monkeypatch):
    def fail():
        raise OSError("no access")

    monkeypatch.setattr(platform, "processes", fail)
    window.server.port.setValue(30200)
    window.poll()
    assert not window.save_button.isEnabled()


def test_out_of_range_value_is_shown_and_not_changed(window, save_dir):
    data = stored(save_dir)
    data["game server config"][0]["countdown time"] = 1500
    del data["game server config"][0]["voting time"]
    (save_dir / FIXTURE.name).write_text(json.dumps(data), "utf-8")
    window.reload()
    assert window.server.countdown.value() == 1.5
    assert not window.server.voting.isEnabled()
    assert not window.dirty


def group(window, index):
    item = window.events.tree.topLevelItem(index)
    return [item.child(row) for row in range(item.childCount())]


def cells(window, row):
    return [window.events.table.item(row, column).text() for column in range(8)]


def test_event_loops(window, save_dir):
    track = Track("track10_1", "track10", "Crash Canyon", "Waypoint Race", "", "", "")
    window.events.set_game_data(None, [track], {"rain": "Heavy Rain"})
    window.events.load(window.config, save_dir)
    default, other = group(window, 0)
    assert default.text(0) == "default_loop (in use)"
    assert cells(window, 0) == [
        "1", "Crash Canyon", "Waypoint Race", "Default", "Heavy Rain", "", "", "–"
    ]
    assert not window.events.use_button.isEnabled()
    window.events.tree.setCurrentItem(other)
    assert "cannot be read" in window.events.text.text()
    window.events.use_button.click()
    assert other.text(0) == "other (in use)"
    window.save_button.click()
    assert stored(save_dir)["game server config"][0]["event loop name"] == "other"


def test_cups_and_single_races(window, save_dir):
    cup = {"cup name": "Test Cup", "cup description": "Text", "event loop": "default_loop.becl"}
    (save_dir / "server_cup_config.ccnl").write_text(json.dumps({"cups": [cup]}), "utf-8")
    tracks = [Track(f"track10_{n}", "track10", "Crash Canyon", f"L{n}", "", "", "") for n in "12"]
    window.events.set_game_data(None, tracks, {})
    window.events.load(window.config, save_dir)
    (item,) = group(window, 1)
    window.events.tree.setCurrentItem(item)
    assert window.events.title.text() == "Test Cup"
    assert cells(window, 0)[2] == "L1"
    assert window.events.use_button.isHidden()
    (venue,) = group(window, 2)
    assert venue.childCount() == 2
    window.events.tree.setCurrentItem(venue.child(1))
    assert window.events.title.text() == "Crash Canyon: L2"
    assert window.events.table.isHidden()


def test_event_loop_is_locked_while_running(window, processes):
    window.events.tree.setCurrentItem(group(window, 0)[1])
    processes.append([SERVER])
    window.poll()
    assert not window.events.use_button.isEnabled()


def test_settings(window, tmp_path):
    window.settings.edits["save_dir"].setText(str(tmp_path / "missing"))
    assert not window.save_button.isEnabled()
    (tmp_path / "empty").mkdir()
    window.settings.edits["save_dir"].setText(str(tmp_path / "empty"))
    window.save_button.click()
    assert load_settings().save_dir == str(tmp_path / "empty")
    assert "cannot be read" in window.notice.text()
    assert not window.tabs.isTabEnabled(0)
    window.settings.edits["save_dir"].clear()
    window.save_button.click()
    assert window.server.name.text() == "Test Server"


def test_close_asks_about_unsaved_changes(window, monkeypatch):
    button = QMessageBox.StandardButton
    answers = [button.Cancel, button.Discard]
    monkeypatch.setattr(QMessageBox, "question", lambda *_: answers.pop(0))
    window.server.port.setValue(30200)
    assert not window.close()
    assert window.close()
    assert not answers


def test_opens_without_a_server(library, processes, monkeypatch):
    monkeypatch.setattr(platform, "steam_roots", lambda: [])
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.timer.stop()
    app.processEvents()
    assert "save folder was not found" in window.notice.text()
    window.deleteLater()
