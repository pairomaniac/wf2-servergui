import json
import shutil
import time
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from wf2_servergui.core import control, platform, steam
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
    processes.append((5, [SERVER, "--local-server"]))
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
    monkeypatch.setattr(window, "show_error", lambda title, text: errors.append(text))
    before = stored(save_dir)
    window.server.port.setValue(30200)
    processes.append((5, [SERVER]))
    window.save_button.click()
    assert len(errors) == 1
    assert stored(save_dir) == before
    assert window.dirty


def test_shutdown_reloads_what_the_server_wrote(window, processes, save_dir):
    processes.append((5, [SERVER]))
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
    return [window.events.table.item(row, column).text() for column in range(7)]


def test_event_loops(window, save_dir):
    track = Track("track10_1", "track10", "Crash Canyon", "Waypoint Race", "", "", "")
    window.events.set_game_data(None, [track], {})
    window.events.load(window.config, save_dir)
    default, other = group(window, 0)
    assert default.text(0) == "default_loop (in use)"
    assert cells(window, 0) == [
        "1", "Crash Canyon", "Waypoint Race", "Default", "", "", "–"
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
    processes.append((5, [SERVER]))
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


class FakeProcess:
    code = None

    def poll(self):
        return self.code


@pytest.fixture
def errors(window, monkeypatch):
    found = []
    monkeypatch.setattr(window, "show_error", lambda title, text: found.append(text))
    return found


def wait_until(condition):
    for _ in range(200):
        QApplication.processEvents()
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError("timed out")


def test_start_and_stop(window, processes, errors, monkeypatch):
    started, commands = [], []
    monkeypatch.setattr(control, "start", lambda settings: started.append(settings.mode)
                        or FakeProcess())
    monkeypatch.setattr(control, "send", lambda folder, text: commands.append(text))
    window.mode.setCurrentIndex(1)
    assert load_settings().mode == "online"
    window.start_button.click()
    assert started == ["online"]
    assert "Starting" in window.state.text()
    assert not window.start_button.isEnabled()
    assert window.server.name.isReadOnly()
    processes.append((5, [SERVER, "--server"]))
    window.poll()
    assert "Running (online)" in window.state.text()
    window.stop_button.click()
    wait_until(lambda: commands == ["shutdown"])
    assert "Stopping" in window.state.text()
    window.stopping_since -= 100
    window.poll()
    assert "Still running" in window.state.text()
    processes.clear()
    window.poll()
    assert "Stopped" in window.state.text()
    assert window.start_button.isEnabled()
    assert not errors


def test_failed_start(window, errors, monkeypatch):
    process = FakeProcess()
    monkeypatch.setattr(control, "start", lambda settings: process)
    window.start_button.click()
    process.code = 1
    window.poll()
    assert "code 1" in errors[0]
    assert "Stopped" in window.state.text()
    assert window.start_button.isEnabled()


def test_failed_shutdown_is_reported(window, processes, errors, monkeypatch):
    def fail(folder, text):
        raise control.ControlError("no console")

    monkeypatch.setattr(control, "send", fail)
    processes.append((5, [SERVER]))
    window.poll()
    window.stop_button.click()
    wait_until(lambda: errors)
    window.poll()
    assert errors == ["no console"]
    assert window.stop_button.isEnabled()


def test_force_stop_asks_first(window, processes, monkeypatch):
    killed = []
    button = QMessageBox.StandardButton
    answers = [button.Cancel, button.Yes]
    monkeypatch.setattr(QMessageBox, "warning", lambda *_: answers.pop(0))
    monkeypatch.setattr(platform, "kill", killed.append)
    processes.append((5, [SERVER]))
    window.poll()
    window.kill_button.click()
    assert not killed
    window.kill_button.click()
    assert killed == [5]


def test_no_start_with_unsaved_changes(window):
    window.server.port.setValue(30200)
    assert not window.start_button.isEnabled()


def test_log(window, save_dir):
    assert "No log file" in window.log.note.text()
    data = stored(save_dir)
    data["net server config"][0]["log file name"] = "a.log"
    (save_dir / FIXTURE.name).write_text(json.dumps(data), "utf-8")
    window.reload()
    assert "does not exist yet" in window.log.note.text()
    (save_dir / "a.log").write_text("one\ntwo\n", "utf-8")
    window.poll()
    assert window.log.text.toPlainText() == "one\ntwo"


def test_extra_parameters(window):
    window.settings.extra.setText("--disable-eventloop")
    assert window.settings.runs.text() == "Wreckfest2.exe --local-server --disable-eventloop"
    assert window.save_button.isEnabled()
    window.settings.extra.setText("--server")
    assert "set by the GUI" in window.changes.text()
    assert not window.save_button.isEnabled()


def test_play_now_and_jump(window, processes, save_dir, monkeypatch):
    commands = []
    monkeypatch.setattr(control, "send", lambda folder, text: commands.append(text))
    events = window.events
    track = Track("track10_1", "track10", "Crash Canyon", "Waypoint Race", "", "", "")
    events.set_game_data(None, [track], {})
    events.load(window.config, save_dir)
    assert events.jump_button.isHidden()
    processes.append((5, [SERVER]))
    window.poll()
    assert not events.jump_button.isHidden()
    events.table.selectRow(0)
    events.jump_button.click()
    wait_until(lambda: commands == ["eventloop select 0"])
    (venue,) = group(window, 2)
    events.tree.setCurrentItem(venue.child(0))
    assert events.jump_button.isHidden()
    events.play_button.click()
    wait_until(lambda: commands[1:] == ["level track10_1"])
    wait_until(lambda: "level track10_1" in window.statusBar().currentMessage())
    events.tree.setCurrentItem(group(window, 0)[1])  # a loop that is not in use
    assert events.jump_button.isHidden() and events.play_button.isHidden()


def test_play_now_needs_a_running_server(window, save_dir):
    track = Track("track10_1", "track10", "Crash Canyon", "Waypoint Race", "", "", "")
    window.events.set_game_data(None, [track], {})
    window.events.load(window.config, save_dir)
    window.events.tree.setCurrentItem(group(window, 2)[0].child(0))
    assert not window.events.play_button.isHidden()
    assert not window.events.play_button.isEnabled()


RACES = [("track01_1", "bangerrace"), ("track02_1", "bangerrace"), ("track03_1", "deathmatch")]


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
    names = ("Main Circuit", "Oval", "Derby Arena", "Waypoint Race")
    found = [
        Track(f"track0{n}_1", f"track0{n}", f"Venue {n}", name, "", "", "", (f"w{n}",))
        for n, name in enumerate(names, 1)
    ]
    window.events.set_game_data(save_dir, found, {"good.aist": "Good Cars"})
    window.events.load(window.config, save_dir)
    window.refresh()
    return window.events


def saved_loop(save_dir):
    return json.loads((save_dir / "default_loop.becl").read_text("utf-8"))["events"]


def test_edit_race(window, editing, save_dir):
    expected = saved_loop(save_dir)
    editing.table.selectRow(1)
    editor = editing.editor
    assert editor.title() == "Race 2"
    editor.numbers["laps"].setValue(9)
    editor.flags["disable tuning"].setChecked(True)
    editor.flags["disable upgrades"].setChecked(True)
    editor.combos["ai_set"].setCurrentIndex(editor.combos["ai_set"].findData("good.aist"))
    assert cells(window, 1)[4] == "9"
    assert editing.table.currentRow() == 1
    assert editing.loop_items["default_loop"].text(0) == "default_loop (in use) *"
    window.save_button.click()
    expected[1]["rules"][0].update({"laps": 9, "flags": "disable tuning | disable upgrades"})
    expected[1]["level"][0]["ai set path"] = "good.aist"
    assert saved_loop(save_dir) == expected
    assert not window.dirty


def test_change_track(editing):
    editing.table.selectRow(0)
    combo = editing.editor.track
    combo.setCurrentIndex(combo.findData("track04_1"))
    loop = editing.loop()
    assert [loop.get(0, field) for field in ("track", "mode", "weather")] == [
        "track04_1", "waypointrace", "w4"
    ]
    loop.set(1, "mode", "suiciderace")  # not the usual one, so it is kept
    editing.table.selectRow(1)
    combo.setCurrentIndex(combo.findData("track04_1"))
    assert loop.get(1, "mode") == "suiciderace"


def order(editing):
    return [event.track for event in editing.loop().rows()]


def test_reorder_duplicate_remove(window, editing, save_dir):
    editing.table.selectRow(0)
    assert not editing.edit_buttons["Move up"].isEnabled()
    editing.edit_buttons["Move down"].click()
    assert order(editing) == ["track02_1", "track01_1", "track03_1"]
    assert editing.table.currentRow() == 1 and editing.editor.title() == "Race 2"
    editing.edit_buttons["Duplicate"].click()
    assert order(editing) == ["track02_1", "track01_1", "track01_1", "track03_1"]
    editing.editor.numbers["laps"].setValue(7)
    assert [event.laps for event in editing.loop().rows()] == ["3", "3", "7", "3"]
    for _ in range(3):
        editing.table.selectRow(editing.table.rowCount() - 1)
        editing.edit_buttons["Remove"].click()
    assert order(editing) == ["track02_1"]
    window.save_button.click()
    assert [list(event) for event in saved_loop(save_dir)] == [["level", "rules", "bot count"]]


def test_remove_all_then_add(window, editing, save_dir):
    for _ in range(3):
        editing.edit_buttons["Remove"].click()
    assert editing.editor.isHidden()
    editing.tree.setCurrentItem(group(window, 2)[2].child(0))
    assert editing.add_button.text() == "Add to default_loop"
    editing.add_button.click()
    window.save_button.click()
    (event,) = saved_loop(save_dir)
    assert event["level"][0]["level id"] == "track03_1"
    assert event["level"][0]["game mode id"] == "deathmatch"
    assert event["rules"][0]["laps"] == 3


def test_rejected_ai_sets_can_be_cleared(editing):
    assert "3 of 3" in editing.ai_note.text()
    editing.ai_button.click()
    assert {editing.loop().get(index, "ai_set") for index in range(3)} == {""}
    assert editing.ai_note.isHidden()


def test_copy_loop(window, editing, save_dir, monkeypatch):
    errors = []
    names = iter([("../x", True), ("OTHER", True), ("mine", True)])
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: next(names))
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: errors.append(args[2]))
    for _ in range(3):
        editing.copy_button.click()
    assert len(errors) == 2
    assert editing.shown_loop == "mine"
    assert (save_dir / "mine.becl").read_bytes() == (save_dir / "default_loop.becl").read_bytes()
    assert not window.dirty


def test_revert_and_lock(window, editing, processes):
    editing.edit_buttons["Remove"].click()
    assert window.dirty
    window.revert_button.click()
    assert len(editing.loop().events) == 3 and not window.dirty
    processes.append((5, [SERVER]))
    window.poll()
    assert not editing.editor.isEnabled()
    assert not editing.edit_buttons["Remove"].isEnabled()


def test_bad_number_blocks_saving(window, editing):
    editing.loop().set(1, "laps", 501)
    window.refresh()
    assert "race 2: laps must be 1-500" in window.changes.text()
    assert not window.save_button.isEnabled()
