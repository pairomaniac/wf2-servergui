import json
import shutil

import pytest
from helpers import FIXTURE, SERVER, START, FakeProcess, stored, wait_until
from PySide6.QtWidgets import QMessageBox

from wf2_servergui.core import (
    control,
    logfile,
)
from wf2_servergui.core.server_config import write_first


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
    window.foot.save_button.click()
    assert "Problem" not in window.notice.text()


def test_failed_start_shows_the_errors(logging, save_dir, monkeypatch):
    class Process:
        def poll(self):
            log_errors(save_dir, 1)
            return 3

    errors = []
    monkeypatch.setattr(logging, "show_error", lambda title, text: errors.append(text))
    monkeypatch.setattr(control, "start", lambda settings: Process())
    logging.runner.start_server()
    logging.poll()
    assert errors and "code 3" in errors[0]


def test_chat(window, processes, monkeypatch):
    commands = []
    monkeypatch.setattr(control, "send", lambda folder, text: commands.append(text))
    assert not window.log.chat_button.isEnabled()
    processes.append((5, [SERVER]))
    window.poll()
    window.log.line.setText("hello there")
    window.log.chat_button.click()
    wait_until(lambda: commands == ["message hello there"])


def test_start_adds_a_log_file(window, save_dir, errors, monkeypatch):
    monkeypatch.setattr(control, "start", lambda settings: FakeProcess())
    expected = stored(save_dir)
    expected["net server config"][0]["log file name"] = "server.log"
    window.bar.start_button.click()
    assert stored(save_dir) == expected
    assert len(list(save_dir.glob("backups/*.bak"))) == 1
    assert "Starting" in window.bar.state.text() and not window.dirty and not errors


def test_start_keeps_the_log_file(window, save_dir, monkeypatch):
    monkeypatch.setattr(control, "start", lambda settings: FakeProcess())
    window.server.log_file.setText("mine.log")
    window.server.log_file.textEdited.emit("mine.log")
    window.foot.save_button.click()
    window.bar.start_button.click()
    assert stored(save_dir)["net server config"][0]["log file name"] == "mine.log"


def test_start_without_a_log_file_if_it_cannot_be_saved(window, save_dir, errors, monkeypatch):
    started = []
    monkeypatch.setattr(control, "start", lambda settings: started.append(1) or FakeProcess())
    text = (save_dir / FIXTURE.name).read_text("utf-8").replace("Test Server", "Changed")
    (save_dir / FIXTURE.name).write_text(text, "utf-8")
    window.bar.start_button.click()
    assert started and not errors
    assert stored(save_dir)["net server config"][0]["log file name"] == ""


def test_the_first_start_after_a_reset_has_a_log(window, save_dir, processes, errors, monkeypatch):
    monkeypatch.setattr(control, "start", lambda settings: FakeProcess())
    for name in ("server_config.scnf", "default_loop.becl"):
        (save_dir / name).unlink()
    window.reload()
    assert window.config is None
    window.bar.start_button.click()
    assert stored(save_dir)["net server config"][0]["log file name"] == "server.log"
    assert window.config and all(window.tabs.isTabEnabled(tab) for tab in range(5))
    assert not window.config.problems() and not window.dirty and not errors
    processes.append((5, [SERVER]))
    (save_dir / "server.log").write_text("30-12-2026 01:02:03.004: Server Started\n", "utf-8")
    window.poll()
    assert "Server Started" in window.log.text.toPlainText()


def test_the_very_first_start_has_a_log(window, save_dir, errors, monkeypatch):
    monkeypatch.setattr(control, "start", lambda settings: FakeProcess())
    shutil.rmtree(save_dir)
    window.reload()
    assert window.save_dir is None and "save folder was not found" in window.notice.text()
    window.bar.start_button.click()
    assert stored(save_dir)["net server config"][0]["log file name"] == "server.log"
    assert window.save_dir == save_dir and window.config and not errors
    assert "not found" not in window.notice.text()


def test_a_config_that_is_there_is_never_replaced(tmp_path):
    (tmp_path / "server_config.scnf").write_text("{ damaged", "utf-8")
    assert not write_first(tmp_path)
    assert (tmp_path / "server_config.scnf").read_text("utf-8") == "{ damaged"


def test_start_puts_a_large_log_aside(window, save_dir, processes, monkeypatch):
    monkeypatch.setattr(control, "start", lambda settings: FakeProcess())
    monkeypatch.setattr(logfile, "MAX_SIZE", 10)
    (save_dir / "server.log").write_bytes(b"x" * 11)
    processes.append((5, [SERVER]))
    window.runner.add_log_file()  # refused while it runs
    window.runner.put_log_aside()
    assert (save_dir / "server.log").exists()
    processes.clear()
    window.poll()
    window.bar.start_button.click()
    assert not (save_dir / "server.log").exists()
    assert len(list(save_dir.glob("server-*.log"))) == 1


@pytest.mark.parametrize("command", ["exit", " Quit"])
def test_exit_asks_first(window, console, monkeypatch, command):
    _, typed = console
    button = QMessageBox.StandardButton
    answers = [button.Cancel, button.Yes]
    monkeypatch.setattr(QMessageBox, "warning", lambda *_: answers.pop(0))
    for _ in range(2):
        window.log.line.setText(command)
        window.log.line.returnPressed.emit()
    wait_until(lambda: typed)
    assert typed == [command.strip()] and not answers
    window.log.line.setText("exit")
    window.log.chat_button.click()  # only a message
    wait_until(lambda: len(typed) == 2)
    assert typed[1] == "message exit"


@pytest.mark.parametrize(
    "answer, place", [("ok", "the Log tab"), (None, "the server's own window")]
)
def test_where_the_answer_is(window, console, answer, place):
    answers, _ = console
    answers["status"] = answer
    window.runner.send_command("status")
    wait_until(lambda: "Sent." in window.foot.message)
    assert window.foot.message == f"Sent. The server's answer is in {place}."
