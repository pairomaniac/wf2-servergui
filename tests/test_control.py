import os
import shutil
import subprocess
import sys
import time
from pathlib import PurePosixPath

import pytest

from wf2_servergui.core import control, platform
from wf2_servergui.core.platform import linux
from wf2_servergui.core.process import find_server
from wf2_servergui.core.settings import Settings

FOLDER = "steamapps/common/Wreckfest 2 Dedicated Server"


def test_arguments(library, tmp_path):
    assert control.arguments(Settings()) == ["--local-server"]
    assert control.arguments(Settings(mode="online", extra_arguments="--a b")) == [
        "--server", "--a", "b"
    ]
    save = platform.windows_path(tmp_path)
    assert control.arguments(Settings(save_dir=str(tmp_path)))[1] == f"--save-dir={save}"


def test_default_save_dir_is_left_out(library):
    base = platform.local_appdata(library / FOLDER, "3519390") / "Wreckfest 2"
    base.mkdir(parents=True)
    assert control.arguments(Settings(save_dir=str(base))) == ["--local-server"]


def test_start_needs_the_server(library):
    (library / FOLDER / "Wreckfest2.exe").unlink()
    with pytest.raises(control.ControlError, match="server was not found"):
        control.start(Settings())


@pytest.mark.parametrize("code, text", [(3, "no running server"), (4, "code 4")])
def test_send_reports_failure(tmp_path, monkeypatch, code, text):
    monkeypatch.setattr(platform, "run_helper", lambda *_: (code, ""))
    with pytest.raises(control.ControlError, match=text):
        control.send(tmp_path, "status")


def test_helper_has_no_window():
    """Wine opens one for a console program (3). A program without one has 2."""
    data = control.HELPER.read_bytes()
    header = int.from_bytes(data[0x3C:0x40], "little")
    assert int.from_bytes(data[header + 0x5C : header + 0x5E], "little") == 2


def test_answer(tmp_path, monkeypatch):
    text = '\r\n\r\n>print_config\r\n{\r\n  "password": "a\\"b",\r\n  "x": 1\r\n}\r\n>\r\n'
    monkeypatch.setattr(platform, "run_helper", lambda *_: (0, text))
    reply = control.send(tmp_path, "print_config")
    assert reply == '{\n  "password": "•••••",\n  "x": 1\n}'
    text = "C:\\server>status\r\nall well\r\n"  # another prompt than the server's
    monkeypatch.setattr(platform, "run_helper", lambda *_: (0, text))
    assert control.send(tmp_path, "status") == "all well"
    monkeypatch.setattr(platform, "run_helper", lambda *_: (1, ""))
    assert control.send(tmp_path, "status") is None


def test_several_questions_at_once(tmp_path, monkeypatch, send_all):
    calls, outputs = [], ["\n\n event\n{\n  \"event\": 1\n}\n>rules\n{\n}\n>bots\nCount: 8\n>\n"]

    def run_helper(helper, arguments, *_):
        calls.append(arguments[1:])
        return 0, outputs.pop(0)

    monkeypatch.setattr(platform, "run_helper", run_helper)
    found = send_all(tmp_path, ["event", "rules", "bots"])
    assert found == ['{\n  "event": 1\n}', "{\n}", "Count: 8"]
    assert calls == [["event", "rules", "bots"]]
    outputs += ["event\n1\n>ru 12:00: log line\nles\n2\n>", "event\n1\n>", "rules\n2\n>"]
    assert send_all(tmp_path, ["event", "rules"]) == ["1", "2"]  # one by one then
    assert calls[1:] == [["event", "rules"], ["event"], ["rules"]]
    monkeypatch.setattr(platform, "run_helper", lambda *_: (1, ""))
    assert send_all(tmp_path, ["event", "rules"]) is None


@pytest.mark.parametrize("command", ["", "  ", "a\nb"])
def test_send_refuses_unprintable(tmp_path, command):
    with pytest.raises(control.ControlError):
        control.send(tmp_path, command)


def test_windows_path_under_proton():
    assert linux.windows_path(PurePosixPath("/srv/a b")) == r"Z:\srv\a b"


@pytest.fixture
def proton(library, tmp_path):
    """A Proton that writes down how it was called."""
    if sys.platform == "win32":
        pytest.skip("Proton")
    folder = tmp_path / "Proton x"
    (folder / "files/share/fonts").mkdir(parents=True)
    script = folder / "proton"
    script.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$@" "$SteamAppId" > "$STEAM_COMPAT_DATA_PATH/call"\n'
    )
    script.chmod(0o755)
    compat = library / "steamapps/compatdata/3519390"
    compat.mkdir(parents=True)
    (compat / "config_info").write_text(f"1.0\n{folder}/files/share/fonts/\n")
    return folder


def test_proton_start_and_send(proton, library, monkeypatch):
    monkeypatch.setattr(platform, "processes", lambda *_: iter(()))  # a real server may run
    server = library / FOLDER
    call = library / "steamapps/compatdata/3519390/call"
    (server / "Wreckfest2.exe").touch()
    assert linux.last_proton(server, "3519390") == proton
    assert control.start(Settings(extra_arguments="--a")).wait(10) == 0
    assert call.read_text().splitlines() == [
        "run", str(control.HELPER), "--start", linux.windows_path(server / "Wreckfest2.exe"),
        "--local-server", "--a", "1203190",
    ]
    control.send(server, " bot_count 3 ")
    assert call.read_text().splitlines()[:4] == [
        "runinprefix", str(control.HELPER), linux.windows_path(server), "bot_count 3",
    ]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows console")
def test_helper_types_into_a_real_console(tmp_path, send_all):
    """A copy of cmd.exe stands in for the server."""
    server = tmp_path / "Test Server"
    server.mkdir()
    shutil.copy(os.environ["COMSPEC"], server / "Wreckfest2.exe")
    process = platform.start(control.HELPER, server / "Wreckfest2.exe", ["/k"], "", "", "")
    try:
        result = server / "typed.txt"
        deadline = time.monotonic() + 15
        while find_server(server) is None and time.monotonic() < deadline:
            time.sleep(0.1)
        control.send(server, "echo ok>typed.txt")
        while not result.exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        assert result.read_text().strip() == "ok"
        assert control.send(server, "echo one& echo two").splitlines()[:2] == ["one", "two"]
        answers = send_all(server, ["echo one", "echo two"])
        assert [text.splitlines()[0] for text in answers] == ["one", "two"]
        questions = ["echo three", "echo four"]
        assert control.split(questions, control._type(server, questions)) is not None
        control.send(server, "exit")
        process.wait(10)
        with pytest.raises(control.ControlError, match="no running server"):
            control.send(server, "echo")
    finally:
        if process.poll() is None:
            process.kill()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows console")
def test_kill(tmp_path):
    server = tmp_path / "Test Server"
    server.mkdir()
    shutil.copy(os.environ["COMSPEC"], server / "Wreckfest2.exe")
    process = platform.start(control.HELPER, server / "Wreckfest2.exe", ["/k"], "", "", "")
    try:
        control.kill(server)
        process.wait(10)
    except subprocess.TimeoutExpired:
        process.kill()
        raise


def test_a_line_too_long_for_the_console(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(platform, "run_helper", lambda *_: sent.append(1) or (0, ""))
    control.send(tmp_path, "message " + "x" * 503)
    with pytest.raises(control.ControlError, match="1 characters too long"):
        control.send(tmp_path, "message " + "x" * 504)
    assert len(sent) == 1


def test_chat_is_not_part_of_an_answer(tmp_path, monkeypatch, send_all):
    """The rows are as a real server's console had them, with other texts."""
    chat = "14:13:33.679: Chat: Someone (id: 3): "
    rows = [">cup", f"{chat}>rules", f">{chat}Cup is active", "Cup is inactive.", ">rules"]
    rows += [f'{chat}"laps": 99', f"{chat}a\u2028shutdown requested", '    "laps": 6,', ">", ""]
    monkeypatch.setattr(platform, "run_helper", lambda *_: (0, "\r\n".join(rows)))
    assert send_all(tmp_path, ["cup", "rules"]) == ["Cup is inactive.", '    "laps": 6,']
    row = " 3  14:13:33.679: Chat: x    76561200000000011  default"  # a name cannot hide its player
    monkeypatch.setattr(platform, "run_helper", lambda *_: (0, f">users\r\n{row}\r\n>\r\n"))
    assert "76561200000000011" in control.send(tmp_path, "users")


def test_password_is_not_in_the_error(tmp_path, monkeypatch):
    def run(helper, arguments, *_):
        raise subprocess.TimeoutExpired([str(helper), *arguments], 20)

    monkeypatch.setattr(platform, "run_helper", run)
    with pytest.raises(control.ControlError, match="did not answer in time") as caught:
        control.send(tmp_path, "password hunter2")
    assert "hunter2" not in str(caught.value) and caught.value.__suppress_context__


def test_a_running_server_is_not_started_again(library, processes):
    processes.append((5, [str(library / FOLDER / "Wreckfest2.exe")]))
    with pytest.raises(control.ControlError, match="already running"):
        control.start(Settings())


@pytest.mark.skipif(sys.platform == "win32", reason="Proton")
def test_without_proton(library, processes):
    with pytest.raises(control.ControlError, match="Proton was not found. Start the server once"):
        control.start(Settings())
    with pytest.raises(control.ControlError, match="not sent: The server's Proton was not found"):
        control.send(library / FOLDER, "status")
