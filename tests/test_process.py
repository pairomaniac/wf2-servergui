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
    monkeypatch.setattr(platform, "processes", lambda: iter([["/usr/bin/x"], [path]]))
    assert (process.server_arguments(SERVER) is not None) is running


def test_any_folder_counts_when_the_server_is_unknown(monkeypatch):
    monkeypatch.setattr(platform, "processes", lambda: iter([["/other/Wreckfest2.exe"]]))
    assert process.server_arguments(None) == ["/other/Wreckfest2.exe"]
    assert process.server_arguments(SERVER) is None


@pytest.mark.parametrize(
    "arguments, mode",
    [(["--server"], "online"), (["--local-server", "--save-dir=x"], "local"), ([], "")],
)
def test_server_mode(arguments, mode):
    assert process.server_mode(["Wreckfest2.exe", *arguments]) == mode


def test_reads_command_lines(tmp_path):
    for pid, command in (("1", b"/proton\0waitforexitandrun\0Wreckfest2.exe\0"), ("2", b"")):
        (tmp_path / pid).mkdir()
        (tmp_path / pid / "cmdline").write_bytes(command)
    (tmp_path / "3").mkdir()
    (tmp_path / "self").mkdir()
    found = list(linux.processes(tmp_path))
    assert [arguments[0] for arguments in found] == ["/proton"]


def test_lists_this_process():
    """Runs the real process list, on Windows through the Windows API."""
    assert any("python" in arguments[0].lower() for arguments in platform.processes())
