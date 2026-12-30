import json
import re
import shutil
import sys
import threading
import time
from io import BytesIO

import pytest
from helpers import (
    DAMAGE,
    FIXTURE,
    ID,
    SERVER,
    START,
    FakeProcess,
    add_to,
    backups,
    group,
    group_item,
    key,
    places,
    saved_cups,
    saved_loop,
    set_build,
    show_tracks,
    stored,
    wait_until,
)
from PySide6 import QtGui
from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QHelpEvent, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QCheckBox,
    QComboBox,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QWidget,
)

from wf2_servergui.core import (
    control,
    live,
    network,
    platform,
    steam,
    steamcmd,
)
from wf2_servergui.core.cars import ALL
from wf2_servergui.core.settings import load_settings
from wf2_servergui.core.tracks import ALL_CARS, BUILT_IN_AI_SETS, SINGLES
from wf2_servergui.ui import addresses, section, server_runner, theme
from wf2_servergui.ui.car_rules import CarsDialog
from wf2_servergui.ui.error_window import ErrorReporter
from wf2_servergui.ui.main_window import MainWindow
from wf2_servergui.ui.players_dialog import PlayersDialog
from wf2_servergui.ui.points_dialog import PointsDialog
from wf2_servergui.ui.race_dialog import RaceDialog
from wf2_servergui.ui.section import Dropdown


def test_shows_the_file(window):
    assert window.server.name.text() == "Test Server"
    assert window.server.countdown.text() == "100 s"
    assert "Stopped" in window.bar.state.text()
    assert not window.dirty
    assert not window.foot.save_button.isEnabled()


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
    window.reload()
    assert window.server.port.value() == 30100
    assert not window.dirty


def test_problem_blocks_saving(window):
    window.server.description.setPlainText("x" * 512)
    assert not window.foot.save_button.isEnabled()
    assert "description" in window.foot.changes.text()


def test_running_server_locks_fields(window, processes):
    server = window.server
    processes.append((5, [SERVER]))
    window.poll()
    assert "Running" in window.bar.state.text()
    for box in (server.port, server.log_file, server.voting):
        assert box.isReadOnly() and box.isEnabled()
    for box in (server.name, server.description, server.password, server.address,
                server.countdown):
        assert not box.isReadOnly()
    assert server.flags["leader enabled"].isEnabled()
    assert not server.flags["event loop disabled"].isEnabled()
    window.runner.stopping_since = time.monotonic()  # it takes no commands then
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
    window.foot.save_button.click()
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
    def fail(*_):
        raise OSError("no access")

    monkeypatch.setattr(platform, "processes", fail)
    window.server.port.setValue(30200)
    window.poll()
    assert not window.foot.save_button.isEnabled()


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


def test_start_and_stop(window, processes, errors, monkeypatch):
    started, commands = [], []
    monkeypatch.setattr(control, "start", lambda settings: started.append(settings.mode)
                        or FakeProcess())
    monkeypatch.setattr(control, "send", lambda folder, text: commands.append(text))
    window.bar.mode.setCurrentIndex(1)
    assert load_settings().mode == "online"
    window.bar.start_button.click()
    assert started == ["online"]
    assert "Starting" in window.bar.state.text()
    assert not window.bar.start_button.isEnabled() and not window.bar.mode.isEnabled()
    assert window.server.name.isReadOnly()
    processes.append((5, [SERVER, "--server"]))
    log = window.log.reader.path
    log.write_text(START + "20:13:14.874: Server Started\n", "utf-8")
    window.poll()
    assert "Running (online)" in window.bar.state.text() and window.bar.start_button.isHidden()
    window.bar.stop_button.click()
    wait_until(lambda: commands == ["shutdown"])
    assert "Stopping" in window.bar.state.text() and not window.bar.stop_button.isEnabled()
    window.runner.stopping_since -= 100
    window.poll()
    assert "Still running" in window.bar.state.text()
    processes.clear()
    window.poll()
    assert "Stopped" in window.bar.state.text()
    assert window.bar.start_button.isEnabled() and window.bar.mode.isEnabled()
    assert not window.bar.start_button.isHidden() and not errors


def test_failed_start(window, errors, monkeypatch):
    process = FakeProcess()
    monkeypatch.setattr(control, "start", lambda settings: process)
    window.bar.start_button.click()
    process.code = 1
    window.poll()
    assert "code 1" in errors[0]
    assert "Stopped" in window.bar.state.text()
    assert window.bar.start_button.isEnabled()


def test_failed_shutdown_is_reported(window, processes, errors, monkeypatch):
    def fail(folder, text):
        raise control.ControlError("no console")

    monkeypatch.setattr(control, "send", fail)
    processes.append((5, [SERVER]))
    window.poll()
    window.bar.stop_button.click()
    wait_until(lambda: errors)
    window.poll()
    assert errors == ["no console"]
    assert window.bar.stop_button.isEnabled()


def test_shutdown_is_sent_again_if_the_server_dropped_it(window, processes, errors, monkeypatch):
    answers = ["", "12:00:00.000: Bot added, player id: 3", "Requesting shutdown..."]
    commands = []

    def send(folder, text):
        commands.append(text)
        return answers[len(commands) - 1]

    monkeypatch.setattr(server_runner, "STOP_AGAIN", 10)
    monkeypatch.setattr(control, "send", send)
    processes.append((5, [SERVER]))
    window.poll()
    window.bar.stop_button.click()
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
    window.bar.kill_button.click()
    assert not killed
    window.bar.kill_button.click()
    assert killed == [5]


def log_lines(window, save_dir, *lines):
    """What a server has logged since its start."""
    log = save_dir / "server.log"
    with log.open("a", encoding="utf-8") as file:
        file.write(START + "".join(f"20:13:14.874: {line}\n" for line in lines))
    window.config.net["log file name"] = "server.log"
    window.config.save(lambda: False)
    window.reload()


JOINED = [f"Player joined: {n}, Some, one (id: {ID + n})" for n in (7, 9)]


def test_stop_and_restart_ask_when_somebody_is_on_the_server(
    window, processes, save_dir, monkeypatch
):
    button = QMessageBox.StandardButton
    asked, commands, answers = [], [], [button.Cancel, button.Cancel, button.Yes]
    monkeypatch.setattr(
        QMessageBox, "warning", lambda *values: asked.append(values[2]) or answers.pop(0)
    )
    monkeypatch.setattr(control, "send", lambda folder, text: commands.append(text))
    log_lines(window, save_dir, "Server Started", *JOINED)
    processes.append((5, [SERVER, "--server"]))
    window.poll()
    assert "Running (online) · 2 players" in window.bar.state.text()
    window.bar.stop_button.click()
    window.bar.restart_button.click()
    assert window.runner.stopping_since is None and window.runner.restart_mode is None
    assert not commands
    window.bar.stop_button.click()
    wait_until(lambda: commands == ["shutdown"])
    assert len(asked) == 3 and all("2 players are on it" in text for text in asked)


def test_restart(window, processes, save_dir, errors, monkeypatch):
    """In the mode that the server ran in, not the one that is chosen for the next start."""
    started, commands = [], []
    monkeypatch.setattr(
        control, "start", lambda settings: started.append(settings.mode) or FakeProcess()
    )
    monkeypatch.setattr(control, "send", lambda folder, text: commands.append(text))
    log_lines(window, save_dir, "Server Started")
    assert load_settings().mode == "local"
    processes.append((5, [SERVER, "--server"]))
    window.poll()
    assert not window.bar.restart_button.isHidden() and window.bar.kill_button.isHidden()
    window.server.name.textEdited.emit("New")
    assert not window.bar.restart_button.isEnabled()  # it would lose that
    window.reload()
    window.bar.restart_button.click()
    wait_until(lambda: commands == ["shutdown"])
    window.poll()
    assert "Restarting" in window.bar.state.text() and not started
    assert window.bar.restart_button.isHidden() and not window.bar.kill_button.isHidden()
    processes.clear()
    window.poll()
    window.poll()
    assert started == ["online"] and "Starting" in window.bar.state.text()
    assert load_settings().mode == "local" and window.notices.crashed.isHidden() and not errors


@pytest.mark.parametrize("how", ["force", "failed"])
def test_no_restart_after(window, console, processes, errors, monkeypatch, how):
    started = []
    monkeypatch.setattr(control, "start", lambda settings: started.append(1) or FakeProcess())
    monkeypatch.setattr(QMessageBox, "warning", lambda *_: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(control, "kill", lambda _: None)

    def fail(folder, text):
        raise control.ControlError("no console")

    if how == "failed":
        monkeypatch.setattr(control, "send", fail)
    window.bar.restart_button.click()
    if how == "failed":
        wait_until(lambda: errors)
    assert not window.bar.kill_button.isHidden()  # it is needed then
    window.bar.kill_button.click()
    processes.clear()
    window.poll()
    assert not started and "Stopped" in window.bar.state.text()


@pytest.fixture
def copied(monkeypatch):
    found = []

    class Clipboard:
        setText = found.append  # noqa: N815

    monkeypatch.setattr(addresses.QGuiApplication, "clipboard", Clipboard)
    monkeypatch.setattr(network, "local_address", lambda: "192.168.1.5")
    return found


def test_addresses_of_a_local_server(window, processes, save_dir, copied, monkeypatch):
    """Its public address is looked up only when the user wants it."""
    asked, answers = [], ["", "192.0.2.7"]
    monkeypatch.setattr(network, "public_address", lambda: asked.append(1) or answers.pop(0))
    window.resize(1200, 800)
    bar = window.bar.addresses
    log_lines(window, save_dir, "Server Started")
    assert bar.isHidden()
    processes.append((5, [SERVER, "--local-server"]))
    window.poll()
    assert bar.local_text.text() == "192.168.1.5:30100" and not bar.isHidden()
    bar.copy_local.click()
    assert copied == ["192.168.1.5:30100"] and not asked
    bar.show_button.click()
    wait_until(lambda: not bar.looking)
    assert "did not answer" in window.foot.changes.text() and bar.show_button.text() == "Show"
    bar.copy_public.click()
    wait_until(lambda: len(copied) == 2)
    assert copied[1] == "192.0.2.7:30100" and len(asked) == 2
    shown = bar.public_text.text() + bar.public_text.toolTip()
    assert "192.0" not in window.foot.changes.text() + shown
    bar.show_button.click()
    assert bar.public_text.text() == "192.0.2.7:30100" and bar.show_button.text() == "Hide"
    window.poll()
    assert bar.public_text.text() == "192.0.2.7:30100"
    bar.show_button.click()
    assert "192.0" not in bar.public_text.text() and len(asked) == 2
    processes.clear()
    window.poll()
    assert not bar.address() and bar.isHidden()


def test_public_address_is_covered_again_after_a_restart(
    window, processes, save_dir, copied, monkeypatch
):
    """It was empty then, beside a button that said Hide."""
    monkeypatch.setattr(network, "public_address", lambda: "192.0.2.7")
    window.resize(1200, 800)
    bar = window.bar.addresses
    log_lines(window, save_dir, "Server Started")
    for _ in range(2):
        processes.append((5, [SERVER, "--local-server"]))
        window.poll()
        assert bar.public_text.text() == addresses.COVERED and bar.show_button.text() == "Show"
        bar.show_button.setFocus()
        bar.show_button.click()
        assert bar.looking and window.focusWidget() is bar.show_button  # not the next button
        bar.show_button.click()  # does nothing meanwhile
        wait_until(lambda: not bar.looking)
        assert bar.public_text.text() == "192.0.2.7:30100"
        processes.clear()
        window.poll()
        log_lines(window, save_dir, "Server Started")


def test_addresses_of_an_online_server(window, processes, save_dir, copied, monkeypatch):
    monkeypatch.setattr(network, "public_address", lambda: pytest.fail("the log tells it"))
    bar = window.bar.addresses
    log_lines(window, save_dir, "Server address set to: 192.0.2.1:30100", "Server Started")
    processes.append((5, [SERVER, "--server"]))
    window.poll()
    log_lines(window, save_dir, "Server address set to: 192.0.2.1:30100", "Server Started")
    window.poll()
    bar.copy_public.click()
    window.config.net["public address"] = "name.example.com:12345"  # of a tunnel
    window.refresh()
    bar.copy_public.click()
    assert copied == ["192.0.2.1:30100", "name.example.com:12345"]
    window.resize(720, 540)
    QApplication.processEvents()
    assert window.bar.logo.isHidden() and "Running" in window.bar.state.text()
    assert bar.public_text.isHidden() and not bar.copy_public.isHidden()


@pytest.mark.parametrize("answer", ["192.0.2.7\n", "<html>", ""])
def test_public_address(monkeypatch, answer):
    monkeypatch.setattr(network, "urlopen", lambda *_, **__: BytesIO(answer.encode()))
    assert network.public_address() == ("192.0.2.7" if "192" in answer else "")


def test_a_missing_event_loop_does_not_cost_the_default_one(window, save_dir, monkeypatch):
    """The server writes its own default_loop then."""
    monkeypatch.setattr(control, "start", lambda _: FakeProcess())
    old = (save_dir / "default_loop.becl").read_bytes()
    assert "does not exist" not in window.notice.text()
    window.config.game["event loop name"] = "gone"
    window.config.save(lambda: False)
    window.reload()
    assert "The event loop gone does not exist" in window.notice.text()
    window.bar.start_button.click()
    (kept,) = backups(save_dir, "default_loop.becl")
    assert kept.read_bytes() == old


def test_start_button_is_as_wide_when_disabled(window):
    """It kept the narrower width of its disabled state, which cut the text."""
    theme.apply(QApplication.instance(), False)
    button = window.bar.start_button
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
    assert not window.bar.start_button.isEnabled()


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
    window.foot.save_button.click()
    data = json.loads((save_dir / "mine.becl").read_text("utf-8"))
    assert data["events"][0]["level"][0]["game mode id"] == "deathmatch"
    editing.tree.setCurrentItem(editing.loop_items["mine"])
    editing.loops_page.use_button.click()
    assert not editing.loops_page.delete_action.isEnabled()  # in use
    window.reload()
    editing.tree.setCurrentItem(editing.loop_items["mine"])
    editing.loops_page.delete_action.trigger()
    assert (save_dir / "mine.becl").exists()
    editing.loops_page.delete_action.trigger()
    assert not (save_dir / "mine.becl").exists() and "mine" not in editing.loop_items
    assert len(backups(save_dir, "mine.becl")) == 2  # one from saving
    assert not window.dirty


def test_reset_to_the_servers_own(window, cups, save_dir, monkeypatch, processes):
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Yes)
    cups.tree.setCurrentItem(cups.loop_items["other"])
    assert cups.loops_page.delete_action.isEnabled()  # with the cup that uses it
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
    assert not window.dirty and window.bar.start_button.isEnabled()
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


def test_save_and_apply_an_event_loop(window, editing, console, save_dir, errors):
    answers, typed = console
    assert window.foot.apply_button.isHidden()
    editing.loops_page.editor.numbers["laps"].setValue(9)
    assert not editing.loops_page.jump_button.isEnabled()
    window.foot.save_button.click()
    assert saved_loop(save_dir)[0]["rules"][0]["laps"] == 9 and typed == []
    assert "from race 1" in window.foot.changes.text() and not window.foot.apply_button.isHidden()
    assert not editing.loops_page.jump_button.isEnabled()  # the server has the old races
    answers["event"] = '"eventId": "track01_1"'
    answers["rules"] = '"laps": 3'  # not taken
    window.foot.apply_button.click()
    wait_until(lambda: errors)
    assert "did not take all" in errors[0] and not window.foot.apply_button.isHidden()
    answers["rules"] = '"laps": 9'
    window.foot.apply_button.click()
    wait_until(lambda: window.foot.apply_button.isHidden())
    assert typed[-4:-2] == ["cup", "eventloop reload"] and set(typed[-2:]) == {"event", "rules"}
    assert editing.loops_page.jump_button.isEnabled() and len(errors) == 1


def test_apply_during_a_race_says_why(window, editing, console, save_dir, errors):
    answers, _ = console
    log_lines(window, save_dir, "Server Started", "Race Started")
    window.poll()
    editing.loops_page.editor.numbers["laps"].setValue(9)
    window.foot.save_button.click()
    answers["event"] = '"eventId": "track77_7"'  # as on 29 December 2026: the track stays
    answers["rules"] = '"laps": 9'
    window.foot.apply_button.click()
    wait_until(lambda: errors)
    assert "A race is being driven" in errors[0] and "track77_7" in errors[0]
    assert not window.foot.apply_button.isHidden()
    with (save_dir / "server.log").open("a", encoding="utf-8") as file:
        file.write("29-12-2026 20:19:18.370: Race Abandoned\n")
    window.foot.apply_button.click()
    wait_until(lambda: len(errors) == 2)
    assert "did not take all" in errors[1]


def answer_cup_question(monkeypatch, name):
    """Press this button when asked whether to end the cup. Returns the questions."""
    asked = []

    def answer(box):
        asked.append(box.text())
        next(button for button in box.buttons() if name in button.text()).click()

    monkeypatch.setattr(QMessageBox, "exec", answer)
    return asked


def test_a_cup_in_the_way_can_be_ended(window, cups, console, errors, monkeypatch):
    answers, typed = console
    answers["cup"] = "Cup is active. Cup commands:"
    asked = answer_cup_question(monkeypatch, "Cancel")
    window.commands.change(["eventloop select 1"], {})
    wait_until(lambda: asked)
    assert typed == ["cup"] and not window.commands.changing
    assert asked == ["A cup is being played. End it for everyone and change the race?"]
    def ended(folder, command, send=control.send):
        if command == "cup abandon":
            answers.pop("cup start 2", None)
            answers["cup"] = "Cup is inactive."
        return send(folder, command)

    monkeypatch.setattr(control, "send", ended)
    asked = answer_cup_question(monkeypatch, "End cup")
    window.commands.change(["eventloop select 1"], {})
    wait_until(lambda: len(typed) == 5 and not window.commands.changing)
    assert typed[1:] == ["cup", "cup abandon", "cup", "eventloop select 1"]
    answers["cup start 2"] = (
        "Server Error: Cannot start a new cup when an old cup is active\nFailed to start a new cup"
    )

    window.commands.change(["cup start 2"], {})
    wait_until(lambda: len(typed) == 9 and not window.commands.changing)
    assert typed[5:] == ["cup start 2", "cup abandon", "cup", "cup start 2"]
    assert "start the new one" in asked[1] and not errors


def test_saved_changes_wait_for_the_end_of_a_cup(
    window, cups, console, save_dir, errors, monkeypatch
):
    answers, typed = console
    cups.cups_page.editor.lines["name"].textEdited.emit("Uno")
    window.foot.save_button.click()
    assert saved_cups(save_dir)[0]["cup name"] == "Uno"
    assert "does not interrupt" in window.foot.changes.text()
    assert not cups.cups_page.start_button.isEnabled()
    assert "Apply now first" in cups.cups_page.start_button.toolTip()
    answers["cup"] = "Cup is active. Cup commands:"
    asked = answer_cup_question(monkeypatch, "Cancel")
    window.foot.apply_button.click()
    wait_until(lambda: asked)
    assert "apply the changes" in asked[0] and typed == ["cup"] and not errors
    assert not window.foot.apply_button.isHidden()
    answers["cup"] = "Cup is inactive. Cup commands:"
    window.foot.apply_button.click()
    wait_until(lambda: window.foot.apply_button.isHidden())
    assert typed[1:] == ["cup", "cup reload"] and cups.cups_page.start_button.isEnabled()


def test_stopping_ends_the_wait_for_apply(window, editing, console, processes):
    editing.loops_page.shuffle_button.click()
    editing.loops_page.editor.numbers["laps"].setValue(9)
    window.foot.save_button.click()
    assert not window.foot.apply_button.isHidden()
    processes.clear()
    window.poll()
    assert window.foot.apply_button.isHidden() and editing.unapplied == set()


def test_at_most_nine_cups(window, cups):
    for _ in range(7):
        cups.new_cup_button.click()
    assert len(group(window, 1)) == 9
    assert not cups.new_cup_button.isEnabled()
    assert not cups.cups_page.duplicate_action.isEnabled()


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
    window.runner.stop_failed = True  # else there is no Force stop
    window.refresh()
    QApplication.processEvents()
    picture = window.grab()
    image, ratio = picture.toImage(), picture.devicePixelRatio()

    def color(button, x, y):
        place = button.mapTo(window, QPoint(x, y))
        return image.pixelColor(round(place.x() * ratio), round(place.y() * ratio))

    for button in (window.bar.stop_button, window.bar.kill_button, window.bar.players_button):
        edge, inside = color(button, button.width() // 2, 0), color(button, 5, 12)
        stops = button is not window.bar.players_button
        assert (edge.red() > edge.blue() + 50) == stops, button.text()
        assert (inside.red() > inside.blue() + 50) == (button is window.bar.stop_button)
        assert contrast("#ffffff", inside) >= 4.5, button.text()
        if stops:
            assert min(contrast(edge, each["bar"]) for each in (theme.LIGHT, theme.DARK)) >= 3


def test_notice_when_names_are_missing(window, processes):
    assert "could not be read" in window.news.text()  # the fixture has no game data
    processes.append((5, [SERVER]))
    window.poll()
    assert "could not be read" in window.news.text()
    window.names_missing = False
    window.refresh()
    assert "could not be read" not in window.news.text()


def test_new_cup_asks_for_an_event_loop(window, cups):
    cups.tree.setCurrentItem(group(window, 1)[0].parent())
    cups.new_cup_button.click()
    combo = cups.cups_page.editor.loop
    assert combo.currentIndex() == -1 and combo.placeholderText() == "Choose…"
    assert all("not here" not in combo.itemText(row) for row in range(combo.count()))
    assert "Choose an event loop" in cups.page.text.text()
    assert cups.cups_page.edit_races_button.isHidden()
    assert not window.foot.save_button.isEnabled()
    combo.setCurrentIndex(0)
    assert cups.cups.get(cups.cups_page.shown_cup, "loop") == combo.currentData()
    assert not cups.cups_page.edit_races_button.isHidden()
    assert window.foot.save_button.isEnabled()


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


def test_current_race(window, processes, errors, monkeypatch):
    started, race = [], live.Race("track10_1", "dry", "normal", 3, 24, 6, "waypointrace", 0)
    monkeypatch.setattr(live, "read_race", lambda folder: race)

    def change(folder, commands, wanted, answered, *_):
        started.append(commands)
        return {"laps": 7, "bots": 6}

    monkeypatch.setattr(live, "change", change)
    assert window.bar.race_button.isHidden()
    processes.append((5, [SERVER]))
    window.poll()
    window.bar.race_button.click()
    dialog = window.commands.race_dialog
    assert dialog.isVisible() and not dialog.numbers["laps"].isEnabled()  # open before the answer
    wait_until(dialog.numbers["laps"].isEnabled)
    assert not dialog.numbers["runners"].isEnabled()  # only Chase has teams
    dialog.numbers["laps"].setValue(7)
    dialog.numbers["bots"].setValue(4)
    dialog.accept()
    assert window.commands.changing and "Changing" in window.foot.changes.text()
    assert not window.bar.race_button.isEnabled()
    wait_until(lambda: not window.commands.changing)
    assert started == [["laps 7", "bots 4"]]
    assert "It has: bots 6" in errors[0]  # the server kept its own number
    assert window.bar.race_button.isEnabled()


def test_runners_of_the_current_race(window, processes, errors, monkeypatch):
    started, race = [], live.Race("track10_2", "dry", "normal", 3, 24, 6, "gauntlet", 0)
    monkeypatch.setattr(live, "read_race", lambda folder: race)
    monkeypatch.setattr(
        live, "change", lambda folder, commands, *_: started.append(commands) or {"runners": 25}
    )
    processes.append((5, [SERVER]))
    window.poll()
    window.bar.race_button.click()
    runners = window.commands.race_dialog.numbers["runners"]
    wait_until(runners.isEnabled)
    assert runners.text() == "Auto"
    runners.setValue(25)
    window.commands.race_dialog.accept()
    wait_until(lambda: not window.commands.changing)
    assert started == [["team_split 25"]] and not errors
    assert "runners 25%" in window.foot.changes.text()


def test_closed_dialog_ignores_the_answer(window, processes, errors, monkeypatch):
    monkeypatch.setattr(live, "read_race", lambda folder: None)
    processes.append((5, [SERVER]))
    window.poll()
    window.bar.race_button.click()
    window.commands.race_dialog.reject()
    window.commands.show_race(window.commands.race_dialog, None, "no answer")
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
    assert "Cannonhill" not in window.bar.state.text()  # not running
    processes.append((5, [SERVER]))
    window.poll()
    assert "Cannonhill, Main Circuit · Overcast Midday" in window.bar.state.text()
    with (save_dir / "a.log").open("a") as file:
        file.write(START)
    window.poll()
    assert "Cannonhill" not in window.bar.state.text()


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


def test_result_of_a_change_is_shown(window, processes, errors, monkeypatch):
    monkeypatch.setattr(live, "change", lambda folder, commands, wanted, *_: dict(wanted))
    processes.append((5, [SERVER]))
    window.poll()
    window.commands.change(["laps 7"], {"laps": 7})
    wait_until(lambda: not window.commands.changing)
    assert "Done. laps 7" in window.foot.changes.text()
    window.server.port.setValue(0)
    window.foot.message_since -= 100
    window.poll()
    assert "Done" not in window.foot.changes.text()
    assert not errors


def test_an_error_is_not_covered_by_a_message(window):
    window.tell("Done.")
    assert window.foot.changes.text() == "Done."
    window.settings.edits["server_dir"].setText("/nowhere")
    window.refresh()
    assert "Cannot save" in window.foot.changes.text()


def test_a_long_path_in_a_message_is_cut(window):
    window.tell("Exported 5 files to /home/" + "folder/" * 60 + "a.zip")
    text = window.foot.changes.text().replace("\u200b", "")
    assert text.startswith("Exported 5 files") and text.endswith("a.zip") and "…" in text
    assert "folder/" * 60 in window.foot.changes.toolTip()


def test_keys_for_saving_and_the_tabs(window):
    window.activateWindow()
    QTest.keyClick(window, Qt.Key.Key_5, Qt.KeyboardModifier.ControlModifier)
    assert window.tabs.currentWidget() is window.settings_page
    QTest.keyClick(window, Qt.Key.Key_1, Qt.KeyboardModifier.ControlModifier)
    assert window.tabs.currentWidget() is window.server_page
    window.server.port.setValue(30200)
    QTest.keyClick(window, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
    assert not window.dirty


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
    assert window.notices.config_notice.isHidden()  # one step at a time
    window.notices.install_button.click()
    assert opened == ["steam://install/3519390"]
    manifest.write_text(text, "utf-8")
    window.poll()
    assert window.server_dir is None  # still downloading
    (server / "Wreckfest2.exe").touch()
    window.poll()
    assert window.server_dir == server and window.notices.install_button.isHidden()
    assert "save folder was not found" in window.notice.text()
    assert not window.notices.config_notice.isHidden()
    folder = platform.local_appdata(server, steam.SERVER_APP) / "Wreckfest 2"
    folder.mkdir(parents=True)
    shutil.copy(FIXTURE, folder)
    window.poll()
    assert window.server.name.text() == "Test Server"
    window.hide()
    window.deleteLater()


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
    assert "Reachable" not in window.bar.state.text()  # not running
    processes.append((5, [SERVER, "--server"]))
    window.poll()
    assert "Reachable" not in window.bar.state.text()  # that was the last start
    with log.open("a", encoding="utf-8") as file:
        file.write(f"{start}{time}Server is reachable from public network.\n")
    window.poll()
    assert "Reachable" in window.bar.state.text()
    with log.open("a", encoding="utf-8") as file:
        file.write(f"{start}{time}Server address set to: 192.0.2.1:30100\n")
    window.poll()
    assert "Reachable" not in window.bar.state.text()
    assert "UDP port 30100" in window.news.text()
    window.config.net["public address"] = "name.example.com:12345"
    window.refresh()
    assert "public address" in window.news.text()


def close(notice):
    (cross,) = [b for b in notice.findChildren(QPushButton) if b.text() == "×"]
    cross.click()


def test_closed_notice_comes_back_at_the_next_start(window, processes, monkeypatch):
    reachable = [False]
    monkeypatch.setattr(window.log, "reachable", lambda: reachable[0])
    processes.append((5, [SERVER]))
    window.poll()
    assert not window.notices.unreachable.isHidden()
    close(window.notices.unreachable)
    window.poll()
    assert window.notices.unreachable.isHidden()
    reachable[0] = None  # started again, not known yet
    window.poll()
    reachable[0] = False
    window.poll()
    assert not window.notices.unreachable.isHidden()


def test_only_some_notices_can_be_closed(window):
    rows = (*window.notice.rows, *window.news.rows)
    crosses = {
        row for row in rows for b in row.findChildren(QPushButton) if b.text() == "×"
    }
    notices = window.notices
    assert crosses == {notices.lost, notices.crashed, notices.unreachable, notices.ids_shown}
    window.names_missing = True
    window.refresh()
    close(window.notices.ids_shown)
    window.reload()
    assert window.names_missing and window.notices.ids_shown.isHidden()


def test_each_notice_has_its_own_row_and_problems_come_first(window):
    window.names_missing = True
    window.runner.start_errors = ["Problem 1"]
    window.refresh()
    rows = (*window.notice.rows, *window.news.rows)
    shown = [row for row in rows if not row.isHidden()]
    assert [row.objectName() for row in shown] == ["problem", "notice"]
    assert "Problem 1" in shown[0].text and "ids are shown" in shown[1].text


def test_the_foot_says_what_a_running_server_takes(window, processes):
    assert window.foot.changes.text() == "No unsaved changes"
    processes.append((5, [SERVER]))
    window.poll()
    for tab, text in ((0, "grey fields"), (1, "Apply now"), (3, "changes. "), (4, "Stop the")):
        window.tabs.setCurrentIndex(tab)
        assert text in window.foot.changes.text()
    window.tabs.setCurrentIndex(0)
    window.server.name.textEdited.emit("")
    window.server.countdown.setValue(45.5)
    assert "cannot be emptied" in window.foot.changes.text()
    assert "1 more" in window.foot.changes.text()
    assert "whole seconds" in window.foot.changes.toolTip()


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
        window.updates.newest_build = window.updates.new_version = ""
        window.poll()
        before = places(window)
        processes.extend(server)
        window.poll()
        if window.tabs.currentWidget() is not window.log:  # its field is at the bottom
            same(before, f"tab {tab}, start and not reachable")
        window.updates.show_release("9.0", "")
        if window.tabs.currentWidget() is not window.log:
            same(before, f"tab {tab}, news")
        now = places(window)
        window.commands.changing = True
        window.refresh()
        same(now, f"tab {tab}, a command")
        window.commands.changing = False
        processes.clear()
        window.updates.new_version = ""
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
    window.foot.save_button.click()
    same(before, "save")
    track = cups.loops["default_loop"].get(0, "track")
    answers.update({"event": f'"eventId": "{track}"', "rules": '"laps": 9'})
    window.foot.apply_button.click()
    same(before, "applying")
    wait_until(lambda: not window.commands.changing)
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
    assert window.windowTitle() == "Wreckfest 2 ServerGUI"


def test_hidden_buttons_do_not_widen_the_window(window):
    events = window.events
    row = events.page.top
    assert events.tracks_page.isHidden() and events.cups_page.isHidden()
    unopened = row.minimumSize().width()
    window.tabs.setCurrentWidget(events)
    QApplication.processEvents()
    assert unopened <= row.minimumSize().width()


def test_mode_is_hidden_while_the_server_runs(window, processes):
    assert not window.bar.mode.isHidden()
    processes.append((5, [SERVER]))
    window.poll()
    assert window.bar.mode.isHidden()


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
    mode = window.bar.mode.currentIndex()
    for notches in (1, -1):
        wheel(box, notches)
        wheel(window.bar.mode, notches)
        assert box.value() == before and window.bar.mode.currentIndex() == mode
    assert not box.hasFocus() and not window.bar.mode.hasFocus()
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


def test_end_race(window, console, errors, monkeypatch):
    answers, typed = console
    replies = [QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, "warning", lambda *_: replies.pop(0))
    answers["race_end"] = "Command 'race_end' can't be executed: Race not started!"
    window.bar.race_button.click()
    wait_until(lambda: errors)  # the fake server says nothing about the race
    dialog = window.commands.race_dialog = RaceDialog(window)
    dialog.end_race.connect(lambda: window.commands.change(["race_end"], {}))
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
    window.updates.find_newest_build(window.server_dir)
    wait_until(lambda: reporter.window)
    assert "from the background" in reporter.window.text.toPlainText()
    assert not window.updates.checking
    reporter.window.close()
    wait_until(lambda: reporter.window is None)


def test_unreachable_names_this_computer(window, monkeypatch):
    monkeypatch.setattr(network, "local_address", lambda: "192.168.1.5")
    assert window.notices.unreachable_text().endswith("to this computer, 192.168.1.5.")
    monkeypatch.setattr(network, "local_address", lambda: "")
    assert window.notices.unreachable_text().endswith("to this computer.")


def test_a_long_name_in_a_dropdown_ends_in_an_ellipsis(window, monkeypatch):
    tips = []
    monkeypatch.setattr(section.QToolTip, "showText", lambda _at, text, _of: tips.append(text))
    box = Dropdown(window)
    hover = QHelpEvent(QEvent.Type.ToolTip, QPoint(5, 5), QPoint(5, 5))
    box.addItems(["Oval", "Scrapyard Waypoint Race"])
    box.resize(130, 30)
    assert box.shown_text() == "Oval"
    QApplication.sendEvent(box, hover)
    assert not tips  # all of it is there to read
    box.setCurrentIndex(1)
    assert box.shown_text().endswith("…")
    QApplication.sendEvent(box, hover)
    assert len(tips) == 1 and "Scrapyard Waypoint Race" in tips[0]
    assert not box.grab().isNull()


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
    assert tracks() == [first[2], *first[:2]] and page.selected_races() == [1, 2]
    key(page.table, keys.Key_Up, Qt.KeyboardModifier.AltModifier)
    assert tracks() == first and page.selected_races() == [0, 1]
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
    window.reload()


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
    window.reload()


def test_list_of_keys(window):
    key(window.tabs, Qt.Key.Key_F1)
    assert window.keys_dialog.isVisible()
    key(window.keys_dialog, Qt.Key.Key_Escape)
    assert not window.keys_dialog.isVisible()
    window.settings.keys_button.click()
    assert window.keys_dialog.isVisible()
    window.keys_dialog.close()


def test_the_note_of_the_current_race_is_whole(window, styled):
    """Also if the window needs more than two thirds of the screen, as here with a long note."""
    dialog = RaceDialog(window)
    note = next(label for label in dialog.findChildren(QLabel) if label.wordWrap())
    note.setText("word " * 300)
    assert dialog.layout().totalSizeHint().height() > window.screen().size().height() * 2 / 3
    dialog.show()
    QApplication.processEvents()
    assert note.height() >= note.heightForWidth(note.width())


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

    def change(folder, commands, wanted, answered, *_):
        read.append([cup["cup name"] for cup in saved_cups(save_dir)])
        return dict(wanted)

    monkeypatch.setattr(live, "change", change)
    window.tabs.setCurrentWidget(cups)
    cups.cups.set(0, "name", "Broken")
    cups.cups_page.cup_edited()
    window.foot.save_button.click()
    assert not window.foot.apply_button.isHidden()
    cups.tree.setCurrentItem(cups.cup_group.child(0))
    cups.cups_page.remove()
    assert window.dirty and window.foot.apply_button.isEnabled()
    window.foot.apply_button.click()
    wait_until(lambda: not window.commands.changing)
    assert read == [["Two"]] and not window.dirty and window.foot.apply_button.isHidden()

    cups.cups.set(0, "name", "Three")
    cups.cups_page.cup_edited()
    window.foot.save_button.click()
    cups.cups_page.new_cup()  # it has no event loop, so it cannot be saved
    assert not window.foot.apply_button.isEnabled()
    assert "no races yet" in window.foot.apply_button.toolTip()
    window.reload()
    window.server.port.setValue(30333)
    assert not window.foot.apply_button.isEnabled() or not window.dirty
    assert not errors


def test_a_larger_text_size_while_the_app_is_open(window, cups, styled):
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
            "logo": window.bar.logo.pixmap().height(),
        }

    before = sizes()
    try:
        font.setPointSizeF(old.pointSizeF() * 2)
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


def test_a_message_does_not_cover_what_is_newer(window, editing, console):
    answers, _ = console
    laps = editing.loops_page.editor.numbers["laps"]
    laps.setValue(9)
    assert "After Save, Apply now starts the event loop again" in window.foot.changes.text()
    window.foot.save_button.click()
    answers |= {"event": '"eventId": "track01_1"', "rules": '"laps": 9'}
    window.foot.apply_button.click()
    wait_until(lambda: "Applied" in window.foot.changes.text())
    window.poll()
    assert "Applied" in window.foot.changes.text()  # until something happens
    laps.setValue(8)
    assert "Unsaved changes" in window.foot.changes.text()
    window.tell("Something else.")
    window.foot.save_button.click()
    assert window.foot.changes.text().startswith("Saved, but")
    assert "race 1" in window.foot.changes.text()
    window.tell("Done.")
    window.poll()
    assert window.foot.changes.text() == "Done."


def test_text_from_files_is_never_html(window, cups, save_dir, monkeypatch):
    """A name with HTML could make the app load a picture from any host."""
    bad = '<img src="//host/a.png">'
    data = json.loads((save_dir / "server_cup_config.ccnl").read_text("utf-8"))
    data["cups"][0] |= {"cup name": bad, "event loop": ""}
    (save_dir / "server_cup_config.ccnl").write_text(json.dumps(data), "utf-8")
    window.reload()
    events = window.events
    events.tree.setCurrentItem(events.cup_group.child(0))
    events.cups.set(0, "description", "changed")
    window.refresh()
    assert bad in window.foot.changes.text()  # as it is written
    window.commands.told.emit(f"Imported {bad}", "")
    tips = [events.cup_group.child(0).toolTip(0)]
    tips += [widget.toolTip() for widget in window.findChildren(QWidget)]
    assert any("host/a.png" in tip for tip in tips)
    assert not [tip for tip in tips if "<img" in tip and QtGui.Qt.mightBeRichText(tip)]
    for label in window.findChildren(QLabel):
        if "<img" in label.text():
            assert label.textFormat() == Qt.TextFormat.PlainText, label.text()
    shown = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *values: shown.append(values[-1]))
    window.show_error("Title", bad)
    assert "<b>Title</b>" in shown[0]
    assert "&lt;img" in shown[0] and "<img" not in shown[0]


def test_port_in_use_is_explained(window, processes, monkeypatch):
    monkeypatch.setattr(network, "port_in_use", lambda port: port == 30100)
    window.config.net["game port"] = 30100
    window.runner.start_errors = ["Failed to start server!"]
    window.refresh()
    assert "uses UDP port 30100" in window.notices.reported.text
    window.runner.start_errors = ["Something else"]
    window.refresh()
    assert "in use" not in window.notices.reported.text
    window.runner.start_errors = ["Failed to start server!"]
    processes.append((5, [SERVER]))  # then it may be the server's own
    window.poll()
    window.runner.start_errors = ["Failed to start server!"]
    window.refresh()
    assert "in use" not in window.notices.reported.text


def test_closing_during_a_download_asks(window, monkeypatch):
    asked, answers = [], [QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(
        QMessageBox, "question", lambda *values: asked.append(values[2]) or answers.pop(0)
    )
    window.updates.installing = True
    assert not window.close() and not window.updates.download.cancelled
    assert window.close() and window.updates.download.cancelled
    assert "being downloaded" in asked[0]


def test_revert_asks_and_names_the_files(window, monkeypatch):
    button = QMessageBox.StandardButton
    asked, answers = [], [button.Cancel, button.Discard]
    monkeypatch.setattr(
        QMessageBox, "question", lambda *values: asked.append(values[2]) or answers.pop(0)
    )
    old = window.server.name.text()
    window.server.name.setText("Other")
    window.server.name.textEdited.emit("Other")
    window.settings.extra.setText("--a")
    window.refresh()
    window.foot.revert_button.click()
    assert window.dirty and window.server.name.text() == "Other"
    assert "server_config.scnf" in asked[0] and "the app's settings" in asked[0]
    window.foot.revert_button.click()
    assert not window.dirty and window.server.name.text() == old


@pytest.mark.parametrize("code, shown", [(1, True), (0, False), (None, True)])
def test_server_that_stops_by_itself(window, processes, code, shown):
    """Without a code it was started elsewhere."""

    class Process:
        def poll(self):
            return None if processes else code

    processes.append((5, [SERVER]))
    window.runner.process = Process() if code is not None else None
    window.poll()
    assert window.notices.crashed.isHidden()
    processes.clear()
    window.poll()
    assert window.notices.crashed.isHidden() is not shown
    assert (f", with code {code}." in window.notices.crashed.text) == (code is not None)
    processes.append((6, [SERVER]))
    window.poll()
    assert window.notices.crashed.isHidden()


@pytest.mark.parametrize("how", ["stop", "force", "shutdown", "exit", " QUIT "])
def test_no_crash_notice_after_a_stop(window, console, processes, monkeypatch, how):
    monkeypatch.setattr(QMessageBox, "warning", lambda *_: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(control, "kill", lambda _: None)
    if how == "stop":
        window.bar.stop_button.click()
    elif how == "force":
        window.bar.kill_button.click()
    else:
        window.runner.send_command(how)
    processes.clear()
    window.poll()
    assert not window.runner.running and window.notices.crashed.isHidden()


def test_light_or_dark_like_the_system(window, styled, monkeypatch):
    app, schemes = QApplication.instance(), Qt.ColorScheme

    class Hints(QObject):
        colorSchemeChanged = Signal(schemes)  # noqa: N815
        colorScheme = lambda _: schemes.Dark  # noqa: E731, N815

    class App:
        styleHints = lambda _, hints=Hints(): hints  # noqa: E731, N815

    used = []
    monkeypatch.setattr(theme, "apply", lambda _, dark: used.append(dark))
    system = App()
    theme.follow_system(system)
    system.styleHints().colorSchemeChanged.emit(schemes.Light)
    system.styleHints().colorSchemeChanged.emit(schemes.Dark)
    assert used == [True, False, True]

    monkeypatch.undo()
    theme.apply(app, True)
    size = theme.TextSize()
    size.font = None  # as after a change of the text size
    size.check()
    assert theme.current is theme.DARK


def test_nothing_is_sent_before_the_server_has_started(window, processes, save_dir, monkeypatch):
    """Online it asks the router first, for some seconds, and drops what is typed meanwhile."""
    log = save_dir / "server.log"
    done = "20:13:14.874: Server Started\n"
    log.write_text(START + done, "utf-8")  # an earlier run
    window.log.set_file(log)
    monkeypatch.setattr(window.log, "set_file", lambda _: None)
    window.poll()

    def closed():
        return (window.server.password.isReadOnly() and not window.log.button.isEnabled()
                and window.bar.players_button.isHidden() and "Starting" in window.bar.state.text())

    processes.append((5, [SERVER]))
    window.poll()
    assert closed()  # the log still ends with the earlier run
    with log.open("a", encoding="utf-8") as file:
        file.write(START)
    window.poll()
    assert closed() and not window.bar.stop_button.isHidden()
    assert not window.bar.kill_button.isHidden()
    with log.open("a", encoding="utf-8") as file:
        file.write(done)
    window.poll()
    assert not window.server.password.isReadOnly() and window.log.button.isEnabled()
    assert not window.bar.players_button.isHidden() and "Running" in window.bar.state.text()

    processes.clear()
    window.poll()
    processes.append((6, [SERVER]))
    window.poll()
    assert closed()
    window.runner.running_since -= 100  # a log that never says it must not lock the app
    window.refresh()
    assert not window.server.password.isReadOnly() and "Running" in window.bar.state.text()


def test_an_update_by_steam_is_noticed(window, library):
    assert not window.updates.newest_build  # also without having looked for one
    set_build(library, "777")
    window.poll()
    assert window.build == "777"


def test_an_old_public_address_is_looked_up_again(window, copied, monkeypatch):
    answers = ["192.0.2.7", "192.0.2.8"]
    monkeypatch.setattr(network, "public_address", lambda: answers.pop(0))
    bar = window.bar.addresses
    for expected in (1, 1):
        bar.copy_public.click()
        wait_until(lambda: len(copied) >= expected)
    bar.copy_public.click()
    assert len(answers) == 1  # still new
    bar.found_at -= addresses.OLD + 1
    count = len(copied)
    bar.copy_public.click()
    wait_until(lambda: len(copied) > count)
    assert copied[-1].startswith("192.0.2.8")


def test_large_text_leaves_room_for_the_state(window, console, monkeypatch):
    """The widths where the bar shows less have to grow with the text."""
    window.resize(1200, 700)
    seen = []
    monkeypatch.setattr(window.bar.addresses, "update_from", lambda *given: seen.append(given[-1]))
    window.bar.fit_bar()
    monkeypatch.setattr(theme, "scale", lambda: 1.5)
    window.bar.fit_bar()
    assert seen == [True, False] and window.bar.logo.isHidden()


def test_a_refused_change_is_tried_again_only_after_a_start(window, console, monkeypatch):
    until = []
    monkeypatch.setattr(live, "change", lambda *given: until.append(given[-1]))
    for racing in (False, True):
        monkeypatch.setattr(window.log, "racing", lambda racing=racing: racing)
        window.commands.change(["level track01_1"], {})
        wait_until(lambda: not window.commands.changing)
    assert until == [window.runner.running_since + live.LOAD_SECONDS, 0]
