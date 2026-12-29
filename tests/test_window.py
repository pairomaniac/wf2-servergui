import copy
import json
import os
import re
import shutil
import sys
import threading
import time
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, QLocale, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QDesktopServices, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QWidget,
)

from wf2_servergui.core import (
    control,
    live,
    live_config,
    logfile,
    network,
    platform,
    players,
    presets,
    steam,
    steamcmd,
    update,
)
from wf2_servergui.core.cars import ALL, EXCEPT, ONLY
from wf2_servergui.core.cups import MAX_CUPS
from wf2_servergui.core.events import Event, create_loop
from wf2_servergui.core.generator import Plan
from wf2_servergui.core.settings import load_settings
from wf2_servergui.core.track_map import TrackMap
from wf2_servergui.core.tracks import ALL_CARS, BUILT_IN_AI_SETS, DERBIES, SINGLES, Track
from wf2_servergui.ui import events_tab, main_window, theme, tracks_page
from wf2_servergui.ui.backups_dialog import BackupsDialog
from wf2_servergui.ui.car_rules import CarsDialog
from wf2_servergui.ui.duration import DurationBox, duration_text, parse_duration
from wf2_servergui.ui.error_window import ErrorReporter
from wf2_servergui.ui.generator_dialog import GeneratorDialog, RulesDialog
from wf2_servergui.ui.main_window import MainWindow
from wf2_servergui.ui.players_dialog import PlayersDialog
from wf2_servergui.ui.points_dialog import PointsDialog
from wf2_servergui.ui.race_dialog import RaceDialog
from wf2_servergui.ui.race_table import LAYOUT, RULES, rules_text
from wf2_servergui.ui.section import Dropdown
from wf2_servergui.ui.server_tab import NARROW

FIXTURE = Path(__file__).parent / "fixtures/server_config.scnf"
DAMAGE = {"normal": "Normal", "wrecker": "Wrecker"}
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
    # Without an event loop it would stay, and every change of style would do them all.
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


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
    window.server.flags["cup auto rotate"].setChecked(False)
    net.update({"description": "New", "game port": 30200})
    game.update({"countdown time": 45500, "flags": "cup auto rotate"})
    window.save_button.click()
    assert stored(save_dir) == expected
    assert not window.dirty


def test_undone_edit_is_not_a_change(window):
    window.server.flags["cup auto rotate"].setChecked(False)
    assert window.dirty
    window.server.flags["cup auto rotate"].setChecked(True)
    assert not window.dirty


def test_a_tick_says_what_is_on(window):
    """Most of the server's flags switch something off."""
    server = window.server
    for flag, check in server.flags.items():
        window.config.game["flags"] = ""
        server.load(window.config)
        assert check.isChecked() == (flag != "leader enabled")
        check.click()
        assert window.config.game["flags"] == flag
        server.load(window.config)
        assert check.isChecked() == (flag == "leader enabled")


def test_narrow_server_and_roles_pages(window):
    window.resize(1100, 700)
    window.tabs.setCurrentWidget(window.server_page)
    QApplication.processEvents()
    top = lambda widget: widget.mapTo(window, QPoint(0, 0)).y()  # noqa: E731
    assert top(window.server.flag_panel) < top(window.server.voting)
    window.resize(720, 540)
    QApplication.processEvents()
    server = window.server
    if server.width() < NARROW * server.fontMetrics().horizontalAdvance("0"):
        assert top(server.flag_panel) > top(server.voting)
        assert server.flag_panel.width() == server.main_panel.width()
    else:  # narrow letters: there is room for both
        assert top(server.flag_panel) < top(server.voting)
    roles = window.roles
    window.tabs.setCurrentWidget(window.roles_page)
    QApplication.processEvents()
    assert top(roles.roles) < top(roles.bans)
    window.resize(1100, 700)
    QApplication.processEvents()
    assert abs(top(roles.roles) - top(roles.bans)) < 4


def test_remove_is_on_the_selected_row(window):
    roles = window.roles
    window.tabs.setCurrentWidget(window.roles_page)
    for number in range(3):
        roles.role_id.setText(str(ID + number))
        assert roles.role_add.text() == "Add"
        roles.role_add.click()
    assert roles.role_remove.isHidden()
    roles.roles.selectRow(1)
    QApplication.processEvents()
    middle = roles.role_remove.geometry().center()
    assert roles.roles.rowAt(middle.y()) == 1 and roles.role_add.text() == "Change"
    roles.role_remove.click()
    assert [entry["platform id"] for entry in roles.file.roles] == [ID, ID + 2]
    assert roles.role_remove.isHidden()


def test_revert(window):
    window.server.port.setValue(1)
    window.revert_button.click()
    assert window.server.port.value() == 30100
    assert not window.dirty


def test_problem_blocks_saving(window):
    window.server.description.setPlainText("x" * 512)
    assert not window.save_button.isEnabled()
    assert "description" in window.changes.text()


def test_running_server_locks_fields(window, processes):
    server = window.server
    processes.append((5, [SERVER]))
    window.poll()
    assert "Running" in window.state.text()
    for box in (server.port, server.log_file, server.voting):
        assert box.isReadOnly() and box.isEnabled()
    for box in (server.name, server.description, server.password, server.address,
                server.countdown):
        assert not box.isReadOnly()
    assert server.flags["leader enabled"].isEnabled()
    assert not server.flags["event loop disabled"].isEnabled()
    window.stopping_since = time.monotonic()  # it takes no commands then
    window.refresh()
    assert server.name.isReadOnly() and not server.flags["leader enabled"].isEnabled()
    processes.clear()
    window.poll()
    assert not server.port.isReadOnly() and not server.name.isReadOnly()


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


def shown(widget, tab):
    """Whether it shows when the tab does. isHidden() does not know about a hidden page."""
    return widget.isVisibleTo(tab)


def show_tracks(window, mode="", *rows):
    """Open the Tracks page with a race type chosen, and select rows."""
    events = window.events
    events.tree.setCurrentItem(events.find("group Tracks"))
    events.tracks_page.type_filter.setCurrentIndex(events.tracks_page.type_filter.findData(mode))
    events.page.table.clearSelection()
    for row in rows:
        events.page.table.selectRow(row)


def add_to(events, name):
    events.tracks_page.fill_add_menu()  # as when the button is pressed
    (action,) = [a for a in events.tracks_page.add_menu.actions() if a.text().split(" ")[0] == name]
    action.trigger()


def group_item(window, index):
    return window.events.tree.topLevelItem(index)


def cells(window, row):
    return [window.events.page.table.item(row, column).text() for column in range(5)]


def test_event_loops(window, save_dir):
    track = Track("track10_1", "track10", "Crash Canyon", "Waypoint Race", "", "", "")
    window.events.set_game_data(None, [track], {}, {}, {})
    window.events.load(window.config, save_dir)
    default, other = group(window, 0)
    assert default.text(0) == "default_loop (in use)"
    assert cells(window, 0) == ["1", "Crash Canyon", "", "", ""]
    assert window.events.page.table.item(0, 1).data(LAYOUT) == "Waypoint Race"
    assert window.events.loops_page.use_button.isHidden()
    assert not window.events.loops_page.badge.isHidden()
    window.events.tree.setCurrentItem(other)
    assert "cannot be read" in window.events.page.text.text()
    window.events.loops_page.use_button.click()
    assert other.text(0) == "other (in use)"
    window.save_button.click()
    assert stored(save_dir)["game server config"][0]["event loop name"] == "other"


def test_cups_and_tracks(window, save_dir):
    cup = {"cup name": "Test Cup", "cup description": "Text", "event loop": "default_loop.becl"}
    (save_dir / "server_cup_config.ccnl").write_text(json.dumps({"cups": [cup]}), "utf-8")
    tracks = [Track(f"track10_{n}", "track10", "Crash Canyon", f"L{n}", "", "", "") for n in "12"]
    window.events.set_game_data(None, tracks, {}, {}, {})
    window.events.load(window.config, save_dir)
    (item,) = group(window, 1)
    window.events.tree.setCurrentItem(item)
    assert window.events.page.title.text() == "Test Cup"
    assert window.events.cups_page.editor.lines["description"].text() == "Text"
    assert window.events.page.table.item(0, 1).data(LAYOUT) == "L1"
    assert not shown(window.events.loops_page.use_button, window.events)
    show_tracks(window, "", 1)
    assert window.events.page.table.rowCount() == 2
    assert window.events.tracks_page.shown_track == tracks[1]
    assert "Id: track10_2" in window.events.tracks_page.about.text()


def test_event_loop_is_locked_while_running(window, processes):
    window.events.tree.setCurrentItem(group(window, 0)[1])
    processes.append((5, [SERVER]))
    window.poll()
    assert not window.events.loops_page.use_button.isEnabled()


def test_settings(window, tmp_path):
    window.settings.edits["save_dir"].setText(str(tmp_path / "missing"))
    assert not window.save_button.isEnabled()
    (tmp_path / "empty").mkdir()
    window.settings.edits["save_dir"].setText(str(tmp_path / "empty"))
    window.save_button.click()
    assert load_settings().save_dir == str(tmp_path / "empty")
    assert "is missing" in window.notice.text()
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
    assert "server was not found" in window.notice.text()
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


def test_shutdown_is_sent_again_if_the_server_dropped_it(window, processes, errors, monkeypatch):
    answers = ["", "12:00:00.000: Bot added, player id: 3", "Requesting shutdown..."]
    commands = []

    def send(folder, text):
        commands.append(text)
        return answers[len(commands) - 1]

    monkeypatch.setattr(main_window, "STOP_AGAIN", 10)
    monkeypatch.setattr(control, "send", send)
    processes.append((5, [SERVER]))
    window.poll()
    window.stop_button.click()
    wait_until(lambda: len(commands) == 3)
    for _ in range(10):  # not after the server has taken it
        QApplication.processEvents()
        time.sleep(0.01)
    assert commands == ["shutdown"] * 3
    assert not errors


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


def test_start_button_is_as_wide_when_disabled(window):
    """It kept the narrower width of its disabled state, which cut the text."""
    theme.apply(QApplication.instance(), False)
    button = window.start_button
    widths = set()
    for enabled in (False, True):
        button.setEnabled(enabled)
        button.ensurePolished()
        button.setText(button.text() + ".")  # the width is worked out again
        button.setText("Start server")
        widths.add(button.sizeHint().width())
    assert len(widths) == 1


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


def test_console_answers(window, processes, save_dir, monkeypatch):
    answer = "12:00:01.123: Bot added\n - vip\n - admin"
    monkeypatch.setattr(control, "send", lambda folder, text: answer)
    processes.append((5, [SERVER]))
    window.poll()
    window.log.line.setText("roles")
    window.log.button.click()
    wait_until(lambda: "- admin" in window.log.text.toPlainText())
    window.poll()  # without a log file the answer stays
    assert window.log.text.toPlainText() == f"> roles\n{answer}"
    (save_dir / "a.log").write_text("", "utf-8")
    window.log.set_file(save_dir / "a.log")
    window.log.show_answer("roles", answer)
    window.log.show_answer("password secret", "Password is set.")
    assert window.log.text.toPlainText() == (
        "> roles\n - vip\n - admin\n> password •••••\nPassword is set."
    )


START = "20:13:09.874: --- Server log started ---\n"


def log_errors(save_dir, count):
    lines = [f"20:13:09.874: Server Error: Problem {n}\n" for n in range(1, count + 1)]
    with (save_dir / "a.log").open("a", encoding="utf-8") as file:
        file.write(START + "".join(lines) + "20:13:09.875: Server Started\n")


@pytest.fixture
def logging(window, save_dir):
    data = stored(save_dir)
    data["net server config"][0]["log file name"] = "a.log"
    (save_dir / FIXTURE.name).write_text(json.dumps(data), "utf-8")
    log_errors(save_dir, 2)
    window.reload()
    return window


def test_errors_from_the_log(logging, processes, save_dir):
    window = logging
    window.poll()
    assert "Problem" not in window.notice.text()  # of a start that this window did not see
    log_errors(save_dir, 5)
    processes.append((5, [SERVER]))
    window.poll()
    assert "Problem 1, and 4 more in the Log tab" in window.notice.text()
    processes.clear()
    window.poll()
    assert "Problem 1" in window.notice.text()
    window.server.port.setValue(30200)
    window.save_button.click()
    assert "Problem" not in window.notice.text()


def test_failed_start_shows_the_errors(logging, save_dir, monkeypatch):
    class Process:
        def poll(self):
            log_errors(save_dir, 1)
            return 3

    errors = []
    monkeypatch.setattr(logging, "show_error", lambda title, text: errors.append(text))
    monkeypatch.setattr(control, "start", lambda settings: Process())
    logging.start_server()
    logging.poll()
    assert errors and "code 3" in errors[0]


def set_build(library, build):
    manifest = library / f"steamapps/appmanifest_{steam.SERVER_APP}.acf"
    manifest.write_text(manifest.read_text("utf-8") + f'\n"buildid"\t\t"{build}"\n', "utf-8")


def test_untested_build_warns(window, library, save_dir):
    set_build(library, "5")
    window.reload()
    assert "app was tested" not in window.news.text()
    window.server.countdown.setValue(900)
    assert window.server.countdown.value() == 900
    assert "this is 5" in window.news.text() and "countdown time" in window.news.text()
    window.save_button.click()
    assert stored(save_dir)["game server config"][0]["countdown time"] == 900000
    window.server.name.setText("")
    window.server.write("net", "log file name", "a/b")
    assert not window.save_button.isEnabled()  # wrong for any build


def test_untested_build_may_have_other_roles(window, library, save_dir):
    entry = {"platform id": ID, "role": "boss"}
    path = save_dir / "server_privilege.sprv"
    path.write_text(json.dumps({"roles": [entry], "bans": []}), "utf-8")
    window.reload()
    assert "will not start: role boss" in window.notice.text()
    set_build(library, "5")
    window.reload()
    assert "will not start" not in window.notice.text() and "role boss" in window.news.text()
    window.roles.ban_id.setText(str(ID))
    window.roles.ban_add.click()
    window.save_button.click()
    assert json.loads(path.read_text("utf-8"))["roles"][0]["role"] == "boss"


def test_extra_parameters(window):
    window.settings.extra.setText("--disable-eventloop")
    assert window.settings.runs.text() == "Wreckfest2.exe --local-server --disable-eventloop"
    assert window.save_button.isEnabled()
    window.settings.extra.setText("--server")
    assert "set by the app" in window.changes.text()
    assert not window.save_button.isEnabled()


def test_play_now_and_jump(window, processes, save_dir, monkeypatch):
    commands = []
    monkeypatch.setattr(control, "send", lambda folder, text: commands.append(text))
    events = window.events  # no answer, as from a console that is visible
    track = Track("track10_1", "track10", "Crash Canyon", "Waypoint Race", "", "", "")
    events.set_game_data(None, [track], {}, {}, {})
    events.load(window.config, save_dir)
    assert events.loops_page.jump_button.isHidden()
    processes.append((5, [SERVER]))
    window.poll()
    assert events.loops_page.jump_button.isEnabled()
    events.page.table.selectRow(0)
    events.loops_page.jump_button.click()
    wait_until(lambda: commands == ["cup", "eventloop select 0"])
    wait_until(lambda: not window.changing)
    show_tracks(window, "", 0)
    assert events.page is events.tracks_page
    events.tracks_page.play_button.click()
    wait_until(lambda: commands[2:] == ["level track10_1"])
    wait_until(lambda: not window.changing)
    assert "own window" in window.changes.text()
    events.tree.setCurrentItem(group(window, 0)[1])  # a loop that is not in use
    assert events.loops_page.jump_button.isHidden()
    assert not shown(events.tracks_page.play_button, events)


def test_play_now_needs_a_running_server(window, save_dir):
    track = Track("track10_1", "track10", "Crash Canyon", "Waypoint Race", "", "", "")
    window.events.set_game_data(None, [track], {}, {}, {})
    window.events.load(window.config, save_dir)
    show_tracks(window, "", 0)
    assert window.events.tracks_page.play_button.isHidden()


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


def saved_loop(save_dir):
    return json.loads((save_dir / "default_loop.becl").read_text("utf-8"))["events"]


def test_edit_race(window, editing, save_dir):
    expected = saved_loop(save_dir)
    editing.page.table.selectRow(1)
    editor = editing.loops_page.editor
    assert editor.heading.text() == "Race 2"
    editor.numbers["laps"].setValue(9)
    editor.flags["disable tuning"].setChecked(False)
    editor.flags["disable upgrades"].setChecked(False)
    editor.car_set.setCurrentIndex(editor.car_set.findData("good.aist"))
    assert cells(window, 1)[3] == "9"
    assert window.events.page.table.item(1, 1).data(RULES) == "No upgrades, No tuning"
    assert editing.page.table.currentRow() == 1
    assert editing.loop_items["default_loop"].text(0) == "default_loop (in use) *"
    window.save_button.click()
    expected[1]["rules"][0].update({"laps": 9, "flags": "disable tuning | disable upgrades"})
    expected[1]["level"][0]["ai set path"] = "good.aist"
    assert saved_loop(save_dir) == expected
    assert not window.dirty


def test_change_track(editing):
    editing.page.table.selectRow(0)
    combo = editing.loops_page.editor.venue  # each has one layout here
    combo.setCurrentIndex(combo.findData("track04"))
    loop = editing.loops_page.loop()
    assert [loop.get(0, field) for field in ("track", "mode", "weather")] == [
        "track04_1", "waypointrace", ""
    ]
    types = editing.loops_page.editor.mode
    assert [types.itemData(row) for row in range(types.count())] == ["waypointrace"]
    editing.page.table.selectRow(1)
    types.setCurrentIndex(types.findData("gauntlet"))
    combo.setCurrentIndex(combo.findData("track01"))
    assert loop.get(1, "mode") == "gauntlet"  # not the usual one, so it is kept if possible
    combo.setCurrentIndex(combo.findData("track03"))
    assert loop.get(1, "mode") == "deathmatch"


def test_runners_only_in_chase(editing):
    editing.page.table.selectRow(1)
    loop, runners = editing.loops_page.loop(), editing.loops_page.editor.numbers["runners"]
    types = editing.loops_page.editor.mode
    types.setCurrentIndex(types.findData("bangerrace"))
    assert editing.loops_page.editor.runners.isHidden()
    types.setCurrentIndex(types.findData("gauntlet"))
    assert not editing.loops_page.editor.runners.isHidden() and runners.text() == "Auto"
    runners.setValue(25)
    assert loop.get(1, "runners") == 25 and runners.text() == "25 %"
    editing.loops_page.editor.apply_to_all(("runners",))
    assert loop.get(0, "runners") == 25
    loop.set(1, "runners", -5)
    editing.loops_page.editor.load(loop, 1)
    assert runners.value() == -5 and "Auto" not in runners.text()
    assert any("team split (%)" in problem for problem in loop.outside_limits())


def test_the_settings_keep_their_width(window, editing):
    """Whatever the race type and its name."""
    window.tabs.setCurrentWidget(editing)
    page, found = editing.loops_page, set()
    page.table.selectRow(1)
    for name in ("bangerrace", "gauntlet", "a very long race type of a later server build"):
        page.loop().set(1, "mode", name)
        page.editor.load(page.loop(), 1)
        for _ in range(5):
            QApplication.processEvents()
        found.add((page.side.width(), page.editor.numbers["laps"].mapTo(window, QPoint()).y()))
    assert len(found) == 1


def test_race_type_of_another_track_is_kept(editing):
    editing.loops_page.loop().set(0, "mode", "deathmatch")
    editing.page.table.selectRow(1)
    editing.page.table.selectRow(0)
    types = editing.loops_page.editor.mode
    assert types.currentData() == "deathmatch"
    assert types.currentText() == "Deathmatch (not here)"
    assert editing.loops_page.loop().get(0, "mode") == "deathmatch"


def test_new_race_type_of_a_track_is_offered(editing):
    editor = editing.loops_page.editor
    track = editor.tracks["track01_1"]
    editor.tracks["track01_1"] = replace(track, modes=("bangerrace", "newrace"))
    editor.load(editing.loops_page.loop(), 0)
    names = [editor.mode.itemText(row) for row in range(editor.mode.count())]
    assert names == ["Banger Racing", "newrace (unknown)"]


def press(view, key):
    """Alt and an arrow, in the list."""
    window = view.window()
    window.tabs.setCurrentWidget(window.events)
    window.activateWindow()
    view.setFocus()
    QApplication.processEvents()
    QTest.keyClick(view, key, Qt.KeyboardModifier.AltModifier)
    QApplication.processEvents()


def drag(view, start, end):
    """With the left button, in small steps as a hand does it."""
    port = view.viewport()
    QTest.mousePress(port, Qt.MouseButton.LeftButton, pos=start)
    for part in range(1, 11):
        QTest.mouseMove(port, start + (end - start) * part / 10)
    QTest.mouseRelease(port, Qt.MouseButton.LeftButton, pos=end)
    QApplication.processEvents()


def order(editing):
    return [event.track for event in editing.loops_page.loop().rows()]


def test_reorder_duplicate_remove(window, editing, save_dir):
    editing.page.table.selectRow(0)
    press(editing.page.table, Qt.Key.Key_Up)  # there is no place above
    assert order(editing) == ["track01_1", "track02_1", "track03_1"] and not window.dirty
    press(editing.page.table, Qt.Key.Key_Down)
    assert order(editing) == ["track02_1", "track01_1", "track03_1"]
    assert editing.page.table.currentRow() == 1
    assert editing.loops_page.editor.heading.text() == "Race 2"
    editing.loops_page.editor.duplicate_button.click()
    assert order(editing) == ["track02_1", "track01_1", "track01_1", "track03_1"]
    editing.loops_page.editor.numbers["laps"].setValue(7)
    assert [event.laps for event in editing.loops_page.loop().rows()] == ["3", "3", "7", "3"]
    for _ in range(3):
        editing.page.table.selectRow(editing.page.table.rowCount() - 1)
        editing.loops_page.editor.remove_button.click()
    assert order(editing) == ["track02_1"]
    window.save_button.click()
    assert [list(event) for event in saved_loop(save_dir)] == [["level", "rules", "bot count"]]


def test_drag_a_race(window, editing, processes):
    window.tabs.setCurrentWidget(editing)
    QApplication.processEvents()
    table = editing.page.table
    middle = lambda row: table.visualRect(table.model().index(row, 1)).center()  # noqa: E731
    below = QPoint(0, 5)
    drag(table, middle(0), middle(0) + QPoint(3, 1))  # only a click
    drag(table, middle(0), middle(0) + below)  # back in its own place
    assert not window.dirty
    drag(table, middle(0), middle(2) + below)
    assert order(editing) == ["track02_1", "track03_1", "track01_1"]
    assert table.currentRow() == 2 and editing.loops_page.editor.heading.text() == "Race 3"
    drag(table, middle(2), middle(1) - below)
    assert order(editing) == ["track02_1", "track01_1", "track03_1"]
    assert editing.loops_page.reorder.line.isHidden()
    window.revert_button.click()
    window.starting_since = time.monotonic()
    window.refresh()
    drag(table, middle(0), middle(2) + below)
    press(table, Qt.Key.Key_Down)
    assert order(editing) == ["track01_1", "track02_1", "track03_1"]


def test_focus_stays_after_a_move_or_a_change(window, editing):
    table, editor = editing.page.table, editing.loops_page.editor
    press(table, Qt.Key.Key_Down)
    QTest.keyClick(table, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
    assert order(editing) == ["track02_1", "track03_1", "track01_1"] and table.hasFocus()
    laps = editor.numbers["laps"]
    laps.setFocus()
    laps.stepUp()
    QApplication.processEvents()
    assert laps.isAncestorOf(QApplication.focusWidget()) or laps.hasFocus()


def test_small_window(window, editing, cups):
    window.tabs.setCurrentWidget(editing)
    page = editing.loops_page
    editing.tree.setCurrentItem(editing.loop_items["default_loop"])
    window.resize(720, 540)
    QApplication.processEvents()
    assert (window.width(), window.height()) == (720, 540)
    assert editing.tree.isHidden() and page.title.isHidden() and page.chooser.isVisible()
    assert page.table.isVisible() and not page.editor.isVisible()
    cell = page.table.visualRect(page.table.model().index(1, 1)).center()
    QTest.mouseClick(page.table.viewport(), Qt.MouseButton.LeftButton, pos=cell)
    assert page.editor.isVisible() and not page.list_part.isVisible()
    assert page.position.text() == "2 of 3"
    page.next_button.click()
    assert page.editor.heading.text() == "Race 3" and not page.next_button.isEnabled()
    page.editor.numbers["laps"].setValue(9)
    page.editor.duplicate_button.click()
    assert page.editor.isVisible() and page.position.text() == "4 of 4"
    page.back_button.click()
    assert page.table.isVisible() and page.table.hasFocus() and not page.editor.isVisible()

    editing.fill_entries_menu()
    texts = {action.text().strip(): action for action in editing.entries_menu.actions()}
    new = ["New event loop…", "Generate an event loop…", "New cup", "Import…"]
    assert list(texts)[-4:] == new
    texts["Two"].trigger()
    page = editing.cups_page
    assert page.shown_cup == 1 and page.chooser.text() == "Two"
    assert page.list_part.isVisible()
    page.settings_button.click()
    assert page.editor.isVisible() and not page.list_part.isVisible()
    page.back_button.click()
    for _ in range(3):  # each time that it opens
        editing.entries_menu.aboutToShow.emit()
        texts = {action.text().strip(): action for action in editing.entries_menu.actions()}
        assert list(texts)[-4:] == new
    texts["Tracks"].trigger()
    assert editing.tracks_page.isVisible() and window.width() == 720

    window.resize(1080, 760)
    QApplication.processEvents()
    editing.tree.setCurrentItem(editing.cup_group.child(0))
    assert editing.tree.isVisible() and page.list_part.isVisible() and page.editor.isVisible()
    assert page.settings_button.isHidden() and page.title.isVisible()


def answer_generator(monkeypatch, fill_in, accept=True):
    """Fill the window in instead of showing it. Returns the dialogs."""
    opened = []

    def answer(dialog):
        opened.append(dialog)
        fill_in(dialog)
        return accept and dialog.generate_button.isEnabled()

    monkeypatch.setattr(GeneratorDialog, "exec", answer)
    return opened


def test_generate_a_new_event_loop(window, editing, save_dir, monkeypatch):
    def fill_in(dialog):
        assert not dialog.generate_button.isEnabled()
        dialog.counts["bangerrace"].setValue(4)
        dialog.counts["derby"].setValue(1)
        dialog.derbies["deathmatch"].click()
        dialog.derbies["lastmanstanding"].click()
        dialog.name.setText("default_loop")
        assert "exists" in dialog.problem.text() and not dialog.generate_button.isEnabled()
        dialog.name.setText("mix")
        dialog.numbers["bots"].setValue(3)
        assert dialog.generate_button.text() == "Generate 5 races"

    tracks = editing.tracks
    answer_generator(monkeypatch, fill_in)
    editing.generate_action.trigger()
    page = editing.loops_page
    assert page.shown_loop == "mix" and window.dirty and not (save_dir / "mix.becl").exists()
    assert editing.loop_items["mix"].text(0) == "mix *"
    modes = [event.mode for event in page.loop().rows()]
    assert modes == ["bangerrace"] * 2 + ["demolitionderby"] + ["bangerrace"] * 2
    assert {event.bots for event in page.loop().rows()} == {"3"}
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("mix", True))
    errors = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *text: errors.append(text[-1]))
    editing.create(None)  # the unsaved one has the name already
    assert errors == ["mix exists already."] and not (save_dir / "mix.becl").exists()
    page.use_button.click()
    window.save_button.click()
    saved = json.loads((save_dir / "mix.becl").read_text())["events"]
    assert len(saved) == 5 and not window.dirty
    assert stored(save_dir)["game server config"][0]["event loop name"] == "mix"

    editing.tracks = tracks  # there is no server to read them from again
    window.refresh()
    opened = answer_generator(monkeypatch, lambda dialog: dialog.counts["gauntlet"].setValue(2))
    page.generate_button.click()
    assert opened[0].counts["bangerrace"].value() == 4 and opened[0].plan.replace
    assert len(page.loop().items) == 7 and window.dirty
    window.revert_button.click()
    assert len(editing.open("mix").items) == 5


def test_generated_loop_is_gone_after_revert(window, editing, monkeypatch):
    def fill_in(dialog):
        dialog.counts["bangerrace"].setValue(2)
        dialog.name.setText("mix")

    answer_generator(monkeypatch, fill_in)
    editing.generate()
    window.revert_button.click()
    assert "mix" not in editing.loop_items and "mix" not in editing.plans and not window.dirty


def test_generate_into_an_open_event_loop(window, editing, monkeypatch):
    tracks = editing.tracks
    opened = answer_generator(monkeypatch, lambda dialog: dialog.counts["gauntlet"].setValue(2))
    editing.loops_page.generate_button.click()
    assert opened[0].target() == "default_loop" and opened[0].name_field.isHidden()
    old = ["track01_1", "track02_1", "track03_1"]
    assert order(editing)[:3] == old and len(order(editing)) == 5
    assert editing.page.table.currentRow() == 3
    window.revert_button.click()
    editing.tracks = tracks
    window.refresh()

    def replace_all(dialog):
        dialog.counts["gauntlet"].setValue(2)
        dialog.how.setCurrentIndex(1)

    answer_generator(monkeypatch, replace_all)
    editing.loops_page.generate_button.click()
    assert sorted(order(editing)) == ["track01_1", "track02_1"]
    window.revert_button.click()
    editing.tracks = tracks
    window.refresh()
    answer_generator(monkeypatch, replace_all, accept=False)
    editing.loops_page.generate_button.click()
    assert order(editing) == old and not window.dirty


def test_changes_while_the_generator_is_open(window, editing, save_dir, processes, monkeypatch):
    errors = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *text: errors.append(text[-1]))
    tracks = editing.tracks

    def generate(meanwhile, target=""):
        editing.tracks = tracks

        def fill_in(dialog):
            dialog.counts["bangerrace"].setValue(2)
            dialog.name.setText("mix")
            meanwhile()

        answer_generator(monkeypatch, fill_in)
        editing.generate(target)

    generate(window.reload)  # its list of tracks stays
    assert len(editing.loops["mix"].items) == 2
    window.revert_button.click()

    generate(lambda: (save_dir / "mix.becl").write_text('{"events": []}'))
    assert errors.pop() == "mix exists already." and not window.dirty
    (save_dir / "mix.becl").unlink()
    window.reload()

    def start():
        window.starting_since = time.monotonic()
        window.refresh()

    generate(start)
    assert "is starting" in errors.pop() and not window.dirty
    window.starting_since = None
    window.refresh()

    def delete():
        (save_dir / "default_loop.becl").unlink()
        window.poll()

    generate(delete, "default_loop")
    assert "default_loop.becl" in errors.pop() and not window.dirty


def test_generator_tracks(window, editing, monkeypatch):
    dialog = GeneratorDialog(editing, Plan())
    table = dialog.table
    assert table.item(0, 3).text() == "3" and table.item(2, 3).text() == "–"  # a derby
    dialog.name.setText("mix")
    dialog.counts["waypointrace"].setValue(1)
    assert dialog.generate_button.isEnabled()
    dialog.search.setText("way venue")
    assert [row for row in range(4) if not table.isRowHidden(row)] == [3]
    dialog.untick_button.click()
    assert dialog.plan.unticked == {"track04_1"} and dialog.ticked.text() == "1 not ticked"
    assert dialog.problem.text() == "No ticked track allows Waypoint Race."
    assert dialog.counts["waypointrace"].property("bad")
    assert not dialog.generate_button.isEnabled()
    table.item(3, 0).setCheckState(Qt.CheckState.Checked)
    assert not dialog.counts["waypointrace"].property("bad")
    assert "No ticked" not in dialog.problem.text() and dialog.generate_button.isEnabled()
    dialog.search.clear()
    table.item(0, 3).setData(Qt.ItemDataRole.EditRole, 12)
    assert dialog.plan.laps["track01_1"] == 12

    def own(rules):
        assert rules.editor.numbers["bots"].value() == 8
        rules.editor.numbers["bots"].setValue(4)
        rules.editor.flags["disable tuning"].setChecked(False)
        return True

    monkeypatch.setattr(RulesDialog, "exec", own)
    table.selectRow(1)
    dialog.edit_button.click()
    assert dialog.plan.own == {"track02_1": {"bots": 4, "flags": "disable tuning"}}
    assert table.item(1, 4).text() == "Bots 4, No tuning"
    dialog.numbers["bots"].setValue(4)  # now the same as the others
    assert table.item(1, 4).text() == "No tuning"

    def common(rules):
        rules.editor.flags["disable upgrades"].setChecked(False)
        return True

    monkeypatch.setattr(RulesDialog, "exec", common)
    dialog.rules.click()
    assert dialog.rules.text() == "No upgrades…"


def test_generator_derbies_and_order(window, editing):
    dialog = GeneratorDialog(editing, Plan())
    dialog.name.setText("mix")
    dialog.show()
    QApplication.processEvents()
    fields = (*dialog.counts.values(), dialog.order)
    places = {box: box.mapTo(dialog, QPoint(0, 0)) for box in fields}
    assert not any(check.isEnabled() for check in dialog.derbies.values())
    dialog.counts["derby"].setValue(4)
    assert dialog.generate_button.isEnabled()
    for check in dialog.derbies.values():
        check.click()
    assert "type of derby" in dialog.problem.text() and not dialog.generate_button.isEnabled()
    QApplication.processEvents()
    assert all(box.mapTo(dialog, QPoint(0, 0)) == place for box, place in places.items())
    dialog.derbies["deathmatch"].click()
    assert dialog.plan.derbies == {"deathmatch"} and dialog.generate_button.isEnabled()
    dialog.untick_button.click()
    assert dialog.problem.text() == "No ticked track allows Derby."
    dialog.order.setCurrentIndex(dialog.order.findData("types"))
    assert dialog.plan.order == "types"


def test_generate_from_the_heading(window, editing, monkeypatch):
    editing.tree.setCurrentItem(editing.loop_group)
    opened = answer_generator(monkeypatch, lambda _: None, accept=False)
    editing.loops_page.generate_button.click()
    assert opened[0].plan.target == ""


def test_generator_follows_the_theme(window, editing, styled):
    app = QApplication.instance()
    dialog = GeneratorDialog(editing, Plan(unticked={"track02_1"}))
    for dark, colors in ((True, theme.DARK), (False, theme.LIGHT)):
        theme.apply(app, dark)
        QApplication.processEvents()
        shown = [dialog.table.item(row, 0).foreground().color().name() for row in (0, 1)]
        assert shown == [colors["text"], colors["disabled"]]


@pytest.mark.parametrize("running", [False, True])
def test_selecting_with_the_mouse_held(window, editing, processes, running):
    """From the empty area, or while nothing can be moved, the selection follows the mouse."""
    window.tabs.setCurrentWidget(editing)
    QApplication.processEvents()
    if running:
        processes.append((5, [SERVER]))
        window.poll()
    page = editing.loops_page
    port = page.table.viewport()
    page.table.selectRow(1)
    for row in (0, 2):
        cell = page.table.visualRect(page.table.model().index(row, 1)).center()
        drag(page.table, QPoint(100, port.height() - 5), cell)
        rows = page.selected_races()
        assert rows and page.selected_race() == page.editor.index == rows[0]
        assert page.position.text() == f"{rows[0] + 1} of 3"


def test_escape_ends_a_drag(window, editing):
    window.tabs.setCurrentWidget(editing)
    QApplication.processEvents()
    table = editing.page.table
    rects = [table.visualRect(table.model().index(row, 1)) for row in (0, 2)]
    QTest.mousePress(table.viewport(), Qt.MouseButton.LeftButton, pos=rects[0].center())
    QTest.mouseMove(table.viewport(), rects[1].center())
    assert not editing.loops_page.reorder.line.isHidden()
    QTest.keyClick(table, Qt.Key.Key_Escape)
    assert editing.loops_page.reorder.line.isHidden()
    QTest.mouseRelease(table.viewport(), Qt.MouseButton.LeftButton, pos=rects[1].center())
    QApplication.processEvents()
    assert not window.dirty


def test_shuffle(window, editing, monkeypatch):
    monkeypatch.setattr("random.shuffle", lambda items: items.reverse())
    before = copy.deepcopy(editing.loops_page.loop().items)
    editing.loops_page.shuffle_button.click()
    assert order(editing) == ["track03_1", "track02_1", "track01_1"] and window.dirty
    before[0].pop("bbmeta")
    assert editing.loops_page.loop().items == before[::-1]


@pytest.mark.parametrize(
    "flags, cars, text",
    [
        ("", ("all", set()), ""),
        ("disable tuning | disable car resets", ("all", set()), "No tuning, No car resets"),
        ("disable class c | disable class d", ("all", set()), "Classes A B"),
        (" | ".join(f"disable class {n}" for n in "abcd"), ("all", set()), ""),  # ignored
        ("", ("except", {"bus"}), "No Bus"),
        ("", ("except", {"bus", "car01"}), "2 cars banned"),
        ("", ("only", {"car07"}), "Only car07"),
        ("disable special vehicles | new flag", None,
         "Own car rules, disable special vehicles, new flag"),
    ],
)
def test_rules_under_a_race(flags, cars, text):
    assert rules_text(Event("t", "", "", "", "", flags, cars), {"bus": "Bus"}) == text


def test_other_flags_of_a_race_are_shown_and_kept(editing):
    loop, editor = editing.loops_page.loop(), editing.loops_page.editor
    assert editor.flag_note.isHidden()
    loop.set(1, "flags", "disable special vehicles | new flag")
    editing.page.table.selectRow(1)
    assert "disable special vehicles, new flag" in editor.flag_note.text()
    editor.flags["disable tuning"].setChecked(False)
    assert loop.get(1, "flags") == "disable special vehicles | new flag | disable tuning"


def test_remove_all_then_add(window, editing, save_dir):
    for _ in range(3):
        editing.loops_page.editor.remove_button.click()
    assert editing.loops_page.side.isHidden()
    show_tracks(window, "", 2)
    assert editing.tracks_page.add_button.text() == "Add to"
    add_to(editing, "default_loop")
    window.save_button.click()
    (event,) = saved_loop(save_dir)
    assert event["level"][0]["level id"] == "track03_1"
    assert event["level"][0]["game mode id"] == "deathmatch"
    assert event["rules"][0]["laps"] == 3


def test_unknown_ai_sets_can_be_updated(editing):
    editing.loops_page.loop().set(1, "ai_set", "career/ai-class-b.aist")
    assert "3 of 3" in editing.loops_page.ai_note.text()
    editing.loops_page.ai_button.click()
    assert [editing.loops_page.loop().get(index, "ai_set") for index in range(3)] == [
        ALL_CARS, "runtime/career/ai-class-b.aist", ALL_CARS
    ]
    assert editing.loops_page.ai_note.isHidden()


def test_add_all_layouts_of_a_race_type(window, editing, save_dir):
    types = editing.tracks_page.type_filter
    assert [types.itemText(index) for index in range(types.count())] == [
        "All race types", "Banger Racing", "Deathmatch", "Demolition Derby", "Chase",
        "Last Man Standing", "Waypoint Race",
    ]
    before = [event.track for event in editing.open("default_loop").rows()]
    show_tracks(window, "gauntlet")
    assert [editing.page.table.item(row, 1).data(LAYOUT) for row in (0, 1)] == ["Main", "Oval"]
    assert editing.tracks_page.add_button.text() == "Add all to"
    add_to(editing, "default_loop")
    rows = editing.loops["default_loop"].rows()
    assert [event.track for event in rows] == [*before, "track01_1", "track02_1"]
    assert [event.mode for event in rows[-2:]] == ["gauntlet", "gauntlet"]
    assert editing.page is editing.tracks_page and types.currentData() == "gauntlet"  # to add more
    window.save_button.click()
    assert len(saved_loop(save_dir)) == len(rows) and not window.dirty


def test_add_selected_layouts_of_a_race_type(window, editing):
    show_tracks(window, "gauntlet")
    page = editing.tracks_page
    page.table.selectAll()
    assert page.add_button.text() == "Add 2 to" and page.heading.text() == "2 tracks selected"
    editing.page.table.selectRow(1)
    assert page.add_button.text() == "Add to" and "Id: track02_1" in page.about.text()
    assert editing.page.table.isColumnHidden(4)
    add_to(editing, "default_loop")
    assert editing.loops["default_loop"].rows()[-1].track == "track02_1"
    editing.tree.setCurrentItem(editing.loop_items["default_loop"])
    assert not editing.page.table.isColumnHidden(4)
    show_tracks(window)
    assert cells(window, 0)[2] == "Banger Racing, Chase"
    assert not editing.page.table.isColumnHidden(2)


def test_names_can_be_updated_from_the_notice(window, editing, processes, save_dir):
    assert window.names_button.isHidden()
    editing.tree.setCurrentItem(editing.loop_items["other"])
    window.start_errors = ["Invalid AI set path 'old.aist' for race 1: track01_1"]
    processes.append((5, [SERVER]))
    window.check_server()
    window.refresh()
    assert not window.names_button.isHidden() and window.names_button.isEnabled()
    processes.clear()
    window.check_server()
    window.refresh()
    window.names_button.click()
    assert window.tabs.currentWidget() is editing
    assert editing.loops_page.shown_loop == "default_loop"
    assert window.names_button.isHidden() and window.save_button.isEnabled()
    window.save_button.click()
    assert saved_loop(save_dir)[0]["level"][0]["ai set path"] == ALL_CARS
    assert "reported" not in window.notice.text()


def test_copy_loop(window, editing, save_dir, monkeypatch):
    errors = []
    names = iter([("../x", True), ("OTHER", True), ("mine", True)])
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: next(names))
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: errors.append(args[2]))
    for _ in range(3):
        editing.loops_page.copy_action.trigger()
    assert len(errors) == 2
    assert editing.loops_page.shown_loop == "mine"
    assert (save_dir / "mine.becl").read_bytes() == (save_dir / "default_loop.becl").read_bytes()
    assert not window.dirty


def backups(save_dir, name):
    return list(save_dir.glob(f"backups/{name}.*.bak"))


def test_new_and_deleted_loop(window, editing, save_dir, monkeypatch):
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("mine", True))
    button = QMessageBox.StandardButton
    answers = [button.Cancel, button.Yes]
    monkeypatch.setattr(QMessageBox, "question", lambda *_: answers.pop(0))
    editing.tree.setCurrentItem(group_item(window, 0))
    editing.new_loop_action.trigger()
    assert editing.loops_page.shown_loop == "mine" and editing.loops_page.loop().items == []
    show_tracks(window, "", 2)
    add_to(editing, "mine")
    window.save_button.click()
    data = json.loads((save_dir / "mine.becl").read_text("utf-8"))
    assert data["events"][0]["level"][0]["game mode id"] == "deathmatch"
    editing.tree.setCurrentItem(editing.loop_items["mine"])
    editing.loops_page.use_button.click()
    assert not editing.loops_page.delete_action.isEnabled()  # in use
    window.revert_button.click()
    editing.tree.setCurrentItem(editing.loop_items["mine"])
    editing.loops_page.delete_action.trigger()
    assert (save_dir / "mine.becl").exists()
    editing.loops_page.delete_action.trigger()
    assert not (save_dir / "mine.becl").exists() and "mine" not in editing.loop_items
    assert len(backups(save_dir, "mine.becl")) == 2  # one from saving
    assert not window.dirty


def test_missing_files(window, cups, save_dir):
    (save_dir / "default_loop.becl").unlink()
    window.poll()
    cups.tree.setCurrentItem(group(window, 1)[0])
    assert "default_loop.becl is missing" in cups.page.text.text()
    (save_dir / "server_cup_config.ccnl").unlink()
    window.poll()
    assert cups.cup_group.childCount() == 0
    (save_dir / FIXTURE.name).unlink()
    window.poll()
    assert "is missing" in window.notice.text() and window.start_button.isEnabled()
    assert not window.tabs.isTabEnabled(0)


def test_reset_to_the_servers_own(window, cups, save_dir, monkeypatch, processes):
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Yes)
    cups.tree.setCurrentItem(cups.loop_items["other"])
    assert not cups.loops_page.delete_action.isEnabled()  # a cup uses it
    cups.tree.setCurrentItem(cups.loop_items["default_loop"])
    assert not cups.loops_page.delete_action.isEnabled()
    cups.tree.setCurrentItem(cups.cup_group)
    cups.cups_page.reset_action.trigger()
    assert cups.cups.items == [] and cups.cup_group.childCount() == 0
    assert not cups.cups_page.reset_action.isVisible() and "its own cups" in cups.page.text.text()
    assert len(backups(save_dir, "server_cup_config.ccnl")) == 1
    cups.tree.setCurrentItem(cups.loop_items["default_loop"])
    assert cups.loops_page.delete_action.text() == "Reset…"
    cups.loops_page.delete_action.trigger()
    assert "when it starts" in cups.page.text.text()
    assert not (save_dir / "default_loop.becl").exists()
    assert not window.dirty and window.start_button.isEnabled()
    (save_dir / "default_loop.becl").write_text('{"events": []}', "utf-8")
    (save_dir / "server_cup_config.ccnl").write_text('{"cups": []}', "utf-8")
    window.reload()
    for running in (False, True):  # the server would go on without the file
        processes.extend([(5, [SERVER])] * running)
        window.poll()
        cups.tree.setCurrentItem(cups.loop_items["default_loop"])
        assert cups.loops_page.delete_action.isEnabled() != running
        cups.tree.setCurrentItem(cups.cup_group)
        assert cups.cups_page.reset_action.isEnabled() != running


def test_revert_and_lock(window, editing, processes):
    editing.loops_page.editor.remove_button.click()
    assert window.dirty
    window.revert_button.click()
    assert len(editing.loops_page.loop().items) == 3 and not window.dirty
    window.starting_since = time.monotonic()
    window.refresh()
    assert not editing.loops_page.editor.isEnabled() and not editing.new_loop_button.isEnabled()
    assert not editing.loops_page.editor.remove_button.isEnabled()
    window.starting_since = None
    processes.append((5, [SERVER]))
    window.poll()
    assert editing.loops_page.editor.isEnabled()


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


def test_save_and_apply_an_event_loop(window, editing, console, save_dir, errors):
    answers, typed = console
    assert window.apply_button.isHidden()
    editing.loops_page.editor.numbers["laps"].setValue(9)
    assert not editing.loops_page.jump_button.isEnabled()
    window.save_button.click()
    assert saved_loop(save_dir)[0]["rules"][0]["laps"] == 9 and typed == []
    assert "from race 1" in window.changes.text() and not window.apply_button.isHidden()
    assert not editing.loops_page.jump_button.isEnabled()  # the server has the old races
    answers["event"] = '"eventId": "track01_1"'
    answers["rules"] = '"laps": 3'  # not taken
    window.apply_button.click()
    wait_until(lambda: errors)
    assert "did not take all" in errors[0] and not window.apply_button.isHidden()
    answers["rules"] = '"laps": 9'
    window.apply_button.click()
    wait_until(lambda: window.apply_button.isHidden())
    assert typed[-4:-2] == ["cup", "eventloop reload"] and set(typed[-2:]) == {"event", "rules"}
    assert editing.loops_page.jump_button.isEnabled() and len(errors) == 1


def test_saved_changes_wait_for_the_end_of_a_cup(window, cups, console, save_dir, errors):
    answers, typed = console
    cups.cups_page.editor.lines["name"].textEdited.emit("Uno")
    window.save_button.click()
    assert saved_cups(save_dir)[0]["cup name"] == "Uno"
    assert "does not interrupt" in window.changes.text()
    assert not cups.cups_page.start_button.isEnabled()
    assert "Apply now first" in cups.cups_page.start_button.toolTip()
    answers["cup"] = "Cup is active. Cup commands:"
    window.apply_button.click()
    wait_until(lambda: errors)
    assert "End cup first" in errors[0] and typed == ["cup"] and not window.apply_button.isHidden()
    answers["cup"] = "Cup is inactive. Cup commands:"
    window.apply_button.click()
    wait_until(lambda: window.apply_button.isHidden())
    assert typed[1:] == ["cup", "cup reload"] and cups.cups_page.start_button.isEnabled()


def test_stopping_ends_the_wait_for_apply(window, editing, console, processes):
    editing.loops_page.shuffle_button.click()
    editing.loops_page.editor.numbers["laps"].setValue(9)
    window.save_button.click()
    assert not window.apply_button.isHidden()
    processes.clear()
    window.poll()
    assert window.apply_button.isHidden() and editing.unapplied == set()


def test_use_another_event_loop_while_running(window, editing, console, save_dir):
    answers, typed = console
    create_loop(save_dir, "second", save_dir / "default_loop.becl")
    create_loop(save_dir, "empty")
    window.poll()
    page = editing.loops_page
    editing.tree.setCurrentItem(editing.loop_items["empty"])
    assert not page.use_button.isEnabled() and "no races" in page.use_button.toolTip()
    editing.tree.setCurrentItem(editing.loop_items["second"])
    page.editor.numbers["laps"].setValue(9)
    assert not page.use_button.isEnabled()
    window.save_button.click()
    assert window.apply_button.isHidden()  # the server does not run this one
    answers |= {"event": '"eventId": "track01_1"', "rules": '"laps": 9'}
    page.use_button.click()
    wait_until(lambda: len(typed) == 4)
    assert typed[:2] == ["cup", "eventloop load second"] and set(typed[2:]) == {"event", "rules"}
    wait_until(lambda: not window.changing)
    assert not window.dirty
    data = stored(save_dir)
    data["game server config"][0]["event loop name"] = "second"  # as the server does
    (save_dir / FIXTURE.name).write_text(json.dumps(data), "utf-8")
    window.poll()
    assert editing.loop_items["second"].text(0) == "second (in use)"


def test_server_settings_while_running(window, console, save_dir, errors, monkeypatch):
    answers, typed = console
    path = save_dir / FIXTURE.name
    before = path.read_bytes()
    window.server.name.setText("Live")
    window.server.name.textEdited.emit("Live")
    window.server.countdown.setValue(45.5)
    assert "whole seconds" in window.changes.text() and not window.save_button.isEnabled()
    window.server.countdown.setValue(45)
    monkeypatch.setattr(live_config, "WRITE_SECONDS", 0.1)
    window.save_button.click()
    assert window.applying and window.server.name.isReadOnly() and window.events.locked
    assert not window.save_button.isEnabled() and not window.revert_button.isEnabled()
    wait_until(lambda: not window.applying)
    assert typed == ["name Live", "countdown 45"] and path.read_bytes() == before
    assert "did not take" in errors[0] and window.server.name.text() == "Live" and window.dirty

    def send(_, command):  # like the server, which writes the file itself
        data = stored(save_dir)
        if command.startswith("name"):
            data["net server config"][0]["name"] = "Live"
        else:
            data["game server config"][0]["countdown time"] = 45000
        path.write_text(json.dumps(data), "utf-8")
        return ""

    monkeypatch.setattr(control, "send", send)
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Save)
    assert not window.close() and window.applying  # it waits for the server
    wait_until(lambda: not window.isVisible())
    assert not window.dirty and len(errors) == 1 and window.server.name.text() == "Live"


def test_bad_number_blocks_saving(window, editing):
    editing.loops_page.loop().set(1, "laps", 501)
    window.refresh()
    assert "default_loop, race 2: laps must be 1-250" in window.changes.text()
    assert not window.save_button.isEnabled()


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


def test_points_by_position(window, cups, save_dir, monkeypatch):
    editor = cups.cups_page.editor
    assert editor.points.text() == "30, 27, 25, 20, 19 … (23 positions)"
    answers = []

    def answer(dialog):
        answers.pop(0)(dialog)
        return True

    monkeypatch.setattr(PointsDialog, "exec", answer)
    answers.append(lambda dialog: None)
    editor.points_button.click()
    assert not window.dirty
    answers.append(lambda dialog: dialog.show_points([3, 2, 1]))
    editor.points_button.click()
    assert editor.points.text() == "3, 2, 1"
    window.save_button.click()
    saved = saved_cups(save_dir)[0]["race settings"][0]["point distribution"]
    assert saved == "3;2;1" + ";0" * 21
    answers.append(lambda dialog: dialog.presets.actions()[0].trigger())  # Default
    editor.points_button.click()
    assert editor.points.text().startswith("30, 27")
    cups.cups.set(0, "points", "3;2;1")  # the last number goes on
    editor.show_points()
    assert editor.points.text() == "3, 2, 1, 1, 1 … (24 positions)"
    answers.append(lambda dialog: None)
    editor.points_button.click()
    assert cups.cups.get(0, "points") == "3;2;1"
    answers.append(lambda dialog: dialog.show_points([3, 2, 1]))
    editor.points_button.click()
    assert cups.cups.get(0, "points") == "3;2;1" + ";0" * 21
    cups.cups.set(0, "points", "3,2,1")
    window.refresh()
    assert "points must be" in window.changes.text()
    answers.append(lambda dialog: None)
    editor.points_button.click()
    assert editor.points.text() == "None" and "points must be" not in window.changes.text()


def test_edit_the_races_of_a_cup(window, cups, save_dir, monkeypatch):
    race_button = cups.loops_page.editor.remove_button
    cup_button = cups.cups_page.edit_races_button
    assert not shown(race_button, cups) and shown(cup_button, cups)
    cups.cups_page.edit_races_button.click()
    assert cups.loops_page.shown_loop == "default_loop" and not window.dirty
    assert shown(race_button, cups) and not shown(cup_button, cups)
    race = {"level": [{"level id": "track05_1"}], "rules": [{"laps": 7}], "bot count": 0}
    shipped = save_dir / "server/data/property/settings/cup"
    shipped.mkdir(parents=True)
    (shipped / "speed.becl").write_text(json.dumps({"events": [race, race]}), "utf-8")
    cups.server_dir = save_dir / "server"
    cups.cups.set(1, "loop", "data/property/settings/cup/speed.becl")
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("", False))
    cups.tree.setCurrentItem(group(window, 1)[1])
    cups.cups_page.edit_races_button.click()
    assert cups.cups_page.shown_cup == 1 and len(cups.cups.items) == 2  # cancelled
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("fast", True))
    cups.cups_page.edit_races_button.click()
    assert cups.loops_page.shown_loop == "fast" and cups.page.table.rowCount() == 2
    cups.page.table.selectRow(0)
    cups.loops_page.editor.remove_button.click()
    cups.tree.setCurrentItem(group(window, 1)[1])
    assert cups.page.table.rowCount() == 1  # not saved yet
    window.save_button.click()
    assert saved_cups(save_dir)[1]["event loop"] == "fast.becl"
    assert len(json.loads((save_dir / "fast.becl").read_text("utf-8"))["events"]) == 1
    assert len(json.loads((shipped / "speed.becl").read_text("utf-8"))["events"]) == 2


def test_files_written_by_a_running_server_are_read(window, cups, save_dir, processes):
    path = save_dir / "server_cup_config.ccnl"
    text = path.read_text("utf-8")
    path.write_text('{"cups": []}', "utf-8")
    window.reload()
    processes.append((5, [SERVER]))
    window.poll()
    assert cups.cup_group.childCount() == 0
    path.write_text(text, "utf-8")
    window.poll()
    assert cups.cup_group.childCount() == 2


def saved_cups(save_dir):
    return json.loads((save_dir / "server_cup_config.ccnl").read_text("utf-8"))["cups"]


def test_edit_cup(window, cups, save_dir, monkeypatch):
    expected = saved_cups(save_dir)
    editor = cups.cups_page.editor
    assert editor.rule.text() == "All cars except"
    assert [button.text() for button in editor.car_buttons.values()] == ["Bus ×", "Slayer ×"]
    assert not window.dirty
    editor.lines["name"].textEdited.emit("Uno")
    editor.numbers["multiplier"].setValue(2)
    editor.bots_score.setChecked(False)
    editor.order.setCurrentIndex(editor.order.findData("last race"))
    editor.car_buttons["car01"].click()
    assert list(editor.car_buttons) == ["bus"]

    def add_hornet(dialog):
        dialog.box.cars.item(2).setCheckState(Qt.CheckState.Checked)
        return True

    monkeypatch.setattr(CarsDialog, "exec", add_hornet)
    editor.cars_button.click()
    assert group(window, 1)[0].text(0) == "Uno"
    window.save_button.click()
    expected[0]["cup name"] = "Uno"
    expected[0]["race settings"][0].update(
        {"last race multiplier": 2, "flags": "no points for bots", "start order": "last race"}
    )
    expected[0]["car restriction"] = [
        {"allowed car type": "bus", "flags": "reverse rule"},
        {"allowed car type": "car02", "flags": "reverse rule"},
    ]
    assert saved_cups(save_dir) == expected
    assert window.events.cups_page.shown_cup == 0


def test_unknown_car_rules_are_kept(window, cups):
    rules = cups.cups.items[0]["car restriction"]
    rules[0]["flags"] = "disallow class a"
    cups.cups_page.show_cup(0)
    assert cups.cups_page.editor.cars_button.isHidden()
    assert "kept" in cups.cups_page.editor.rule.text()
    cups.cups_page.editor.numbers["best_lap"].setValue(3)
    assert cups.cups.items[0]["car restriction"] is rules


def test_reorder_add_remove_cups(window, cups, save_dir):
    names = lambda: [item.text(0) for item in group(window, 1)]  # noqa: E731
    press(cups.tree, Qt.Key.Key_Up)
    assert names() == ["One", "Two"]
    press(cups.tree, Qt.Key.Key_Down)
    assert names() == ["Two", "One"] and cups.cups_page.shown_cup == 1
    cups.new_cup_button.click()
    assert names() == ["Two", "One", "New cup"] and cups.cups_page.shown_cup == 2
    for _ in range(3):
        cups.cups_page.remove_action.trigger()
    assert names() == [] and cups.cups_page.side.isHidden()
    cups.new_cup_button.click()
    assert cups.cups.cars(0) == ("all", set())
    assert window.changes.text().startswith("Cannot save. New cup has no races yet.")
    loop = cups.cups_page.editor.loop
    loop.setCurrentIndex(loop.findData("default_loop.becl"))
    window.save_button.click()
    (cup,) = saved_cups(save_dir)
    assert cup["cup name"] == "New cup" and "bbmeta" not in cup


def test_drag_a_cup(window, cups):
    window.tabs.setCurrentWidget(cups)
    QApplication.processEvents()
    first, second = (cups.tree.visualItemRect(item).center() for item in group(window, 1))
    drag(cups.tree, first, second + QPoint(0, 5))
    assert [item.text(0) for item in group(window, 1)] == ["Two", "One"]
    assert cups.cups_page.shown_cup == 1 and window.dirty
    QTest.keyClick(cups.tree, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
    assert [item.text(0) for item in group(window, 1)] == ["One", "Two"]


def test_at_most_nine_cups(window, cups):
    for _ in range(7):
        cups.new_cup_button.click()
    assert len(group(window, 1)) == 9
    assert not cups.new_cup_button.isEnabled()
    assert not cups.cups_page.duplicate_action.isEnabled()


def test_start_and_end_cup(window, cups, processes, monkeypatch):
    commands = []
    monkeypatch.setattr(control, "send", lambda folder, text: commands.append(text))
    assert cups.cups_page.start_button.isHidden()
    processes.append((5, [SERVER]))
    window.poll()
    cups.tree.setCurrentItem(group(window, 1)[1])
    cups.cups_page.start_button.click()
    wait_until(lambda: commands == ["cup start 2"])
    wait_until(lambda: not window.changing)
    cups.cups_page.end_button.click()
    wait_until(lambda: commands[1:] == ["cup abandon"])
    wait_until(lambda: not window.changing)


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


@pytest.mark.parametrize("dark", [False, True])
def test_theme(window, styled, dark):
    app = QApplication.instance()
    theme.apply(app, dark)
    assert (app.palette().window().color().lightness() < 128) == dark
    assert not window.grab().isNull()
    symbols = re.findall(r"url\((.*?)\)", app.styleSheet())
    assert symbols and all(QImage(symbol).width() == 12 for symbol in symbols)


def contrast(one, other):
    """The ratio that WCAG defines: 1 for the same colour, 21 for black on white."""
    def light(color):
        parts = (QColor(color).redF(), QColor(color).greenF(), QColor(color).blueF())
        red, green, blue = (
            part / 12.92 if part <= 0.03928 else ((part + 0.055) / 1.055) ** 2.4 for part in parts
        )
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue

    low, high = sorted((light(one), light(other)))
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("colors", [theme.LIGHT, theme.DARK], ids=["light", "dark"])
def test_contrast(colors):
    texts = "text muted danger good warn link derby chase waypoint suicide".split()
    for back in ("window", "panel", "base", "alternate", "header", "input"):
        for text in texts:
            assert contrast(colors[text], colors[back]) >= 4.5, (text, back)
    assert contrast(colors["notice_text"], colors["notice"]) >= 4.5
    for back in ("window", "panel", "input"):
        assert contrast(colors["field"], colors[back]) >= 3, back


def test_stop_buttons_are_red(window, styled, processes):
    """Also that they stand out from the bar and that their text can be read."""
    processes.append((5, [SERVER]))
    window.poll()
    QApplication.processEvents()
    picture = window.grab()
    image, ratio = picture.toImage(), picture.devicePixelRatio()

    def color(button, x, y):
        place = button.mapTo(window, QPoint(x, y))
        return image.pixelColor(round(place.x() * ratio), round(place.y() * ratio))

    for button in (window.stop_button, window.kill_button, window.players_button):
        edge, inside = color(button, button.width() // 2, 0), color(button, 5, 12)
        stops = button is not window.players_button
        assert (edge.red() > edge.blue() + 50) == stops, button.text()
        assert (inside.red() > inside.blue() + 50) == (button is window.stop_button)
        assert contrast("#ffffff", inside) >= 4.5, button.text()
        if stops:
            assert min(contrast(edge, each["bar"]) for each in (theme.LIGHT, theme.DARK)) >= 3


ID = 76561190000000001 + 10**10  # beyond 2^53, not a real account


def privileges(save_dir):
    return json.loads((save_dir / "server_privilege.sprv").read_text("utf-8"))


def test_roles_and_bans(window, save_dir):
    roles = window.roles
    roles.role_id.setText(f" {ID} ")
    roles.role_add.click()
    roles.ban_id.setText(str(ID + 2))
    roles.permanent.setChecked(True)
    roles.ban_add.click()
    roles.permanent.setChecked(False)
    roles.ban_id.setText(str(ID + 3))
    roles.minutes.setValue(60)
    roles.ban_type.setCurrentText("Censored")
    roles.ban_add.click()
    window.save_button.click()
    data = privileges(save_dir)
    assert data["bbmeta"] == "sprv v0 n1"
    assert data["roles"] == [{"bbmeta": "ssrl v0 n1", "platform id": ID, "role": "admin"}]
    first, second = data["bans"]
    assert first == {
        "bbmeta": "sban v0 n2",
        "banned id": ID + 2,
        "last moderator id": 0,
        "unban time point": 18446744073709551615,
        "times banned": 1,
        "ban type": "suspended",
    }
    assert second["ban type"] == "censored"
    assert abs(second["unban time point"] / 1000 - time.time() - 3600) < 60
    assert roles.roles.item(0, 0).text() == str(ID)
    assert roles.bans.item(0, 2).text() == "Permanent"

    roles.roles.selectRow(0)
    roles.role.setCurrentText("Moderator")
    roles.role_add.click()
    roles.bans.selectRow(0)
    roles.ban_remove.click()
    window.save_button.click()
    data = privileges(save_dir)
    assert data["roles"] == [{"bbmeta": "ssrl v0 n1", "platform id": ID, "role": "moderator"}]
    assert data["bans"] == [{"bbmeta": "sban v0 n1", **second}]


def test_unknown_role_blocks_saving(window, save_dir):
    """The server does not start with one. Version 0.1 of the GUI offered Leader."""
    entry = {"bbmeta": "ssrl v0 n1", "platform id": ID, "role": "leader"}
    path = save_dir / "server_privilege.sprv"
    path.write_text(json.dumps({"roles": [entry], "bans": []}), "utf-8")
    window.reload()
    roles = window.roles
    assert roles.role.findText("Leader") < 0
    assert "will not start: role leader" in window.notice.text()
    roles.ban_id.setText(str(ID))
    roles.ban_add.click()
    assert "role leader" in window.changes.text() and not window.save_button.isEnabled()
    roles.role_id.setText(str(ID))
    roles.role.setCurrentText("VIP")
    roles.role_add.click()
    assert window.save_button.isEnabled()


def test_tag_version_is_kept(window, save_dir):
    data = {"roles": [{"bbmeta": "ssrl v3 n1", "platform id": ID, "role": "vip"}], "bans": []}
    (save_dir / "server_privilege.sprv").write_text(json.dumps(data), "utf-8")
    window.reload()
    window.roles.role_id.setText(str(ID + 1))
    window.roles.role_add.click()
    window.save_button.click()
    assert [entry.get("bbmeta") for entry in privileges(save_dir)["roles"]] == ["ssrl v3 n2", None]


def test_bad_steam_id(window, monkeypatch):
    shown = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: shown.append(args[2]))
    for text in ("", "abc", "123", "76561190000000001"):
        window.roles.role_id.setText(text)
        window.roles.role_add.click()
    assert len(shown) == 4 and not window.dirty


def test_damaged_roles_file(window, save_dir):
    (save_dir / "server_privilege.sprv").write_text("{", "utf-8")
    window.reload()
    assert "cannot be read" in window.roles.error.text()
    assert not window.roles.role_add.isEnabled()
    assert window.server.name.text() == "Test Server"


def test_notice_when_names_are_missing(window, processes):
    assert "could not be read" in window.news.text()  # the fixture has no game data
    processes.append((5, [SERVER]))
    window.poll()
    assert "could not be read" in window.news.text()
    window.names_missing = False
    window.refresh()
    assert "could not be read" not in window.news.text()


def test_server_build_in_settings(window, library):
    assert "Not known" in window.settings.build.text()
    manifest = library / "steamapps/appmanifest_3519390.acf"
    text = manifest.read_text("utf-8")
    manifest.write_text(text + '\n"buildid"\t\t"123"\n', "utf-8")
    window.reload()
    assert window.settings.build.text().startswith("Build 123 (the app was last tested with")
    manifest.write_text(text + f'\n"buildid"\t\t"{steam.TESTED_BUILD}"\n', "utf-8")
    window.reload()
    assert "tested with this version" in window.settings.build.text()


def test_picked_ban_keeps_its_duration(window):
    roles = window.roles
    roles.file.set_ban(ID, "suspended", None)
    roles.file.set_ban(ID + 1, "suspended", 60)
    roles.show_file()
    for row in (0, 1):
        roles.bans.selectRow(row)
        roles.ban_type.setCurrentText("Silenced")
        roles.ban_add.click()
    first, second = roles.file.bans
    assert first["ban type"] == second["ban type"] == "silenced"
    assert first["unban time point"] == 2**64 - 1
    assert abs(second["unban time point"] / 1000 - time.time() - 3600) < 90


def test_changing_a_role_adds_missing_tags(window, save_dir):
    """The server hangs at start without them."""
    ban = {"banned id": ID, "unban time point": 2**64 - 1, "ban type": "censored"}
    data = {"roles": [{"platform id": ID, "role": "vip"}], "bans": [ban]}
    (save_dir / "server_privilege.sprv").write_text(json.dumps(data), "utf-8")
    window.reload()
    window.roles.role_id.setText(str(ID))
    window.roles.role_add.click()
    window.save_button.click()
    data = privileges(save_dir)
    assert data["roles"][0]["bbmeta"] == "ssrl v0 n1"
    assert data["bans"][0]["bbmeta"] == "sban v0 n1"


def test_new_password_is_masked_in_the_log(window):
    text = ">password dummy\r\nPassword set to 'dum'my'\r\n>"
    window.log.show_answer("password dum'my", control.answer("password dummy", text))
    shown = window.log.text.toPlainText()
    assert "Password set to '•••••'" in shown and "my" not in shown


def test_place_is_kept_after_saving(window, save_dir, monkeypatch):
    track = Track("t1", "v", "Venue", "Layout", "", "", "", ("bangerrace",))
    monkeypatch.setattr("wf2_servergui.ui.main_window.read_tracks", lambda _: ([track], []))
    races = [{"level": [{"level id": "t1"}], "rules": [{"laps": n}]} for n in range(1, 6)]
    (save_dir / "mine.becl").write_text(json.dumps({"events": races}), "utf-8")
    window.reload()
    events = window.events
    events.tree.setCurrentItem(events.loop_items["mine"])
    events.page.table.selectRow(3)
    events.loops_page.editor.numbers["laps"].setValue(50)
    window.save_button.click()
    assert events.loops_page.shown_loop == "mine" and events.page.table.currentRow() == 3
    assert events.loops_page.editor.numbers["laps"].value() == 50

    show_tracks(window, "", 0)
    add_to(events, "mine")
    window.save_button.click()
    assert not window.dirty
    assert events.tracks_page.shown_track == track
    assert events.tracks_page.add_button.text() == "Add to"


def test_config_vanishes_while_a_cup_is_shown(window, save_dir):
    cups = {"cups": [{"cup name": "A", "event loop": "other.becl"}]}
    (save_dir / "server_cup_config.ccnl").write_text(json.dumps(cups), "utf-8")
    window.reload()
    window.events.tree.setCurrentItem(window.events.find("cup 0"))
    text = (save_dir / FIXTURE.name).read_text("utf-8")
    (save_dir / FIXTURE.name).unlink()
    window.poll()
    assert "is missing" in window.notice.text()
    (save_dir / FIXTURE.name).write_text(text, "utf-8")
    window.poll()
    assert window.events.cups_page.shown_cup == 0 and "is missing" not in window.notice.text()


def test_values_that_the_window_cannot_show(window, save_dir):
    data = stored(save_dir)
    data["net server config"][0]["log file name"] = 5
    data["game server config"][0]["server ban durations"][0]["censor duration"] = 3 * 10**9
    (save_dir / FIXTURE.name).write_text(json.dumps(data), "utf-8")
    race = {"level": [{"level id": "t1"}], "rules": [{"laps": 3 * 10**9}]}
    (save_dir / "big.becl").write_text(json.dumps({"events": [race]}), "utf-8")
    window.reload()
    window.events.tree.setCurrentItem(window.events.loop_items["big"])
    assert window.events.loops_page.editor.numbers["laps"].value() == 2**31 - 1
    assert window.config.data == data and not window.dirty


def test_chosen_folders_are_checked_before_saving(library, processes, monkeypatch, tmp_path):
    """As when Steam is not found: the build and the save folder show without a save."""
    monkeypatch.setattr(platform, "steam_roots", lambda: [])
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.timer.stop()
    app.processEvents()
    manifest = library / "steamapps/appmanifest_3519390.acf"
    manifest.write_text(f'"buildid"\t\t"{steam.TESTED_BUILD}"\n', "utf-8")
    server = library / "steamapps/common/Wreckfest 2 Dedicated Server"
    assert "Not known" in window.settings.build.text()
    assert not window.install_button.isHidden()
    window.settings.edits["server_dir"].setText(str(server))
    assert window.install_button.isHidden()
    assert "tested with this version" in window.settings.build.text()
    assert "save folder was not found" in window.notice.text()
    folder = tmp_path / "saves"
    folder.mkdir()
    shutil.copy(FIXTURE, folder)
    window.settings.edits["save_dir"].setText(str(folder))
    assert "Save to open them" in window.notice.text()
    window.save_button.click()
    assert window.server.name.text() == "Test Server"
    assert "Save to open them" not in window.notice.text()
    window.deleteLater()


@pytest.mark.parametrize(
    "reason, shown",
    [
        ("Cannot start a new cup when an old cup is active", "Press End cup first"),
        ("Invalid cup index", "Invalid cup index"),
    ],
)
def test_refused_cup_is_shown(window, errors, monkeypatch, reason, shown):
    answers = ["22:04:26.355: Cup started.", f"Server Error: {reason}\nFailed to start a new cup"]
    monkeypatch.setattr(control, "send", lambda folder, text: answers.pop(0))
    window.change(["cup start 2"], {})
    wait_until(lambda: not window.changing)
    assert not errors
    window.change(["cup start 2"], {})
    wait_until(lambda: errors)
    assert shown in errors[0]


def test_new_cup_asks_for_an_event_loop(window, cups):
    cups.tree.setCurrentItem(group(window, 1)[0].parent())
    cups.new_cup_button.click()
    combo = cups.cups_page.editor.loop
    assert combo.currentIndex() == -1 and combo.placeholderText() == "Choose…"
    assert all("not here" not in combo.itemText(row) for row in range(combo.count()))
    assert "Choose where they are from" in cups.page.text.text()
    assert cups.cups_page.edit_races_button.isHidden()
    assert not window.save_button.isEnabled()
    combo.setCurrentIndex(0)
    assert cups.cups.get(cups.cups_page.shown_cup, "loop") == combo.currentData()
    assert not cups.cups_page.edit_races_button.isHidden()
    assert window.save_button.isEnabled()


def test_track_map(window, save_dir, monkeypatch):
    shapes = {
        "Loop": TrackMap([(0, 0), (90, 0), (90, 90)], [[(0, 0), (5, 50), (90, 90)]]),
        "Arena": TrackMap([(0, 0), (90, 0), (90, 90)], is_arena=True),
        "Unreadable": None,
    }
    monkeypatch.setattr(tracks_page, "read_map", lambda folder, track: shapes[track.layout])
    tab = window.events
    tab.set_game_data(save_dir, [Track(n, "v", "Venue", n, "", "", "") for n in shapes], {}, {}, {})
    tab.load(window.config, save_dir)
    show_tracks(window)
    for index, shape in enumerate(shapes.values()):
        tab.page.table.selectRow(index)
        assert (tab.tracks_page.map.map is None) == (shape is None)
        tab.tracks_page.map.grab()  # draws it
    tab.page.table.selectRow(0)
    tab.tree.setCurrentItem(group(window, 0)[0])
    assert not shown(tab.tracks_page.map, tab)


def test_map_in_a_small_window(window, editing):
    window.tabs.setCurrentWidget(editing)
    window.resize(720, 540)
    QApplication.processEvents()
    page = editing.tracks_page
    show_tracks(window)
    assert not page.map_button.isEnabled()
    assert page.list_part.isVisible() and not page.side.isVisible()
    page.table.selectRow(1)
    page.map_button.click()
    assert page.side.isVisible() and not page.list_part.isVisible()
    page.next_button.click()
    assert page.heading.text() == "Venue 3" and page.position.text() == "3 of 4"
    page.back_button.click()
    assert page.list_part.isVisible() and window.width() == 720


def test_apply_to_all_races(editing):
    loop = editing.loops_page.loop()
    loop.set(2, "flags", "disable car resets | new flag")
    editing.page.table.selectRow(1)
    editing.loops_page.editor.numbers["laps"].setValue(9)
    editing.loops_page.editor.flags["disable off-board camera"].setChecked(False)
    menu = editing.loops_page.editor.apply_menu
    actions = {action.text(): action for action in menu.actions()}
    tracks = [loop.get(index, "track") for index in range(3)]
    actions["Laps"].trigger()
    assert [loop.get(index, "laps") for index in range(3)] == [9, 9, 9]
    assert loop.get(0, "flags") != "disable off-board camera"
    actions["All of these"].trigger()
    assert loop.get(0, "flags") == "disable off-board camera"
    assert loop.get(2, "flags") == "new flag | disable off-board camera"
    assert [loop.get(index, "track") for index in range(3)] == tracks


def test_public_address(window, save_dir):
    window.server.address.setText("name.example.com")
    window.server.address.textEdited.emit("name.example.com")
    assert "host:port" in window.changes.text()
    assert not window.save_button.isEnabled()
    window.server.address.setText("name.example.com:12345")
    window.server.address.textEdited.emit("name.example.com:12345")
    window.save_button.click()
    assert stored(save_dir)["net server config"][0]["public address"] == "name.example.com:12345"


def test_public_address_can_be_added(window, save_dir):
    data = stored(save_dir)
    del data["net server config"][0]["public address"]
    (save_dir / FIXTURE.name).write_text(json.dumps(data), "utf-8")
    window.reload()
    assert window.server.address.isEnabled()
    assert not window.dirty


def test_play_now_with_weather(window, processes, save_dir, monkeypatch):
    commands = []
    monkeypatch.setattr(control, "send", lambda folder, text: commands.append(text))
    monkeypatch.setattr(events_tab, "weathers", lambda folder, track: {"dry": "Bright Day"})
    events = window.events
    track = Track("track10_1", "track10", "Crash Canyon", "Waypoint Race", "", "", "")
    events.set_game_data(save_dir, [track], {}, {}, {})
    events.load(window.config, save_dir)
    show_tracks(window, "", 0)
    assert events.tracks_page.weather.isHidden()
    processes.append((5, [SERVER]))
    window.poll()
    events.tracks_page.weather.setCurrentIndex(1)
    events.tracks_page.play_button.click()
    wait_until(lambda: commands == ["level track10_1", "weather dry"])


def test_current_race(window, processes, errors, monkeypatch):
    started, race = [], live.Race("track10_1", "dry", "normal", 3, 24, 6, "waypointrace", 0)
    monkeypatch.setattr(live, "read_race", lambda folder: race)

    def change(folder, commands, wanted, answered):
        started.append(commands)
        return {"laps": 7, "bots": 6}

    monkeypatch.setattr(live, "change", change)
    assert window.race_button.isHidden()
    processes.append((5, [SERVER]))
    window.poll()
    window.race_button.click()
    dialog = window.race_dialog
    assert dialog.isVisible() and not dialog.numbers["laps"].isEnabled()  # open before the answer
    wait_until(dialog.numbers["laps"].isEnabled)
    assert not dialog.numbers["runners"].isEnabled()  # only Chase has teams
    dialog.numbers["laps"].setValue(7)
    dialog.numbers["bots"].setValue(4)
    dialog.accept()
    assert window.changing and "Changing" in window.changes.text()
    assert not window.race_button.isEnabled()
    wait_until(lambda: not window.changing)
    assert started == [["laps 7", "bots 4"]]
    assert "It has: bots 6" in errors[0]  # the server kept its own number
    assert window.race_button.isEnabled()


def test_runners_of_the_current_race(window, processes, errors, monkeypatch):
    started, race = [], live.Race("track10_2", "dry", "normal", 3, 24, 6, "gauntlet", 0)
    monkeypatch.setattr(live, "read_race", lambda folder: race)
    monkeypatch.setattr(
        live, "change", lambda folder, commands, *_: started.append(commands) or {"runners": 25}
    )
    processes.append((5, [SERVER]))
    window.poll()
    window.race_button.click()
    runners = window.race_dialog.numbers["runners"]
    wait_until(runners.isEnabled)
    assert runners.text() == "Auto"
    runners.setValue(25)
    window.race_dialog.accept()
    wait_until(lambda: not window.changing)
    assert started == [["team_split 25"]] and not errors
    assert "runners 25%" in window.changes.text()


def test_closed_dialog_ignores_the_answer(window, processes, errors, monkeypatch):
    monkeypatch.setattr(live, "read_race", lambda folder: None)
    processes.append((5, [SERVER]))
    window.poll()
    window.race_button.click()
    window.race_dialog.reject()
    window.show_race(window.race_dialog, None, "no answer")
    assert not errors


def test_track_and_weather_in_the_top_bar(window, processes, save_dir):
    data = stored(save_dir)
    data["net server config"][0]["log file name"] = "a.log"
    (save_dir / FIXTURE.name).write_text(json.dumps(data), "utf-8")
    window.reload()
    lines = (
        "Weather changed to Overcast Midday (track04_4.weat)",
        "Level loaded: Cannonhill, Main Circuit (track04_1)",
    )
    (save_dir / "a.log").write_text(START + "".join(f"20:13:10.1: {x}\n" for x in lines), "utf-8")
    window.poll()
    assert "Cannonhill" not in window.state.text()  # not running
    processes.append((5, [SERVER]))
    window.poll()
    assert "Cannonhill, Main Circuit · Overcast Midday" in window.state.text()
    with (save_dir / "a.log").open("a") as file:
        file.write(START)
    window.poll()
    assert "Cannonhill" not in window.state.text()


def test_chat(window, processes, monkeypatch):
    commands = []
    monkeypatch.setattr(control, "send", lambda folder, text: commands.append(text))
    assert not window.log.chat_button.isEnabled()
    processes.append((5, [SERVER]))
    window.poll()
    window.log.line.setText("hello there")
    window.log.chat_button.click()
    wait_until(lambda: commands == ["message hello there"])


def test_choose_layout(window, editing, save_dir):
    tracks = [
        Track(f"track01_{n}", "track01", "Venue 1", f"Layout {n}", "", "", "", ("bangerrace",))
        for n in (1, 2)
    ]
    editing.loops_page.editor.set_game_data(tracks, {}, DAMAGE)
    editing.page.table.selectRow(1)
    editing.page.table.selectRow(0)
    layouts = editing.loops_page.editor.track
    assert [layouts.itemText(index) for index in range(layouts.count())] == ["Layout 1", "Layout 2"]
    layouts.setCurrentIndex(1)
    assert editing.loops_page.loop().get(0, "track") == "track01_2"


def test_values_the_file_lacks_are_shown_as_the_server_reads_them(editing):
    loop = editing.loops_page.loop()
    for field in ("mode", "ai_set", "damage"):
        loop.set(1, field, "")
    before = copy.deepcopy(loop.data)
    editing.page.table.selectRow(1)
    editor = editing.loops_page.editor
    assert editor.mode.currentData() == "bangerrace"
    assert editor.damage.currentText() == "Normal"
    assert editor.car_set.currentText() == "All Cars"
    assert editor.car.isHidden()
    assert loop.data == before


def test_one_bot_car(editing):
    editor, loop = editing.loops_page.editor, editing.loops_page.loop()
    blade, bus = f"{SINGLES}/car25.aist", f"{SINGLES}/school_bus.aist"
    editor.set_game_data(
        editing.tracks, {**BUILT_IN_AI_SETS, blade: "Blade", bus: "School Bus"}, DAMAGE
    )
    editing.page.table.selectRow(1)
    editor.car_set.setCurrentIndex(editor.car_set.findText("One car"))
    assert not editor.car.isHidden()
    assert loop.get(1, "ai_set") == blade
    editor.car.setCurrentIndex(1)
    assert loop.get(1, "ai_set") == bus
    editing.page.table.selectRow(0)
    editing.page.table.selectRow(1)
    assert (editor.car_set.currentText(), editor.car.currentText()) == ("One car", "School Bus")
    editor.car_set.setCurrentIndex(0)
    assert loop.get(1, "ai_set") == ALL_CARS
    assert editor.car.isHidden()


def test_car_classes(editing):
    editing.page.table.selectRow(1)
    a, b, c, d = editing.loops_page.editor.classes.values()
    assert all(check.isChecked() for check in (a, b, c, d))
    for check in (a, b, c):
        check.setChecked(False)
    loop = editing.loops_page.loop()
    assert loop.get(1, "flags") == "disable class a | disable class b | disable class c"
    assert not d.isEnabled()  # one has to stay
    a.setChecked(True)
    assert d.isEnabled()
    assert loop.get(1, "flags") == "disable class b | disable class c"


def test_event_loop_names_the_cups_that_use_it(editing):
    index = editing.cups.append_default()
    editing.cups.set(index, "name", "Folk Tour")
    editing.cups.set(index, "loop", "other.becl")
    assert editing.used_by("default_loop") == ""
    assert editing.used_by("other") == "Used by the cup Folk Tour"
    second = editing.cups.duplicate(index)
    editing.cups.set(second, "name", "Second")
    assert editing.used_by("other") == "Used by the cups Folk Tour, Second"
    editing.cups.set(index, "loop", "default_loop.becl")
    editing.tree.setCurrentItem(editing.cup_group)
    editing.tree.setCurrentItem(editing.loop_items["default_loop"])
    assert "Used by the cup Folk Tour" in editing.page.text.text()
    assert not editing.loops_page.delete_action.isEnabled()
    assert editing.loops_page.delete_action.toolTip() == "Used by the cup Folk Tour"


def test_result_of_a_change_is_shown(window, processes, errors, monkeypatch):
    monkeypatch.setattr(live, "change", lambda folder, commands, wanted, answered: dict(wanted))
    processes.append((5, [SERVER]))
    window.poll()
    window.change(["laps 7"], {"laps": 7})
    wait_until(lambda: not window.changing)
    assert "Done. laps 7" in window.changes.text()
    window.server.port.setValue(0)
    window.message_since -= 100
    window.poll()
    assert "Done" not in window.changes.text()
    assert not errors


def test_an_error_is_not_covered_by_a_message(window):
    window.tell("Done.")
    assert window.changes.text() == "Done."
    window.settings.edits["server_dir"].setText("/nowhere")
    window.refresh()
    assert "Cannot save" in window.changes.text()


def test_a_long_path_in_a_message_is_cut(window):
    window.tell("Exported 5 files to /home/" + "folder/" * 60 + "a.zip")
    text = window.changes.text().replace("\u200b", "")
    assert text.startswith("Exported 5 files") and text.endswith("a.zip") and "…" in text
    assert "folder/" * 60 in window.changes.toolTip()


def test_keys_for_saving_and_the_tabs(window):
    window.activateWindow()
    QTest.keyClick(window, Qt.Key.Key_5, Qt.KeyboardModifier.ControlModifier)
    assert window.tabs.currentWidget() is window.settings_page
    QTest.keyClick(window, Qt.Key.Key_1, Qt.KeyboardModifier.ControlModifier)
    assert window.tabs.currentWidget() is window.server_page
    window.server.port.setValue(30200)
    QTest.keyClick(window, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
    assert not window.dirty


def test_start_adds_a_log_file(window, save_dir, errors, monkeypatch):
    monkeypatch.setattr(control, "start", lambda settings: FakeProcess())
    expected = stored(save_dir)
    expected["net server config"][0]["log file name"] = "server.log"
    window.start_button.click()
    assert stored(save_dir) == expected
    assert len(list(save_dir.glob("backups/*.bak"))) == 1
    assert "Starting" in window.state.text() and not window.dirty and not errors


def test_start_keeps_the_log_file(window, save_dir, monkeypatch):
    monkeypatch.setattr(control, "start", lambda settings: FakeProcess())
    window.server.log_file.setText("mine.log")
    window.server.log_file.textEdited.emit("mine.log")
    window.save_button.click()
    window.start_button.click()
    assert stored(save_dir)["net server config"][0]["log file name"] == "mine.log"


def test_start_without_a_log_file_if_it_cannot_be_saved(window, save_dir, errors, monkeypatch):
    started = []
    monkeypatch.setattr(control, "start", lambda settings: started.append(1) or FakeProcess())
    text = (save_dir / FIXTURE.name).read_text("utf-8").replace("Test Server", "Changed")
    (save_dir / FIXTURE.name).write_text(text, "utf-8")
    window.start_button.click()
    assert started and not errors
    assert stored(save_dir)["net server config"][0]["log file name"] == ""


def test_start_puts_a_large_log_aside(window, save_dir, processes, monkeypatch):
    monkeypatch.setattr(control, "start", lambda settings: FakeProcess())
    monkeypatch.setattr(logfile, "MAX_SIZE", 10)
    (save_dir / "server.log").write_bytes(b"x" * 11)
    processes.append((5, [SERVER]))
    window.add_log_file()  # refused while it runs
    window.put_log_aside()
    assert (save_dir / "server.log").exists()
    processes.clear()
    window.poll()
    window.start_button.click()
    assert not (save_dir / "server.log").exists()
    assert len(list(save_dir.glob("server-*.log"))) == 1


def test_allowed_cars_of_a_race(window, editing, save_dir, monkeypatch):
    def choose(rule, *names):
        def run(dialog):
            box = dialog.box
            box.rule.setCurrentIndex(box.rule.findText(rule))
            for row in range(box.cars.count()):
                item = box.cars.item(row)
                on = item.text() in names
                item.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
            return True

        monkeypatch.setattr(CarsDialog, "exec", run)
        editing.loops_page.editor.cars_button.click()

    editing.loops_page.editor.car_names = {"car25": "Blade", "car01": "RoadSlayer"}
    editing.page.table.selectRow(1)
    button, loop = editing.loops_page.editor.cars_button, editing.loops_page.loop()
    assert button.text() == "All cars…"
    choose("All cars")
    choose("Only the ticked cars")  # none ticked is the same as all
    assert not window.dirty
    choose("Only the ticked cars", "RoadSlayer")
    assert button.text() == "Only RoadSlayer…"
    choose("All but the ticked cars", "RoadSlayer", "Blade")
    assert button.text() == "All but 2 cars…"
    menu = editing.loops_page.editor.apply_menu
    actions = {action.text(): action for action in menu.actions()}
    actions["Allowed cars"].trigger()
    assert loop.cars(0) == loop.cars(1) == loop.cars(2) == ("except", {"car01", "car25"})
    choose("Only the ticked cars", "Blade")
    window.save_button.click()
    assert saved_loop(save_dir)[1]["car restriction"] == [
        {"allowed car type": "car25", "flags": ""}
    ]
    assert len(saved_loop(save_dir)[0]["car restriction"]) == 2


def test_unknown_car_rules_of_a_race_are_kept(editing):
    rules = [{"allowed car type": "car01", "flags": "new flag"}]
    editing.loops_page.loop().items[1]["car restriction"] = rules
    editing.page.table.selectRow(1)
    assert editing.loops_page.editor.cars_button.text() == "Own rules…"
    editing.loops_page.loop().apply_to_all(0, "cars_allowed")
    assert editing.loops_page.loop().items[1]["car restriction"] is rules


def test_players(window, processes, errors, monkeypatch):
    anna = players.Player(3, "<b>Anna</b>", 76561200000000021, "admin", "Connected")
    ben = players.Player(4, "Ben", 76561200000000022, "default", "Connected")
    done, asked = [], []
    monkeypatch.setattr(players, "read", lambda folder: [anna, ben])

    def ban(folder, player, *values):
        done.append((player, *values[:2]))
        return [ben]

    def kick(folder, player, answered):
        raise control.ControlError("still on it")

    def answer(box):
        asked.append((box.text(), box.textFormat()))
        return QMessageBox.StandardButton.Yes

    monkeypatch.setattr(players, "ban", ban)
    monkeypatch.setattr(players, "kick", kick)
    monkeypatch.setattr(QMessageBox, "exec", answer)
    assert window.players_button.isHidden()
    processes.append((5, [SERVER]))
    window.poll()
    window.players_button.click()
    dialog = window.players_dialog
    assert "Reading" in dialog.note.text() and not dialog.refresh_button.isEnabled()
    wait_until(lambda: dialog.ready)
    assert dialog.table.rowCount() == 2 and "2 players" in dialog.note.text()
    assert not dialog.kick_button.isEnabled() and not dialog.ban_button.isEnabled()
    dialog.table.selectRow(0)
    dialog.minutes.setValue(30)
    dialog.ban_button.click()
    assert "<b>Anna</b>" in asked[0][0] and "for 30 min?" in asked[0][0]
    assert "stops being Admin" in asked[0][0] and asked[0][1] == Qt.TextFormat.PlainText
    wait_until(lambda: dialog.ready)
    assert done == [(anna, "suspended", 30)]
    assert dialog.table.rowCount() == 1 and "1 player," in dialog.note.text()
    assert not dialog.kick_button.isEnabled()  # nobody is chosen now
    typed = []
    monkeypatch.setattr(control, "send", lambda _, text: typed.append(text) or "role set to vip")
    monkeypatch.setattr(players, "read", lambda folder: [ben])
    dialog.table.selectRow(0)
    assert dialog.role.currentText() == "No role"
    dialog.role.setCurrentText("VIP")
    dialog.role_button.click()
    wait_until(lambda: dialog.ready)
    assert typed == [f"role {ben.steam_id},vip"]
    dialog.table.selectRow(0)
    dialog.kick_button.click()
    wait_until(lambda: dialog.ready)
    assert errors == ["still on it"]
    assert dialog.player() == ben  # the list and the choice stay
    dialog.reject()
    window.show_players(dialog, [anna], "")
    assert dialog.table.rowCount() == 1


def test_unban_while_running(window, processes, save_dir, errors, monkeypatch):
    roles, typed = window.roles, []
    for number, permanent in ((1, True), (2, False)):
        roles.ban_id.setText(str(ID + number))
        roles.permanent.setChecked(permanent)
        roles.ban_add.click()
    roles.file.bans[1]["unban time point"] = 1000  # over
    window.save_button.click()
    before = (save_dir / "server_privilege.sprv").read_bytes()
    monkeypatch.setattr(control, "send", lambda _, text: typed.append(text) or "")
    processes.append((5, [SERVER]))
    window.poll()
    assert roles.ban_remove.text() == "Unban" and not roles.ban_remove.isEnabled()
    roles.bans.selectRow(1)
    assert not roles.ban_remove.isEnabled()
    roles.bans.selectRow(0)
    assert roles.ban_remove.isEnabled()
    roles.ban_remove.click()
    wait_until(lambda: errors)
    assert typed == [f"pardon {ID + 1}"] and "did not unban" in errors[0]
    assert (save_dir / "server_privilege.sprv").read_bytes() == before  # the server writes it
    processes.clear()
    window.poll()
    assert roles.ban_remove.text() == "Remove"


def test_roles_and_bans_while_running(window, processes, save_dir, errors, monkeypatch):
    roles, typed = window.roles, []
    roles.role_id.setText(str(ID))
    roles.role_add.click()
    window.save_button.click()
    before = (save_dir / "server_privilege.sprv").read_bytes()

    def send(folder, text):
        typed.append(text)
        return "x role set to y" if text.startswith("role") else "Ban ignored."

    monkeypatch.setattr(control, "send", send)
    processes.append((5, [SERVER]))
    window.poll()
    roles.role_id.setText(str(ID + 1))
    roles.role.setCurrentText("Moderator")
    roles.role_add.click()
    wait_until(lambda: typed == [f"role {ID + 1},moderator"])
    roles.roles.selectRow(0)
    roles.role_remove.click()
    wait_until(lambda: typed[1:] == [f"role {ID},default"])
    roles.ban_id.setText(str(ID + 2))
    roles.minutes.setValue(30)
    roles.ban_add.click()
    wait_until(lambda: errors)
    assert typed[2:] == [f"ban {ID + 2},30"] and "stricter ban" in errors[0]
    assert not window.dirty  # the server writes the file
    assert (save_dir / "server_privilege.sprv").read_bytes() == before


def test_tooltips_say_what_an_option_does(window, editing):
    checks = [*window.server.flags.values(), *editing.loops_page.editor.flags.values()]
    assert all(check.toolTip() and "flag" not in check.toolTip() for check in checks)
    assert "vote" in window.server.voting.toolTip()


def test_server_and_save_folder_appear(library, processes, monkeypatch):
    """Steam installs the server, and its first start makes the save folder."""
    server = library / "steamapps/common/Wreckfest 2 Dedicated Server"
    manifest = library / "steamapps/appmanifest_3519390.acf"
    text = manifest.read_text("utf-8")
    manifest.unlink()
    (server / "Wreckfest2.exe").unlink()
    opened = []
    monkeypatch.setattr(
        "wf2_servergui.ui.main_window.QDesktopServices.openUrl",
        lambda url: not opened.append(url.toString()),
    )
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.timer.stop()
    window.show()
    app.processEvents()
    assert "server was not found" in window.notice.text()
    window.install_button.click()
    assert opened == ["steam://install/3519390"]
    manifest.write_text(text, "utf-8")
    window.poll()
    assert window.server_dir is None  # still downloading
    (server / "Wreckfest2.exe").touch()
    window.poll()
    assert window.server_dir == server and window.install_button.isHidden()
    assert "save folder was not found" in window.notice.text()
    folder = platform.local_appdata(server, steam.SERVER_APP) / "Wreckfest 2"
    folder.mkdir(parents=True)
    shutil.copy(FIXTURE, folder)
    window.poll()
    assert window.server.name.text() == "Test Server"
    window.hide()
    window.deleteLater()


def test_chosen_folder_without_the_server(window, library, tmp_path):
    edit = window.settings.edits["server_dir"]
    edit.setText(str(tmp_path))
    assert "Clear that field" in window.notice.text()
    assert window.install_button.isHidden()  # Steam has it
    assert "no Wreckfest2.exe" in window.changes.text() and not window.save_button.isEnabled()
    (library / "steamapps/appmanifest_3519390.acf").unlink()
    window.refresh()
    assert "choose another folder" in window.notice.text()
    assert not window.install_button.isHidden()


def test_steam_that_does_not_open(window, errors, monkeypatch):
    monkeypatch.setattr(
        "wf2_servergui.ui.main_window.QDesktopServices.openUrl", lambda url: False
    )
    window.install_server()
    assert "Library" in errors[0]


def test_reachable(window, save_dir, processes):
    window.config.net["log file name"] = "server.log"
    window.config.save(lambda: False)
    window.reload()
    time = "27-12-2026 22:12:17.516: "
    log = save_dir / "server.log"
    start = f"{time}--- Server log started ---\n"
    log.write_text(f"{start}{time}Server is reachable from public network.\n", "utf-8")
    window.poll()
    assert "Reachable" not in window.state.text()  # not running
    processes.append((5, [SERVER, "--server"]))
    window.poll()
    assert "Reachable" not in window.state.text()  # that was the last start
    with log.open("a", encoding="utf-8") as file:
        file.write(f"{start}{time}Server is reachable from public network.\n")
    window.poll()
    assert "Reachable from the internet" in window.state.text()
    with log.open("a", encoding="utf-8") as file:
        file.write(f"{start}{time}Server address set to: 192.0.2.1:30100\n")
    window.poll()
    assert "Reachable" not in window.state.text()
    assert "UDP port 30100" in window.news.text()
    window.config.net["public address"] = "name.example.com:12345"
    window.refresh()
    assert "public address" in window.news.text()


def test_install_without_steam(library, processes, monkeypatch, tmp_path):
    (library / "steamapps/appmanifest_3519390.acf").unlink()
    monkeypatch.setattr(steamcmd, "AVAILABLE", True)
    monkeypatch.setattr(
        "wf2_servergui.ui.main_window.QFileDialog.getExistingDirectory",
        lambda *_: str(tmp_path / "games"),
    )
    results = [control.ControlError("no network"), None, control.ControlError("busy")]

    def install(server, progress):
        progress("42")
        if error := results.pop(0):
            raise error
        server.mkdir(parents=True)
        (server / "Wreckfest2.exe").touch()
        steamcmd.program(server).parent.mkdir()
        steamcmd.program(server).touch()
        return server

    monkeypatch.setattr(steamcmd, "install", install)
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.timer.stop()
    errors = []
    monkeypatch.setattr(window, "show_error", lambda title, text: errors.append(f"{title}: {text}"))
    window.show()
    app.processEvents()
    assert window.settings.update_button.isHidden()
    assert "one of the buttons" in window.notice.text()
    window.no_steam_button.click()
    assert "Downloading" in window.notice.text() and window.no_steam_button.isHidden()
    assert not window.start_button.isEnabled()
    wait_until(lambda: errors)
    assert window.progress == "42"
    assert errors == ["Not installed: no network"] and not window.no_steam_button.isHidden()
    window.no_steam_button.click()
    wait_until(lambda: not window.installing)
    assert window.server_dir == tmp_path / "games" / steamcmd.FOLDER
    assert load_settings().server_dir == str(window.server_dir)
    assert window.no_steam_button.isHidden() and window.start_button.isEnabled()
    assert not window.settings.update_button.isHidden()
    assert "Press Start server" in window.notice.text()
    assert "SteamCMD" not in window.settings.build.text()
    window.settings.update_button.click()
    assert "Updating the server" in window.state.text() and window.downloading.isHidden()
    assert "Downloading" in window.settings.update_text.text()
    wait_until(lambda: len(errors) == 2)
    assert errors[1] == "Not updated: busy"
    steamcmd.program(window.server_dir).unlink()
    window.settings.show_found()
    assert "busy" in window.settings.update_text.text()  # until the next check
    window.check_error = ""
    window.refresh()
    assert "Your own SteamCMD" in window.settings.update_text.text()
    window.hide()
    window.deleteLater()


@pytest.fixture
def valve(window, tmp_path, monkeypatch):
    """Steam's answers about the newest build, and which program was asked."""
    answers, asked = [], []

    def newest_build(program):
        asked.append(program)
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(platform, "cache_dir", lambda: tmp_path / "cache")
    monkeypatch.setattr(steamcmd, "newest_build", newest_build)
    manifest = window.server_dir.parent.parent / "appmanifest_3519390.acf"
    manifest.write_text('"installdir" "Wreckfest 2 Dedicated Server" "buildid" "100"', "utf-8")
    window.reload()
    return answers, asked, manifest


def test_server_update(window, valve, errors, processes, monkeypatch):
    answers, asked, manifest = valve
    window.check_server_build()  # SteamCMD is not there, and nothing is downloaded unasked
    assert not window.checking
    assert "Press Check for updates once" in window.settings.update_text.text()
    replies = [QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, "question", lambda *_: replies.pop(0))
    button = window.settings.check_button
    button.click()
    assert not window.checking and not asked
    answers.append(control.ControlError("no network"))
    button.click()
    text = window.settings.update_text.text
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    assert "Asking Steam" in text() and not button.isEnabled()
    wait_until(lambda: not window.checking)
    assert text() == "Not checked: no network" and button.isEnabled()

    program = steamcmd.checker(window.server_dir)
    program.parent.mkdir(parents=True)
    program.touch()
    answers += ["100", control.ControlError("no network"), "250"]
    button.click()  # without a question now
    wait_until(lambda: not window.checking)
    assert text().startswith("Up to date.") and window.settings.steam_button.isHidden()
    window.check_server_build()
    wait_until(lambda: not window.checking)
    assert text() == "Not checked: no network"  # also when the app opened
    window.check_server_build()
    wait_until(lambda: not window.checking)
    assert "Build 250 is out. Steam installs it" in text() and not errors
    assert window.tabs.tabText(4) == "Settings (update)"
    assert not window.settings.steam_button.isHidden() and window.settings.update_button.isHidden()
    assert not opened  # only the button opens Steam
    window.settings.steam_button.click()
    assert opened == ["steam://open/downloads"]
    processes.append((5, [SERVER]))
    window.poll()
    assert "Stop the server" in text()
    processes.clear()
    manifest.write_text(manifest.read_text("utf-8").replace("100", "250"), "utf-8")
    window.poll()
    assert "no newer build at" in text() and window.build == "250"
    assert window.tabs.tabText(4) == "Settings"


def test_reset(window, save_dir, processes, errors, monkeypatch):
    (save_dir / "server_cup_config.ccnl").write_text('{"cups": []}', "utf-8")
    roles = save_dir / "server_privilege.sprv"
    roles.write_text('{"roles": [], "bans": []}', "utf-8")
    window.reload()
    window.mode.setCurrentIndex(1)
    before = {path.name: path.read_bytes() for path in save_dir.iterdir()}
    replies = [QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, "warning", lambda *_: replies.pop(0))
    button = window.settings.reset_button
    processes.append((5, [SERVER]))
    window.poll()
    assert not button.isEnabled()
    processes.clear()
    window.poll()
    window.server.port.setValue(30200)
    assert not button.isEnabled()
    window.revert_button.click()
    button.click()
    assert {path.name: path.read_bytes() for path in save_dir.iterdir()} == before
    button.click()
    left = {path.name for path in save_dir.iterdir() if path.name != "backups"}
    assert left == {"other.becl", "server_privilege.sprv"} and not errors
    for name in before.keys() - left:
        (backup,) = backups(save_dir, name)
        assert backup.read_bytes() == before[name]
    assert load_settings().mode == "local" and not window.dirty
    assert "is missing" in window.notice.text() and window.start_button.isEnabled()
    assert not button.isEnabled()


@pytest.mark.parametrize("answer", ["Yes", "No", "Cancel"])
def test_export(window, save_dir, tmp_path, monkeypatch, answer):
    button = getattr(QMessageBox.StandardButton, answer)
    target = tmp_path / "out.zip"
    monkeypatch.setattr(QMessageBox, "question", lambda *_: button)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(target), ""))
    (save_dir / "backups").mkdir()
    (save_dir / "backups/server_config.scnf.1.bak").write_text("old", "utf-8")
    (save_dir / "telemetry").mkdir()
    (save_dir / "telemetry/config.json").write_text("{}", "utf-8")
    read = lambda: {p.name: p.read_bytes() for p in save_dir.rglob("*") if p.is_file()}  # noqa: E731
    before = read()
    window.settings.export_button.click()
    assert read() == before
    if answer == "Cancel":
        assert not target.exists()
        return
    with zipfile.ZipFile(target) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    assert all(name.startswith("Wreckfest 2/") for name in files)
    files = {name.removeprefix("Wreckfest 2/"): raw for name, raw in files.items()}
    assert set(files) == {
        "server_config.scnf", "default_loop.becl", "other.becl", "telemetry/config.json"
    }
    assert files["default_loop.becl"] == before["default_loop.becl"]
    expected = stored(save_dir)
    if answer == "No":
        expected["net server config"][0]["password"] = ""
        assert b"dummy" not in files["server_config.scnf"]
    assert json.loads(files["server_config.scnf"]) == expected


def test_export_waits_for_saving(window):
    window.server.port.setValue(30200)
    assert not window.settings.export_button.isEnabled()


def close(notice):
    (cross,) = [b for b in notice.findChildren(QPushButton) if b.text() == "×"]
    cross.click()


def test_closed_notice_comes_back_at_the_next_start(window, processes, monkeypatch):
    reachable = [False]
    monkeypatch.setattr(window.log, "reachable", lambda: reachable[0])
    processes.append((5, [SERVER]))
    window.poll()
    assert not window.unreachable.isHidden()
    close(window.unreachable)
    window.poll()
    assert window.unreachable.isHidden()
    reachable[0] = None  # started again, not known yet
    window.poll()
    reachable[0] = False
    window.poll()
    assert not window.unreachable.isHidden()


def test_only_some_notices_can_be_closed(window):
    rows = (*window.notice.rows, *window.news.rows)
    crosses = {
        row for row in rows for b in row.findChildren(QPushButton) if b.text() == "×"
    }
    assert crosses == {window.unreachable, window.ids_shown}
    window.names_missing = True
    window.refresh()
    close(window.ids_shown)
    window.reload()
    assert window.names_missing and window.ids_shown.isHidden()


def test_new_version_notice(window):
    settings = window.settings
    assert settings.release_button.isHidden()
    window.show_update("9.0", "")
    assert "9.0 is out" in settings.release_text.text() and not settings.release_button.isHidden()
    assert window.tabs.tabText(4) == "Settings (update)"


def test_each_notice_has_its_own_row_and_problems_come_first(window):
    window.names_missing = True
    window.start_errors = ["Problem 1"]
    window.refresh()
    rows = (*window.notice.rows, *window.news.rows)
    shown = [row for row in rows if not row.isHidden()]
    assert [row.objectName() for row in shown] == ["problem", "notice"]
    assert "Problem 1" in shown[0].label.text() and "ids are shown" in shown[1].label.text()


def test_the_foot_says_what_a_running_server_takes(window, processes):
    assert window.changes.text() == "No unsaved changes"
    processes.append((5, [SERVER]))
    window.poll()
    for tab, text in ((0, "grey fields"), (1, "Apply now"), (3, "changes. "), (4, "Stop the")):
        window.tabs.setCurrentIndex(tab)
        assert text in window.changes.text()
    window.tabs.setCurrentIndex(0)
    window.server.name.textEdited.emit("")
    window.server.countdown.setValue(45.5)
    assert "cannot be emptied" in window.changes.text() and "1 more" in window.changes.text()
    assert "whole seconds" in window.changes.toolTip()


def places(window):
    """Where each button, field and list of the open page is."""
    kinds = (QAbstractButton, QAbstractSpinBox, QComboBox, QLineEdit, QAbstractItemView)
    for _ in range(3):  # layouts settle in steps
        QApplication.processEvents()
    page = window.tabs.currentWidget()
    return {
        each: (each.mapTo(window, QPoint(0, 0)), each.width())
        for each in page.findChildren(QWidget)
        if isinstance(each, kinds) and each.isVisible()
        # The + buttons are made again with the list on the left.
        and each.objectName() not in ("plus", "qt_spinbox_lineedit")
    }


@pytest.mark.parametrize("size", [(1080, 760), (720, 540)])
def test_nothing_moves(window, cups, console, processes, errors, monkeypatch, size):
    """While the server starts, while editing, saving and applying, and when news comes."""
    answers, _ = console
    monkeypatch.setattr(window.log, "reachable", lambda: False if processes else None)
    server = list(processes)
    window.resize(*size)

    def same(before, what):
        now = places(window)
        moved = [each for each in before.keys() & now.keys() if before[each] != now[each]]
        assert not moved, f"{what}: {[(before[each], now[each], each) for each in moved]}"

    for tab in range(window.tabs.count()):
        window.tabs.setCurrentIndex(tab)
        processes.clear()
        window.newest_build = window.new_version = ""
        window.poll()
        before = places(window)
        processes.extend(server)
        window.poll()
        if window.tabs.currentWidget() is not window.log:  # its field is at the bottom
            same(before, f"tab {tab}, start and not reachable")
        window.show_update("9.0", "")
        if window.tabs.currentWidget() is not window.log:
            same(before, f"tab {tab}, news")
        now = places(window)
        window.changing = True
        window.refresh()
        same(now, f"tab {tab}, a command")
        window.changing = False
        processes.clear()
        window.new_version = ""
        window.poll()
        same(before, f"tab {tab}, stop")
        assert (window.width(), window.height()) == size
        processes.extend(server)
        window.poll()

    window.tabs.setCurrentWidget(cups)
    page = cups.loops_page
    cups.tree.setCurrentItem(cups.loop_items["default_loop"])
    before = places(window)
    if not page.compact:  # else it is on the page of the settings
        assert page.jump_button.isVisible()
        assert page.jump_button.y() > page.editor.mapTo(page.side, QPoint(0, 0)).y()
    assert page.next_button.parent() is page.navigation
    page.editor.numbers["laps"].setValue(9)
    same(before, "edit")
    page.editor.mode.setCurrentIndex(1)
    page.editor.mode.activated.emit(1)
    same(before, "race type")
    window.save_button.click()
    same(before, "save")
    track = cups.loops["default_loop"].get(0, "track")
    answers.update({"event": f'"eventId": "{track}"', "rules": '"laps": 9'})
    window.apply_button.click()
    same(before, "applying")
    wait_until(lambda: not window.changing)
    same(before, "applied")
    assert not errors
    cups.tree.setCurrentItem(group(window, 1)[0])
    before = places(window)
    cups.cups.set(1, "name", "W" * 47)
    cups.tree.setCurrentItem(group(window, 1)[1])
    same(before, "a long name")
    show_tracks(window)
    before = places(window)
    for row in range(3):
        cups.page.table.selectRow(row)
        same(before, f"track {row}")


def test_window_has_the_name_of_the_app(window):
    assert window.windowTitle() == f"Wreckfest 2 ServerGUI {update.VERSION}"


@pytest.mark.parametrize(
    "tag, found",
    [("v0.1", ""), ("v0.1.0", ""), ("v0.2", "0.2"), ("v0.10", "0.10"), ("v0.0.9", ""),
     ("latest", ""), ("releases", "")],
)
def test_newer_release(monkeypatch, tag, found):
    class Answer:
        url = f"{update.PROJECT}/releases/tag/{tag}"
        __enter__ = lambda self: self  # noqa: E731
        __exit__ = lambda *_: None  # noqa: E731

    monkeypatch.setattr(update, "VERSION", "0.1.0")
    monkeypatch.setattr(update, "urlopen", lambda *_, **__: Answer())
    assert update.newer_release() == found


def test_newer_release_offline(monkeypatch):
    def fail(*_, **__):
        raise OSError("offline")

    monkeypatch.setattr(update, "urlopen", fail)
    assert update.newer_release() is None


def test_hidden_buttons_do_not_widen_the_window(window):
    events = window.events
    row = events.page.top
    assert events.tracks_page.isHidden() and events.cups_page.isHidden()
    unopened = row.minimumSize().width()
    window.tabs.setCurrentWidget(events)
    QApplication.processEvents()
    assert unopened <= row.minimumSize().width()


def test_add_menu_lists_the_loop_in_use_first(window, editing):
    editing.tree.setCurrentItem(editing.loop_items["other"])  # only looked at
    show_tracks(window)
    editing.tracks_page.fill_add_menu()
    texts = [action.text() for action in editing.tracks_page.add_menu.actions()]
    assert texts == ["default_loop (in use)", "other"]


@pytest.mark.skipif(sys.platform == "win32", reason="Proton")
def test_choose_proton(window, library):
    folder = library.parent / "steam/compatibilitytools.d/GE"
    folder.mkdir(parents=True)
    (folder / "proton").touch()
    vdf = '// the display_name key\n"display_name" "GE-Proton 10"\n'
    (folder / "compatibilitytool.vdf").write_text(vdf, "utf-8")
    window.reload()
    proton = window.settings.proton
    assert [proton.itemText(n) for n in range(proton.count())] == [
        "Automatic: not found", "GE-Proton 10"
    ]
    assert not window.dirty
    proton.setCurrentIndex(1)
    window.save_button.click()
    assert load_settings().proton_dir == str(folder) and not window.dirty
    assert proton.currentText() == "GE-Proton 10"
    (folder / "proton").unlink()
    window.reload()
    assert proton.currentText() == str(folder)
    assert "Proton: the chosen version is not installed" in window.settings.problems()


@pytest.mark.parametrize(
    "minutes, text",
    [(1, "1 min"), (60, "1 hour"), (90, "1 h 30 min"), (1111, "18 h 31 min"),
     (1500, "1 d 1 h"), (720, "12 hours"), (1440, "1 day"),
     (1441, "1 d 1 min"), (525599, "364 d 23 h 59 min"), (525600, "365 days"), (0, "0 min")],
)
def test_ban_length(minutes, text):
    assert duration_text(minutes) == text and parse_duration(text) == minutes


@pytest.mark.parametrize(
    "text, minutes",
    [("30", 30), ("2h", 120), (" 7 D ", 10080), ("3 days", 4320), ("", None), ("2 weeks", 20160),
     ("-5", None), ("1.5 h", 90), ("1,5 days", 2160), ("3 dayz", None),
     ("1 d 6 x", None), ("1 2", None)],
)
def test_typed_ban_length(text, minutes):
    assert parse_duration(text) == minutes


def test_ban_length_steps(window):
    box = DurationBox()
    box.setRange(1, 525600)
    seen = []
    box.setValue(50)
    for step in (1, 1, 1, -1, -1, -1, -10):
        box.stepBy(step)
        seen.append(box.value())
    assert seen == [60, 120, 180, 120, 60, 50, 1]
    box.setValue(1440)
    box.stepBy(1)
    assert box.text() == "2 days"
    box.stepBy(-1)
    box.stepBy(-1)
    assert box.text() == "23 hours"


def test_type_a_ban_length_on_the_server_tab(window, save_dir):
    _, section, key, *_ = next(f for f in window.server.fields if isinstance(f[0], DurationBox))
    box = next(f[0] for f in window.server.fields if isinstance(f[0], DurationBox))
    before = window.server.values(section)[key]
    assert box.text() == duration_text(before) and not window.dirty
    box.lineEdit().clear()
    QTest.keyClicks(box.lineEdit(), "3 days")
    assert window.server.values(section)[key] == 4320
    window.save_button.click()
    assert stored(save_dir)["game server config"][0][section][0][key] == 4320


def test_mode_is_hidden_while_the_server_runs(window, processes):
    assert not window.mode.isHidden()
    processes.append((5, [SERVER]))
    window.poll()
    assert window.mode.isHidden()


def enter(box, text):
    box.lineEdit().selectAll()
    QTest.keyClick(box.lineEdit(), Qt.Key.Key_Backspace)
    QTest.keyClicks(box.lineEdit(), text)
    QTest.keyClick(box.lineEdit(), Qt.Key.Key_Return)


@pytest.mark.parametrize(
    "text, shown",
    [("400 days", "365 days"), ("0", "1 min"), ("3 dayz", "2 days"), ("abc", "2 days"),
     ("", "2 days"), ("1.5 days", "1 d 12 h"), ("18h31min", "18 h 31 min"),
     ("1 d 6", "1 d 6 min"), ("400 d 1 h", "365 days"),
     ("9" * 20, "365 days"), ("7 weeks", "49 days")],
)
def test_ban_length_is_never_half_of_what_was_typed(window, text, shown):
    box = window.server.fields[-1][0]
    assert isinstance(box, DurationBox)
    box.setValue(2880)
    enter(box, text)
    assert box.text() == shown and box.value() == parse_duration(shown)


@pytest.mark.parametrize("text", ["45.5", "45,5"])
@pytest.mark.parametrize("language", [QLocale.Language.Finnish, QLocale.Language.English])
def test_decimal_seconds(window, text, language):
    box = window.server.countdown
    box.setLocale(QLocale(language))
    enter(box, text)
    assert box.value() == 45.5


@pytest.mark.parametrize("points", [10, 18])  # the font's size: Windows has wider fonts
def test_long_name_does_not_widen_the_window(window, editing, points):
    def width():
        for _ in range(20):  # the layouts pass a new size on one by one
            QApplication.processEvents()
        return window.minimumSizeHint().width(), window.width()

    window.setStyleSheet(f"* {{ font-size: {points}pt }}")
    window.tabs.setCurrentWidget(editing)
    window.resize(2000, 900)  # else a large font gets the small window's layout
    before = width()
    editing.page.title.setText("long name " * 50)
    assert editing.page.title.isVisible() and width() == before


def test_every_page_fits_the_first_window(window, cups, styled):
    """Opening a page must not make the window grow."""
    size = window.size()
    for tab in range(window.tabs.count()):
        window.tabs.setCurrentIndex(tab)
        for _ in range(20):
            QApplication.processEvents()
        assert window.size() == size, window.tabs.tabText(tab)


def test_number_buttons_are_side_by_side(window, styled):
    """The style sheet places them: plus at the right edge, minus beside it."""
    box = window.server.port
    QApplication.processEvents()
    before, middle = box.value(), box.height() // 2
    for from_right, value in ((12, before + 1), (34, before), (34, before - 1)):
        place = QPoint(box.width() - from_right, middle)
        QTest.mouseClick(box, Qt.MouseButton.LeftButton, pos=place)
        assert box.value() == value


def test_nothing_is_selected_when_tracks_open(window, editing):
    loop = editing.loops_page.loop()
    for _ in range(10):
        loop.duplicate(0)
    editing.edited()
    editing.page.table.selectRow(12)
    editing.tree.setCurrentItem(editing.find("group Tracks"))
    assert editing.tracks_page.selected_tracks() == []
    assert editing.tracks_page.add_button.text() == "Add all to"


def test_loop_name_that_windows_refuses(tmp_path):
    with pytest.raises(ValueError, match="Windows"):
        create_loop(tmp_path, "Con")


def wheel(widget, notches):
    """Through the window, as a real mouse does it: only then do the parents get it too."""
    window = widget.window()
    where = widget.mapTo(window, QPointF(widget.rect().center()))
    QTest.wheelEvent(window.windowHandle(), where, QPoint(0, 120 * notches))
    QApplication.processEvents()


def test_wheel_changes_only_a_clicked_field(window):
    window.server.name.setFocus()
    box = window.server.fields[-1][0]
    before = box.value()
    mode = window.mode.currentIndex()
    for notches in (1, -1):
        wheel(box, notches)
        wheel(window.mode, notches)
        assert box.value() == before and window.mode.currentIndex() == mode
    assert not box.hasFocus() and not window.mode.hasFocus()
    window.server_page.ensureWidgetVisible(box)
    QTest.mouseClick(box.lineEdit(), Qt.MouseButton.LeftButton)
    box.setValue(1111)
    wheel(box.lineEdit(), 1)
    assert box.text() == "19 hours"


def test_wheel_over_a_field_scrolls_the_page(window):
    window.resize(window.minimumSizeHint())
    QApplication.processEvents()
    box = window.server.port
    before = box.value()
    area = box.parentWidget()
    while not isinstance(area, QScrollArea):
        area = area.parentWidget()
    bar = area.verticalScrollBar()
    assert bar.maximum() > 0
    bar.setValue(0)
    window.server.name.setFocus()
    assert not box.visibleRegion().isEmpty()
    wheel(box, -1)
    assert bar.value() > 0 and box.value() == before


def test_dialogs_guard_the_wheel(window):
    dialogs = [
        PlayersDialog(window), RaceDialog(window), PointsDialog(window, [1]),
        CarsDialog(window, None, {}, False),
    ]
    for root in (window, *dialogs):
        for field in (*root.findChildren(QAbstractSpinBox), *root.findChildren(QComboBox)):
            assert field.focusPolicy() == Qt.FocusPolicy.StrongFocus


def test_note_when_only_class_a_is_allowed(window, editing):
    editor = editing.loops_page.editor
    for flag in ("disable class b", "disable class c"):
        editor.classes[flag].click()
        assert editor.class_note.isHidden()
    editor.classes["disable class d"].click()
    assert not editor.class_note.isHidden()
    editing.loops_page.loop().strict = False  # another server build
    editor.show_flags()
    assert editor.class_note.isHidden()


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


def answer_with(monkeypatch, name):
    """Press this button in the question about the cups, and note which were there."""
    offered = []

    def run(box):
        buttons = {button.text().replace("&", ""): button for button in box.buttons()}
        offered.append(list(buttons))
        buttons[name].click()

    monkeypatch.setattr(QMessageBox, "exec", run)
    return offered


def test_import_loops(window, editing, save_dir, chosen, monkeypatch):
    files, folder, messages = chosen
    before = (save_dir / "default_loop.becl").read_bytes()
    good = {"events": [{"level": [{"level id": "track01_1"}]}, {"level": [{"level id": "mod"}]}]}
    for name in ("My loop.becl", "default_loop.becl"):
        (folder / name).write_text(json.dumps(good), "utf-8")
    (folder / "bad.becl").write_text("no", "utf-8")
    editing.tree.setCurrentItem(group_item(window, 0))
    button = editing.loops_page.import_button
    assert shown(button, editing)
    button.click()  # nothing chosen
    assert not messages
    files += [folder / "My loop.becl", folder / "bad.becl", folder / "default_loop.becl"]
    asked = []
    monkeypatch.setattr(
        QInputDialog, "getText", lambda *_, text: asked.append(text) or (" friend ", True)
    )
    button.click()
    assert asked == ["default_loop_2"] and editing.loops_page.shown_loop == "friend"
    assert not shown(button, editing)
    names = {"default_loop", "My_loop", "friend"}
    assert names <= set(editing.loop_items)
    for name in ("My_loop", "friend"):
        assert json.loads((save_dir / f"{name}.becl").read_text("utf-8")) == good
    assert (save_dir / "default_loop.becl").read_bytes() == before and not window.dirty
    (message,) = messages
    assert "bad.becl was not imported" in message and message.count("not found: mod") == 2


def test_import_cups(window, cups, save_dir, chosen, monkeypatch):
    files, folder, messages = chosen
    cup_file = save_dir / "server_cup_config.ccnl"
    before = cup_file.read_bytes()
    entries = [{"cup name": "Theirs", "event loop": "fast.becl"},
               {"cup name": "Lost", "event loop": "gone.becl"}]
    (folder / "friend.ccnl").write_text(json.dumps({"cups": entries}), "utf-8")
    (folder / "fast.becl").write_text('{"events": []}', "utf-8")
    files.append(folder / "friend.ccnl")
    button = cups.cups_page.import_button
    cups.tree.setCurrentItem(group_item(window, 1))
    answer_with(monkeypatch, "Cancel")
    button.click()
    assert len(cups.cups.items) == 2 and not window.dirty and not messages
    assert not (save_dir / "fast.becl").exists()

    offered = answer_with(monkeypatch, "Add to mine")
    button.click()
    assert set(offered[0]) == {"Add to mine", "Replace mine", "Cancel"}
    assert [cup["cup name"] for cup in cups.cups.items] == ["One", "Two", "Theirs", "Lost"]
    assert cups.cups_page.shown_cup == 2 and "fast" in cups.loop_items and window.dirty
    assert "gone.becl" in messages[0] and cup_file.read_bytes() == before
    window.revert_button.click()
    assert len(cups.cups.items) == 2 and (save_dir / "fast.becl").exists()

    cups.tree.setCurrentItem(group_item(window, 1))
    answer_with(monkeypatch, "Replace mine")
    button.click()
    window.save_button.click()
    saved = json.loads(cup_file.read_text("utf-8"))["cups"]
    assert [cup["cup name"] for cup in saved] == ["Theirs", "Lost"] and not window.dirty

    many = [{"cup name": str(n), "event loop": "fast.becl"} for n in range(MAX_CUPS)]
    (folder / "friend.ccnl").write_text(json.dumps({"cups": many}), "utf-8")
    offered = answer_with(monkeypatch, "Cancel")
    cups.tree.setCurrentItem(group_item(window, 1))
    button.click()
    assert "Add to mine" not in offered[0] and len(offered[0]) == 2


def test_import_loops_and_cups_together(window, cups, save_dir, chosen, monkeypatch):
    files, folder, _ = chosen
    (save_dir / "fast.becl").write_text('{"events": []}', "utf-8")
    window.reload()
    race = {"level": [{"level id": "track01_1"}]}
    (folder / "fast.becl").write_text(json.dumps({"events": [race]}), "utf-8")
    entry = {"cup name": "Theirs", "event loop": "fast.becl"}
    (folder / "friend.ccnl").write_text(json.dumps({"cups": [entry]}), "utf-8")
    files += [folder / "friend.ccnl", folder / "fast.becl"]
    monkeypatch.setattr(QInputDialog, "getText", lambda *_, text: ("theirs", True))
    answer_with(monkeypatch, "Add to mine")
    window.events.import_files()
    events = window.events
    assert events.cups.get(2, "loop") == "theirs.becl" and "fast_2" not in events.loop_items


def test_end_race(window, console, errors, monkeypatch):
    answers, typed = console
    replies = [QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, "warning", lambda *_: replies.pop(0))
    answers["race_end"] = "Command 'race_end' can't be executed: Race not started!"
    window.race_button.click()
    wait_until(lambda: errors)  # the fake server says nothing about the race
    dialog = window.race_dialog = RaceDialog(window)
    dialog.end_race.connect(lambda: window.change(["race_end"], {}))
    dialog.open()
    dialog.end_button.click()
    assert "race_end" not in typed and dialog.isVisible()
    dialog.end_button.click()
    wait_until(lambda: len(errors) == 2)
    assert typed[-1] == "race_end" and "Race not started" in errors[1] and not dialog.isVisible()


@pytest.fixture
def reporter(window, monkeypatch, capsys):
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    found = ErrorReporter(window.about)
    found.install()
    return found


def test_unexpected_error(window, reporter, processes, errors, monkeypatch):
    window.config.net["password"] = "hunter2"

    def broken():
        raise KeyError("hunter2 76561200000000011")

    for _ in range(3):  # the same one, as from the poll
        QTimer.singleShot(0, broken)
    wait_until(lambda: reporter.window)
    text = reporter.window.text.toPlainText()
    assert "KeyError" in text and "in broken" in text and "Server running: False" in text
    assert "hunter2" not in text and "7656119" not in text and "76561200000000011" not in text
    reporter.window.copy_button.click()
    assert QApplication.clipboard().text() == text
    reporter.window.close()
    wait_until(lambda: reporter.window is None)
    QTimer.singleShot(0, broken)
    wait_until(lambda: True)
    QApplication.processEvents()
    assert reporter.window is None  # it was shown already

    def update(_):  # in another thread
        raise RuntimeError("from the background")

    monkeypatch.setattr(steamcmd, "newest_build", update)
    window.find_newest_build()
    wait_until(lambda: reporter.window)
    assert "from the background" in reporter.window.text.toPlainText()
    assert not window.checking
    reporter.window.close()
    wait_until(lambda: reporter.window is None)


def test_unreachable_names_this_computer(window, monkeypatch):
    monkeypatch.setattr(network, "local_address", lambda: "192.168.1.5")
    assert window.unreachable_text().endswith("to this computer, 192.168.1.5.")
    monkeypatch.setattr(network, "local_address", lambda: "")
    assert window.unreachable_text().endswith("to this computer.")


def test_a_long_name_in_a_dropdown_ends_in_an_ellipsis(window):
    box = Dropdown(window)
    box.addItems(["Oval", "Scrapyard Waypoint Race"])
    box.resize(130, 30)
    assert box.shown_text() == "Oval"
    box.setCurrentIndex(1)
    assert box.shown_text().endswith("…")
    assert not box.grab().isNull()


def test_cups_from_the_page_and_its_menu(window, cups):
    page = window.events.cups_page
    window.events.tree.setCurrentItem(window.events.cup_group)
    before = len(window.events.cups.items)
    page.new_button.click()
    assert len(window.events.cups.items) == before + 1 and page.shown_cup == before
    name = window.events.cups.get(before, "name")
    assert page.move_actions[-1].isEnabled() and not page.move_actions[1].isEnabled()
    page.move_actions[-1].trigger()
    assert page.shown_cup == before - 1
    assert window.events.cups.get(before - 1, "name") == name
    assert page.move_actions[1].isEnabled()


def test_a_cup_with_too_many_races_is_named(window, cups, save_dir, chosen, monkeypatch):
    files, folder, messages = chosen
    race = {"level": [{"level id": "track01_1"}]}
    for name, count in (("long", 45), ("short", 44)):
        (folder / f"{name}.becl").write_text(json.dumps({"events": [race] * count}), "utf-8")
    entries = [{"cup name": name, "event loop": f"{name}.becl"} for name in ("long", "short")]
    (folder / "two.ccnl").write_text(json.dumps({"cups": entries}), "utf-8")
    files.append(folder / "two.ccnl")
    answer_with(monkeypatch, "Add to mine")
    cups.import_files()
    (message,) = messages
    assert message.startswith("long: ") and "45 races" in message and "short" not in message
    page = cups.cups_page
    assert page.shown_cup == len(cups.cups.items) - 2 and "45 races" in page.text.text()
    cups.tree.setCurrentItem(cups.cup_group.child(page.shown_cup + 1))
    assert not page.text.text()


def key(widget, code, modifier=Qt.KeyboardModifier.NoModifier):
    """To the widget with the focus, as a real key press."""
    widget.window().activateWindow()
    widget.setFocus()
    QApplication.processEvents()
    QTest.keyClick(widget, code, modifier)
    QApplication.processEvents()


def test_keys_in_the_list_of_races(window, editing):
    window.tabs.setCurrentWidget(editing)
    page, keys, shift = editing.loops_page, Qt.Key, Qt.KeyboardModifier.ShiftModifier
    loop = editing.loops["default_loop"]
    tracks = lambda: [event.track for event in loop.rows()]  # noqa: E731
    first = tracks()
    key(page.table, keys.Key_End)
    assert page.selected_races() == [2]
    key(page.table, keys.Key_Home)
    key(page.table, keys.Key_Down, shift)
    assert page.selected_races() == [0, 1]
    assert page.editor.heading.text() == "2 races" and not page.editor.venue.isEnabled()
    assert page.editor.remove_button.isEnabled()
    key(page.table, keys.Key_Down, Qt.KeyboardModifier.AltModifier)
    assert tracks() == first  # only one race moves
    page.editor.duplicate_button.click()
    assert tracks() == [*first[:2], *first[:2], first[2]] and page.selected_races() == [2, 3]
    key(page.table, keys.Key_Delete)
    assert tracks() == first and page.selected_races() == [2]
    assert page.editor.venue.isEnabled() and page.table.hasFocus()
    key(page.table, keys.Key_Backspace)
    assert tracks() == first[:2]
    key(page.table, keys.Key_Return)
    assert page.editor.venue.hasFocus()
    key(page.editor.venue, keys.Key_Escape)
    assert page.table.hasFocus()
    key(page.table, keys.Key_A, Qt.KeyboardModifier.ControlModifier)
    key(page.table, keys.Key_Delete)
    assert not tracks() and page.side.isHidden()
    key(page.table, keys.Key_Delete)
    key(page.table, keys.Key_Return)
    window.revert_button.click()


def test_backspace_in_a_field_removes_no_race(window, editing):
    window.tabs.setCurrentWidget(editing)
    laps = editing.loops_page.editor.numbers["laps"]
    laps.setValue(12)
    laps.selectAll()
    key(laps, Qt.Key.Key_Backspace)
    key(laps, Qt.Key.Key_Delete)
    assert editing.loops_page.table.rowCount() == 3


def test_keys_in_the_list_on_the_left(window, cups, monkeypatch):
    window.tabs.setCurrentWidget(cups)
    asked = []
    monkeypatch.setattr(cups, "confirmed", lambda *texts: asked.append(texts))
    cups.tree.setCurrentItem(cups.loop_items["default_loop"])
    key(cups.tree, Qt.Key.Key_Return)
    assert cups.loops_page.table.hasFocus()
    key(cups.tree, Qt.Key.Key_Delete)
    assert not asked  # a cup uses it
    (window.save_dir / "free.becl").write_text('{"events": []}', "utf-8")
    window.reload()
    cups.tree.setCurrentItem(cups.loop_items["free"])
    key(cups.tree, Qt.Key.Key_Delete)
    assert len(asked) == 1 and "free" in cups.loop_items  # nothing goes without a question
    cups.tree.setCurrentItem(cups.cup_group)
    key(cups.tree, Qt.Key.Key_Delete)
    count = cups.cup_group.childCount()
    assert len(asked) == 1 and count
    cups.tree.setCurrentItem(cups.cup_group.child(0))
    key(cups.tree, Qt.Key.Key_Return)
    assert cups.cups_page.editor.lines["name"].hasFocus()
    key(cups.cups_page.editor.lines["name"], Qt.Key.Key_Backspace)
    assert cups.cup_group.childCount() == count
    key(cups.cups_page.editor.lines["name"], Qt.Key.Key_Escape)
    assert cups.tree.hasFocus()
    key(cups.tree, Qt.Key.Key_Backspace)
    assert cups.cup_group.childCount() == count - 1
    window.revert_button.click()


def test_list_of_keys(window):
    key(window.tabs, Qt.Key.Key_F1)
    assert window.keys_dialog.isVisible()
    key(window.keys_dialog, Qt.Key.Key_Escape)
    assert not window.keys_dialog.isVisible()
    window.settings.keys_button.click()
    assert window.keys_dialog.isVisible()
    window.keys_dialog.close()


def names(menu):
    menu.aboutToShow.emit()
    return [action.text() for action in menu.actions() if not action.isSeparator()]


def choose(menu, name):
    menu.aboutToShow.emit()
    next(action for action in menu.actions() if action.text() == name).trigger()


def test_presets_of_a_race(window, editing, monkeypatch, errors):
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: (" Hard & fast ", True))
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Yes)
    editor, loop = editing.loops_page.editor, editing.loops["default_loop"]
    assert names(editor.presets) == ["Default", "Save as preset…"]
    track = loop.get(0, "track")
    editor.numbers["bots"].setValue(3)
    editor.numbers["laps"].setValue(7)
    loop.set_cars(0, ONLY, {"bus"})
    loop.set(0, "flags", "disable tuning | new thing")
    choose(editor.presets, "Save as preset…")
    assert "Preset Hard & fast is saved: 7 laps" in window.changes.text()
    choose(editor.presets, "Default")
    assert loop.get(0, "bots") == 8 and loop.get(0, "laps") == 3 and loop.cars(0) == (ALL, set())
    assert "new thing" in loop.get(0, "flags") and "tuning" not in loop.get(0, "flags")
    editing.loops_page.table.selectRow(1)
    other = loop.get(1, "track")
    choose(editor.presets, "Hard && fast")
    assert loop.get(1, "bots") == 3 and loop.cars(1) == (ONLY, {"bus"})
    assert editor.numbers["bots"].value() == 3 and "disable tuning" in loop.get(1, "flags")
    assert (loop.get(0, "track"), loop.get(1, "track")) == (track, other)
    assert loop.get(1, "laps") == 7
    assert "Hard & fast is used here: 7 laps" in window.changes.text()
    assert "3 bots" in window.changes.toolTip() and "only bus" in window.changes.toolTip()
    editor.presets.aboutToShow.emit()
    editor.presets.remove_menu.actions()[0].trigger()
    assert names(editor.presets) == ["Default", "Save as preset…"] and not errors
    window.revert_button.click()


def test_presets_of_points_and_cars(window, monkeypatch):
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("Mine", True))
    dialog = PointsDialog(window, [5, 4])
    choose(dialog.presets, "Save as preset…")
    choose(dialog.presets, "Default")
    assert dialog.points()[0] == 30
    choose(PointsDialog(window, [1]).presets, "Default")
    choose(dialog.presets, "Mine")
    assert dialog.points()[:3] == [5, 4, 0]
    dialog = CarsDialog(window, (ONLY, {"bus"}), {"bus": "Bus", "car01": "Slayer"})
    assert names(dialog.presets) == ["Default", "Save as preset…"]  # those of the points are apart
    choose(dialog.presets, "Save as preset…")
    choose(dialog.presets, "Default")
    assert dialog.box.rules() == (ALL, set())
    choose(dialog.presets, "Mine")
    assert dialog.box.rules() == (ONLY, {"bus"})


def test_the_preset_in_use_is_named(window, editing, monkeypatch):
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("Mine & yours", True))
    dialog = PointsDialog(window, [50, 20])
    button = next(each for each in dialog.findChildren(QPushButton) if each.menu())
    width = button.width()
    assert button.text() == "Presets"
    choose(dialog.presets, "Save as preset…")
    assert button.text() == "Preset: Mine && yours" and button.toolTip() == "Mine & yours"
    dialog.presets.aboutToShow.emit()
    ticked = [action.text() for action in dialog.presets.actions() if action.isChecked()]
    assert ticked == ["Mine && yours"]
    dialog.boxes[1].setValue(21)
    assert button.text() == "Presets"
    choose(dialog.presets, "Default")
    assert button.text() == "Preset: Default" and button.width() == width
    dialog = CarsDialog(window, (ALL, set()), {"bus": "Bus"})
    button = next(each for each in dialog.findChildren(QPushButton) if each.menu())
    assert button.text() == "Preset: Default"
    dialog.box.rule.setCurrentIndex(dialog.box.rule.findData(ONLY))
    dialog.box.cars.item(0).setCheckState(Qt.CheckState.Checked)
    assert button.text() == "Presets"

    editor = editing.loops_page.editor
    choose(editor.presets, "Default")
    editor.more_button.menu().aboutToShow.emit()
    assert editor.presets.title() == "Preset: Default"
    editor.numbers["bots"].setValue(3)
    editor.more_button.menu().aboutToShow.emit()
    assert editor.presets.title() == "Presets"
    window.revert_button.click()


@pytest.mark.parametrize(
    "kind, preset, now, found",
    [
        ("points", [5, 4], [5, 4, 0, 0], True),
        ("points", [5, 4], [5, 0, 4], False),
        ("cars", (ALL, set()), (ALL, {"bus"}), True),
        ("cars", (ONLY, {"bus"}), (EXCEPT, {"bus"}), False),
        ("race", {"damage": ""}, {"damage": "normal", "bots": 1}, True),
        ("race", {"flags": ""}, {"flags": "new thing"}, True),
        ("race", {"flags": ""}, {"flags": "disable tuning"}, False),
        ("race", {"bots": 1}, {}, False),
    ],
)
def test_same_preset(kind, preset, now, found):
    assert presets.same(kind, preset, now) == found


def test_the_note_of_the_current_race_is_whole(window, styled):
    """Also if the window needs more than two thirds of the screen, as here with a long note."""
    dialog = RaceDialog(window)
    note = next(label for label in dialog.findChildren(QLabel) if label.wordWrap())
    note.setText("word " * 300)
    assert dialog.layout().totalSizeHint().height() > window.screen().size().height() * 2 / 3
    dialog.show()
    QApplication.processEvents()
    assert note.height() >= note.heightForWidth(note.width())


def test_preset_names_on_buttons_and_in_the_list(window, cups, monkeypatch):
    events, page = window.events, window.events.loops_page
    events.tree.setCurrentItem(events.loop_items["default_loop"])
    editor, loop, table = page.editor, page.loop(), page.table

    def rules():
        return table.item(0, 1).data(RULES)

    loop.set_cars(0, EXCEPT, {"bus", "van"})
    loop.set(0, "flags", "disable tuning")
    events.edited()
    page.select_race()
    before = rules()
    assert "2 cars banned" in before and editor.cars_button.text() == "All but 2 cars…"
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("Slow & old", True))
    dialog = CarsDialog(window, loop.cars(0), {"bus": "Bus", "van": "Van"})
    choose(dialog.presets, "Save as preset…")  # shows at once, also behind the window
    assert editor.cars_button.text() == "Slow && old…"
    assert "All but 2 cars" in editor.cars_button.toolTip()
    assert rules() == before.replace("2 cars banned", "Slow & old")
    assert "2 cars banned" in table.item(0, 1).toolTip()

    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("Friday", True))
    choose(editor.presets, "Save as preset…")
    assert rules().startswith("Friday: Slow & old")
    editor.numbers["bots"].setValue(editor.numbers["bots"].value() + 1)
    assert rules().startswith("Slow & old")
    choose(editor.presets, "Default")
    assert rules() == "" and editor.cars_button.text() == "All cars…"
    window.revert_button.click()

    presets.save("points", "Winner takes it all and nobody else gets any", [50])
    window.events.tree.setCurrentItem(window.events.cup_group.child(0))
    cup = window.events.cups_page.editor
    assert cup.points_button.text() == "Edit…"
    window.events.cups.set_points(0, [50, 0])
    cup.show_names()
    assert cup.points_button.text().startswith("Winner takes") and cup.points_button.width() < 200
    assert cup.points_button.geometry().right() < cup.points_part.width()
    window.revert_button.click()


def test_preset_name_for_the_rules_of_the_generator(window, editing):
    presets.save("race", "No tuning", presets.RULES | {"flags": "disable tuning", "laps": 9})
    presets.save("race", "Long", presets.RULES | {"laps": 50})
    dialog = GeneratorDialog(editing, Plan())
    assert dialog.rules.text() == "Usual…"  # Long differs only in what is not in these rules
    dialog.plan.common["flags"] = "disable tuning"
    dialog.show_rules()
    assert dialog.rules.text() == "No tuning…"


def test_a_long_name_is_whole_in_the_opened_dropdown(window, editing, styled):
    combo = editing.loops_page.editor.track
    combo.addItem("A layout with a name that is much longer than its field")
    combo.setFixedWidth(120)
    combo.showPopup()
    QApplication.processEvents()
    assert combo.view().viewport().width() >= combo.view().sizeHintForColumn(0) > combo.width()
    combo.hidePopup()


def test_waypoint_order(editing):
    editing.page.table.selectRow(1)
    page = editing.loops_page
    loop, editor = page.loop(), page.editor
    shown = lambda: [editor.order.itemText(i) for i in range(editor.order.count())]  # noqa: E731
    loop.set(1, "mode", "waypointrace")
    before = json.dumps(loop.data)
    editor.load(loop, 1)
    assert not editor.order_field.isHidden() and editor.runners.isHidden()
    assert shown() == ["Sequential", "Random", "Free"] and editor.order.currentIndex() == 0
    assert json.dumps(loop.data) == before  # showing it writes nothing
    editor.order.setCurrentIndex(1)
    assert loop.items[1]["rules"][0]["collecting order"] == "Collecting Random"
    editor.apply_to_all(("order",))
    assert loop.order(0) == "Collecting Random"
    loop.set(1, "order", "Collecting None")  # the server knows it, but it is not offered
    editor.load(loop, 1)
    assert editor.order.currentText() == "None" and not loop.outside_limits()

    loop.set(1, "mode", "gauntlet")
    editor.load(loop, 1)
    assert editor.order_field.isHidden() and not editor.runners.isHidden()
    loop.set(1, "mode", "bangerrace")
    editor.load(loop, 1)
    assert editor.order_field.isHidden() and editor.runners.isHidden()


@pytest.mark.parametrize("bad", ["", "collecting random", 2])
def test_a_waypoint_order_that_the_server_refuses(editing, bad):
    """The server then reads nothing of the file. The field shows, so that it can be corrected."""
    editing.page.table.selectRow(1)
    loop, editor = editing.loops_page.loop(), editing.loops_page.editor
    loop.set(1, "mode", "bangerrace")
    loop.set(1, "order", bad)
    editor.load(loop, 1)
    assert any("race 2: the server does not know the waypoint" in p for p in loop.problems())
    assert not editor.order_field.isHidden()
    editor.order.setCurrentIndex(0)
    assert not any("waypoint" in p for p in loop.problems())


def test_nothing_moves_with_the_waypoint_order(editing, styled):
    editing.page.table.selectRow(1)
    loop, editor = editing.loops_page.loop(), editing.loops_page.editor
    places = set()
    for mode in ("bangerrace", "gauntlet", "waypointrace"):
        loop.set(1, "mode", mode)
        editor.load(loop, 1)
        QApplication.processEvents()
        places.add((editor.numbers["laps"].mapTo(editor, QPoint(0, 0)).y(), editor.height()))
    assert len(places) == 1


def test_generated_races_have_the_waypoint_order(window, editing):
    dialog = GeneratorDialog(editing, Plan())
    dialog.plan.common["order"] = "Collecting Free"
    dialog.show_rules()
    assert dialog.rules.text() == "Changed…"
    assert dialog.own_text({"order": "Collecting Random"}) == "Waypoints random"


def test_backups_window(window, save_dir, processes, errors, monkeypatch):
    button = window.settings.backups_button
    path = save_dir / "default_loop.becl"
    before = path.read_bytes()
    loop = window.events.loops["default_loop"]
    loop.duplicate(0)
    window.events.edited()
    assert not button.isEnabled()  # unsaved changes would be lost
    window.save()
    processes.append((5, [SERVER]))
    window.poll()
    assert not button.isEnabled() and "Stop" in button.toolTip()
    processes.clear()
    window.poll()
    seen = []

    def choose_first(dialog):
        top = dialog.tree.topLevelItem(0)
        assert not dialog.restore_button.isEnabled()
        dialog.tree.setCurrentItem(top)
        assert not dialog.restore_button.isEnabled()  # a file, not one of its backups
        top.setExpanded(True)
        dialog.tree.setCurrentItem(top.child(0))
        assert dialog.restore_button.isEnabled()
        height = dialog.tree.visualItemRect(top.child(0)).height()
        assert height > dialog.tree.fontMetrics().height() + 4
        seen.append((top.text(0), top.child(0).text(1)))
        return True

    monkeypatch.setattr(BackupsDialog, "exec", choose_first)
    replies = [QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, "question", lambda *_: replies.pop(0))
    button.click()
    assert path.read_bytes() != before
    button.click()
    assert path.read_bytes() == before and not errors
    assert seen[0] == ("default_loop.becl", "1 race")
    assert len(window.events.loops["default_loop"].items) == 1 and not window.dirty
    assert "Restored default_loop.becl" in window.changes.text()


def test_presets_go_out_and_come_in(window, editing, tmp_path, monkeypatch, chosen):
    presets.save("points", "Mine", [3])
    target = tmp_path / "out.zip"
    monkeypatch.setattr(
        QMessageBox, "question", lambda *_: QMessageBox.StandardButton.No
    )
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(target), ""))
    window.export_config()
    with zipfile.ZipFile(target) as archive:
        archive.extractall(tmp_path / "out")
    presets.delete("points", "Mine")
    chosen[0].append(tmp_path / "out/wf2-servergui/presets.json")
    editing.import_files()
    assert presets.read("points") == {"Mine": [3]}
    assert "the preset Mine" in window.changes.text()


def test_enter_adds_a_role(window, save_dir):
    roles = window.roles
    window.tabs.setCurrentWidget(window.roles_page)
    roles.role_id.setText(str(ID))
    key(roles.role_id, Qt.Key.Key_Return)
    assert roles.roles.rowCount() == 1
    roles.roles.selectRow(0)
    key(roles.roles, Qt.Key.Key_Delete)
    assert roles.roles.rowCount() == 0


def test_saving_with_the_keyboard_keeps_the_race(window, editing):
    window.tabs.setCurrentWidget(editing)
    page = editing.loops_page
    page.table.selectRow(1)
    page.editor.numbers["laps"].setValue(9)
    key(page.table, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
    assert not window.dirty and page.selected_races() == [1] and not page.side.isHidden()
    key(page.table, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
    assert page.selected_races() == [1, 2]


def test_nothing_moves_in_the_list_of_cars(window, styled):
    cars = {f"car{number:02}": f"Car {number}" for number in range(30)}
    dialog = CarsDialog(window, (ALL, set()), cars, "A note")
    dialog.show()
    QApplication.processEvents()
    rows = dialog.box.cars

    def state():  # what is at some heights, and not where a row is: asking that corrects Qt
        QApplication.processEvents()
        return rows.height(), rows.item(0).sizeHint().height(), rows.grab().toImage().height()

    before = state()
    assert before[1] >= rows.fontMetrics().height() + 8
    dialog.box.rule.setCurrentIndex(1)
    assert state() == before and "at least one" in dialog.box.note.text()
    rows.item(3).setCheckState(Qt.CheckState.Checked)
    assert state() == before and dialog.box.note.text() == "1 car ticked."
    assert rows.visualItemRect(rows.item(5)).height() == before[1]


def test_a_long_text_on_a_button_ends_in_an_ellipsis(window, editing, styled):
    window.tabs.setCurrentWidget(editing)
    QApplication.processEvents()
    button = editing.loops_page.editor.cars_button
    button.setText("No upgrades, No car resets, No tuning, On-board view only…")
    assert button.shown_text().startswith("No upgrades") and button.shown_text().endswith("…")
    assert len(button.shown_text()) < len(button.text())
    button.setText("Bus")
    assert button.shown_text() == "Bus"


def test_apply_saves_first(window, cups, console, processes, errors, save_dir, monkeypatch):
    """A removed cup that was not saved yet came back as an error of the server."""
    read = []

    def change(folder, commands, wanted, answered):
        read.append([cup["cup name"] for cup in saved_cups(save_dir)])
        return dict(wanted)

    monkeypatch.setattr(live, "change", change)
    window.tabs.setCurrentWidget(cups)
    cups.cups.set(0, "name", "Broken")
    cups.cups_page.cup_edited()
    window.save_button.click()
    assert not window.apply_button.isHidden()
    cups.tree.setCurrentItem(cups.cup_group.child(0))
    cups.cups_page.remove()
    assert window.dirty and window.apply_button.isEnabled()
    window.apply_button.click()
    wait_until(lambda: not window.changing)
    assert read == [["Two"]] and not window.dirty and window.apply_button.isHidden()

    cups.cups.set(0, "name", "Three")
    cups.cups_page.cup_edited()
    window.save_button.click()
    cups.cups_page.new_cup()  # it has no event loop, so it cannot be saved
    assert not window.apply_button.isEnabled() and "no races yet" in window.apply_button.toolTip()
    window.revert_button.click()
    window.server.port.setValue(30333)
    assert not window.apply_button.isEnabled() or not window.dirty
    assert not errors


def test_a_cup_without_races_is_named(window, cups, save_dir):
    (save_dir / "none.becl").write_text('{"events": []}', "utf-8")
    window.tabs.setCurrentWidget(cups)
    cups.tree.setCurrentItem(cups.cup_group.child(0))
    cups.cups.set(0, "loop", "none.becl")
    cups.cups_page.cup_edited()
    assert "has no races" in cups.cups_page.text.text()
    (save_dir / "none.becl").write_text("no", "utf-8")
    cups.cups_page.cup_edited()
    assert "cannot be read" in cups.cups_page.text.text()
    window.revert_button.click()


@pytest.mark.parametrize("times", [1.5, 2])
def test_a_larger_text_size_while_the_app_is_open(window, cups, styled, times):
    app = QApplication.instance()
    old, font = app.font(), app.font()
    page, table = cups.loops_page, cups.loops_page.table
    window.resize(1080, 760)
    window.tabs.setCurrentWidget(cups)
    cups.tree.setCurrentItem(cups.loop_items["default_loop"])
    QApplication.processEvents()

    def sizes():
        for _ in range(5):
            QApplication.processEvents()
        return {
            "row": table.rowHeight(0),
            "plus": cups.new_cup_button.width(),
            "entry": cups.tree.visualItemRect(cups.cup_group).height(),
            "title": page.title.fontMetrics().height(),
            "description": window.server.description.height(),
            "chooser": page.chooser.width(),
            "tick box": window.server.findChild(QCheckBox).sizeHint().height(),
            "logo": window.logo.pixmap().height(),
        }

    before = sizes()
    try:
        font.setPointSizeF(old.pointSizeF() * times)
        app.setFont(font)
        after = sizes()
        assert table.rowHeight(0) >= table.fontMetrics().height() + 16
        assert all(after[name] > size for name, size in before.items()), (before, after)
        assert "symbols:check-ffffff-12.png" not in app.styleSheet()
    finally:
        app.setFont(old)
        assert sizes() == before


def test_slightly_larger_text_reaches_the_lists_too(window, cups, styled):
    app = QApplication.instance()
    old, font = app.font(), app.font()
    table = cups.loops_page.table
    before = table.fontMetrics().height()
    try:
        font.setPointSizeF(old.pointSizeF() * 1.1)
        app.setFont(font)
        for _ in range(5):
            QApplication.processEvents()
        assert table.fontMetrics().height() > before
    finally:
        app.setFont(old)
        QApplication.processEvents()


def many_races(save_dir, name, count):
    event = {"level": [{"level id": "track01_1"}], "rules": [{"laps": 3}]}
    (save_dir / name).write_text(json.dumps({"events": [event] * count}), "utf-8")


def test_cups_that_the_server_may_refuse_are_marked(window, styled, cups, save_dir):
    many_races(save_dir, "other.becl", 45)
    window.tabs.setCurrentWidget(cups)
    window.refresh()
    one, two = cups.cup_group.child(0), cups.cup_group.child(1)
    assert one.icon(0).isNull() and not two.icon(0).isNull()
    assert "45 races" in two.toolTip(0) and two.text(0) == "Two"
    many_races(save_dir, "other.becl", 44 + 0)
    os.utime(save_dir / "other.becl", (1, 1))
    window.refresh()
    assert two.icon(0).isNull()
    (save_dir / "other.becl").unlink()
    window.refresh()
    assert not two.icon(0).isNull() and "missing" in two.toolTip(0)


def main_buttons(window):
    """The orange ones in the foot."""
    foot = window.apply_button, window.save_button
    return [button.text() for button in foot if button.objectName() == "primary"]


def test_a_refused_cup_is_named_and_opened(window, cups, console, save_dir, errors):
    answers, _ = console
    many_races(save_dir, "other.becl", 663)
    window.tabs.setCurrentWidget(cups)
    cups.cups_page.editor.lines["name"].textEdited.emit("Uno")
    window.save_button.click()
    assert window.changes.property("tone") == "warn" and "Saved, but" in window.changes.text()
    answers["cup reload"] = (
        "Failed to load cup config.\nServer Error: Cup config list 'x': Cup 2, "
        "event loop 'C:\\a\\other.becl' has too many events!"
    )
    window.tabs.setCurrentIndex(3)
    window.apply_button.click()
    wait_until(lambda: errors)
    assert "because of Two" in errors[0]
    assert main_buttons(window) == ["Apply now"]
    assert "663 races" in errors[0] and "Up to 44" in errors[0]
    assert window.tabs.currentWidget() is cups and cups.cups_page.shown_cup == 1
    assert window.changes.property("tone") == "bad" and "because of Two" in window.changes.text()
    cups.cups_page.editor.lines["name"].textEdited.emit("Dos")
    assert window.apply_button.text() == "Save and apply"
    assert window.changes.property("tone") == "warn"
    answers["cup reload"] = "Cup config reloaded."
    window.apply_button.click()
    wait_until(lambda: window.apply_button.isHidden())
    assert "Applied. The server has the new cups." in window.changes.text()
    assert window.changes.property("tone") == "good" and len(errors) == 1


def test_colours_of_the_updates(window, valve, errors, monkeypatch):
    settings = window.settings
    window.release_checked = False
    window.refresh()
    assert settings.release_text.property("tone") == "quiet"
    for found, tone in (("", "good"), ("9.0", "warn"), (None, "bad")):
        window.show_update(found, "")
        assert settings.release_text.property("tone") == tone
        assert settings.release_button.isHidden() == (found != "9.0")
    for found, error, tone in (("100", "", "good"), ("250", "", "warn"), (None, "no", "bad")):
        window.show_newest_build(found, error)
        assert settings.update_text.property("tone") == tone
    window.show_installed("Not updated", None, "busy")
    assert settings.update_text.text() == "Not updated: busy"
    assert settings.update_text.property("tone") == "bad" and errors == ["busy"]


def test_a_message_does_not_cover_what_is_newer(window, editing, console):
    answers, _ = console
    laps = editing.loops_page.editor.numbers["laps"]
    laps.setValue(9)
    assert "After Save, Apply now starts the event loop again" in window.changes.text()
    window.save_button.click()
    answers |= {"event": '"eventId": "track01_1"', "rules": '"laps": 9'}
    window.apply_button.click()
    wait_until(lambda: "Applied" in window.changes.text())
    window.poll()
    assert "Applied" in window.changes.text()  # until something happens
    laps.setValue(8)
    assert "Unsaved changes" in window.changes.text()
    window.tell("Something else.")
    window.save_button.click()
    assert window.changes.text().startswith("Saved, but") and "race 1" in window.changes.text()
    window.tell("Done.")
    window.poll()
    assert window.changes.text() == "Done."
