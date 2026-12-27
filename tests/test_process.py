import os
from pathlib import Path

import pytest

from wf2_servergui.core import platform, process
from wf2_servergui.core.platform import linux

SERVER = Path("/library/steamapps/common/Wreckfest 2 Dedicated Server")


@pytest.mark.parametrize(
    "path, running",
    [
        (r"S:\common\Wreckfest 2 Dedicated Server\Wreckfest2.exe", True),
        (r"S:\common\Wreckfest 2\Wreckfest2.exe", False),
        ("/library/steamapps/common/Wreckfest 2 Dedicated Server/start.sh", False),
        ("python3", False),
        ("Wreckfest2.exe", True),
    ],
)
def test_server_running(monkeypatch, path, running):
    monkeypatch.setattr(platform, "processes", lambda: iter([(1, ["/usr/bin/x"]), (2, [path])]))
    assert (process.find_server(SERVER) is not None) is running


def test_any_folder_counts_when_the_server_is_unknown(monkeypatch):
    monkeypatch.setattr(platform, "processes", lambda: iter([(7, ["/other/Wreckfest2.exe"])]))
    assert process.find_server(None).pid == 7
    assert process.find_server(SERVER) is None


@pytest.mark.parametrize(
    "arguments, mode",
    [(["--server"], "online"), (["--local-server", "--save-dir=x"], "local"), ([], "")],
)
def test_server_mode(arguments, mode):
    assert process.Server(1, ["Wreckfest2.exe", *arguments]).mode == mode


def test_reads_command_lines(tmp_path):
    for pid, command in (("1", b"/proton\0waitforexitandrun\0Wreckfest2.exe\0"), ("2", b"")):
        (tmp_path / pid).mkdir()
        (tmp_path / pid / "cmdline").write_bytes(command)
    (tmp_path / "3").mkdir()
    (tmp_path / "self").mkdir()
    found = list(linux.processes(tmp_path))
    assert [(pid, arguments[0]) for pid, arguments in found] == [(1, "/proton")]


def test_lists_this_process():
    """Runs the real process list, on Windows through the Windows API."""
    assert any(
        pid == os.getpid() and "python" in arguments[0].lower()
        for pid, arguments in platform.processes()
    )
