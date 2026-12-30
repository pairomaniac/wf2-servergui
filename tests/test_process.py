import os
import subprocess
import sys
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
    monkeypatch.setattr(platform, "processes", lambda *_: iter([(1, ["/usr/bin/x"]), (2, [path])]))
    assert (process.find_server(SERVER) is not None) is running


def test_any_folder_counts_when_the_server_is_unknown(monkeypatch):
    monkeypatch.setattr(platform, "processes", lambda *_: iter([(7, ["/other/Wreckfest2.exe"])]))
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
    found = list(linux.processes(proc=str(tmp_path)))
    assert [(pid, arguments[0]) for pid, arguments in found] == [(1, "/proton")]
    assert [pid for pid, _ in linux.processes("wreckfest2.EXE", str(tmp_path))] == [1]
    assert not list(linux.processes("other.exe", str(tmp_path)))


def test_lists_this_process():
    """Runs the real process list, on Windows through the Windows API."""
    assert any(
        pid == os.getpid() and "python" in arguments[0].lower()
        for pid, arguments in platform.processes()
    )
    own = Path(sys.executable).resolve().name
    assert os.getpid() in [pid for pid, _ in platform.processes(own if os.name == "nt" else "")]
    assert os.getpid() not in [pid for pid, _ in platform.processes("no such program.exe")]


def test_how_a_program_was_started():
    """Also from the real list. The top bar says from it whether the server is online."""
    given = ["--server", "--save-dir=a b\\ä"]
    code = "import sys; print(flush=True); sys.stdin.read()"
    child = subprocess.Popen(
        [sys.executable, "-c", code, *given], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )
    try:
        child.stdout.readline()  # it runs
        (listed,) = [arguments for pid, arguments in platform.processes() if pid == child.pid]
        found = [*listed, *platform.process_arguments(child.pid)]
        assert [each for each in found[1:] if each] == ["-c", code, *given]
        assert process.Server(child.pid, found).mode == "online"
    finally:
        child.communicate(b"", 10)


def test_two_servers_with_the_same_folder_name(tmp_path, monkeypatch):
    mine, other = (tmp_path / name / SERVER.name for name in ("a", "b"))
    for folder in (mine, other):
        folder.mkdir(parents=True)
    program = str(other / "Wreckfest2.exe")
    if os.name != "nt":
        program = linux.windows_path(other / "Wreckfest2.exe")
    monkeypatch.setattr(platform, "processes", lambda *_: iter([(1, [program])]))
    assert process.find_server(other).pid == 1
    assert process.find_server(mine) is None


@pytest.mark.skipif(os.name == "nt", reason="the drives of a Proton prefix")
def test_steams_drive_leads_to_the_folder(tmp_path, monkeypatch):
    """Steam starts the server from S:, a link in the prefix to the library."""
    steamapps = tmp_path / "library/steamapps"
    mine = steamapps / "common" / SERVER.name
    other = tmp_path / "x/common" / SERVER.name
    for folder in (mine, other):
        folder.mkdir(parents=True)
    drives = steamapps / "compatdata/3519390/pfx/dosdevices"
    drives.mkdir(parents=True)
    path = rf"S:\common\{SERVER.name}\Wreckfest2.exe"
    monkeypatch.setattr(platform, "processes", lambda *_: iter([(1, [path])]))
    assert process.find_server(mine)  # without the link only the name is known
    (drives / "s:").symlink_to(steamapps)
    assert process.find_server(mine)
    (drives / "s:").unlink()
    (drives / "s:").symlink_to(tmp_path / "x")
    assert process.find_server(mine) is None
