import os
import shutil
import subprocess
import sys
import time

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
    with pytest.raises(control.ControlError, match="not found"):
        control.start(Settings())


@pytest.mark.parametrize("code, text", [(3, "no running server"), (4, "code 4")])
def test_send_reports_failure(tmp_path, monkeypatch, code, text):
    monkeypatch.setattr(platform, "run_helper", lambda *_: code)
    with pytest.raises(control.ControlError, match=text):
        control.send(tmp_path, "status")


@pytest.mark.parametrize("command", ["", "  ", "a\nb"])
def test_send_refuses_unprintable(tmp_path, command):
    with pytest.raises(control.ControlError):
        control.send(tmp_path, command)


def test_windows_path_under_proton(tmp_path):
    assert linux.windows_path(tmp_path / "a b").startswith("Z:\\")
    assert "/" not in linux.windows_path(tmp_path)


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


def test_proton_start_and_send(proton, library):
    server = library / FOLDER
    call = library / "steamapps/compatdata/3519390/call"
    (server / "Wreckfest2.exe").touch()
    assert linux.last_proton(server, "3519390") == proton
    assert control.start(Settings(extra_arguments="--a")).wait(10) == 0
    assert call.read_text().splitlines() == [
        "run", str(server / "Wreckfest2.exe"), "--local-server", "--a", "1203190"
    ]
    control.send(server, " bot_count 3 ")
    assert call.read_text().splitlines()[:4] == [
        "runinprefix", str(control.HELPER), "Wreckfest 2 Dedicated Server", "bot_count 3"
    ]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows console")
def test_helper_types_into_a_real_console(tmp_path):
    """A copy of cmd.exe stands in for the server."""
    server = tmp_path / "Test Server"
    server.mkdir()
    shutil.copy(os.environ["COMSPEC"], server / "Wreckfest2.exe")
    process = platform.start(server / "Wreckfest2.exe", ["/k"], "", "", "")
    try:
        result = server / "typed.txt"
        deadline = time.monotonic() + 15
        while find_server(server) is None and time.monotonic() < deadline:
            time.sleep(0.1)
        control.send(server, "echo ok>typed.txt")
        while not result.exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        assert result.read_text().strip() == "ok"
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
    process = platform.start(server / "Wreckfest2.exe", ["/k"], "", "", "")
    try:
        control.kill(server)
        process.wait(10)
    except subprocess.TimeoutExpired:
        process.kill()
        raise
