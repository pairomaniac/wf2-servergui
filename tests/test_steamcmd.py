import sys
import tarfile
import time
import zipfile
from io import BytesIO
from threading import Timer

import pytest

from wf2_servergui.core import platform, steam, steamcmd
from wf2_servergui.core.control import ControlError


class Process:
    def __init__(self, text, code):
        self.stdout, self.returncode, self.pid = BytesIO(text.encode()), code, 0

    __enter__ = lambda self: self  # noqa: E731
    __exit__ = lambda *_: None  # noqa: E731


ANSWER = """"3519390"
{
	"depots"
	{
		"3519391" { "manifests" { "public" { "gid" "1" } } }
		"branches"
		{
			"public"
			{
				"buildid"		"%s"
				"timeupdated"		"1797598807"
			}
			"beta" { "buildid" "999" }
		}
	}
}
"""


@pytest.fixture
def valve(tmp_path, monkeypatch):
    """Valve's download, and a SteamCMD that ends with the codes in `codes`."""
    data = BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("steamcmd.exe", "program")
    codes, runs = [], []

    def start(command, home):
        runs.append(command)
        code = codes.pop(0)
        if isinstance(code, str):  # what it prints
            return Process(code, 0)
        if code == 0:
            server = steamcmd.Path(command[command.index("+force_install_dir") + 1])
            (server / "steamapps").mkdir(parents=True, exist_ok=True)
            (server / "Wreckfest2.exe").touch()
            manifest = server / "steamapps/appmanifest_3519390.acf"
            manifest.write_text('"buildid" "123"', "utf-8")
        return Process(" Update state (0x61) downloading, progress: 42.17 (1 / 2)\n", code)

    monkeypatch.setattr(platform, "STEAMCMD", ("http://x/steamcmd.zip", "steamcmd.exe"))
    monkeypatch.setattr(platform, "cache_dir", lambda: tmp_path / "cache")
    monkeypatch.setattr(steamcmd, "urlopen", lambda url, timeout: BytesIO(data.getvalue()))
    monkeypatch.setattr(platform, "start_hidden", start)
    monkeypatch.setattr(platform, "end_hidden", lambda process: None)
    monkeypatch.setattr(platform, "processes", lambda *_: iter(()))
    monkeypatch.setattr(steam, "libraries", lambda: [])
    return codes, runs


@pytest.mark.parametrize("ends", [[0], [7, 8, 0]])
def test_install(tmp_path, valve, ends):
    codes, runs = valve
    codes += ends
    server = tmp_path / "my servers" / steamcmd.FOLDER
    said = []
    assert steamcmd.install(server, said.append) == server
    assert said == ["42"] * len(ends)
    assert steamcmd.program(server).read_text() == "program"
    assert len(runs) == len(ends) and "anonymous" in runs[0]
    assert steam.server_build(server) == "123"


def test_install_fails(tmp_path, valve):
    valve[0].extend([8, 8, 8])
    with pytest.raises(ControlError, match="did not finish"):
        steamcmd.install(tmp_path / steamcmd.FOLDER)
    with pytest.raises(ControlError, match="no letters such as"):
        steamcmd.install(tmp_path / "Työ" / steamcmd.FOLDER)


def test_a_failed_update_is_no_success(tmp_path, valve):
    """The old server is still there."""
    server = tmp_path / steamcmd.FOLDER
    server.mkdir()
    (server / "Wreckfest2.exe").touch()
    valve[0].extend([8, 8, 8])
    with pytest.raises(ControlError, match="did not finish"):
        steamcmd.install(server)


def test_no_download(tmp_path, valve, monkeypatch):
    def fail(url, timeout):
        raise OSError("no network")

    monkeypatch.setattr(steamcmd, "urlopen", fail)
    with pytest.raises(ControlError, match="no network"):
        steamcmd.install(tmp_path / steamcmd.FOLDER)


def test_a_download_that_was_cut_off_starts_again(tmp_path, monkeypatch):
    """The program counts as there only with all of its files."""
    packed = BytesIO()
    with tarfile.open(fileobj=packed, mode="w:gz") as archive:
        for name in ("steamcmd.sh", "linux32/steamcmd"):
            file = tarfile.TarInfo(name)
            file.size = 3
            archive.addfile(file, BytesIO(b"abc"))
    monkeypatch.setattr(platform, "STEAMCMD", ("https://x/steamcmd.tar.gz", "steamcmd.sh"))
    monkeypatch.setattr(steamcmd, "urlopen", lambda *_, **__: BytesIO(packed.getvalue()))
    program, unpack, order = tmp_path / "steamcmd/steamcmd.sh", tarfile.TarFile.extractall, []

    def full(archive, path, files, **how):
        order.extend(file.name for file in files)
        unpack(archive, path, files, **how)
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(tarfile.TarFile, "extractall", full)
        with pytest.raises(ControlError, match="disk full"):
            steamcmd.prepare(program)
    assert order[-1] == "steamcmd.sh" and not program.exists()
    steamcmd.prepare(program)
    assert program.is_file() and (program.parent / "linux32/steamcmd").is_file()


def test_no_update_while_running(tmp_path, valve, monkeypatch):
    server = tmp_path / steamcmd.FOLDER
    server.mkdir()
    running = (5, [str(server / "Wreckfest2.exe")])
    monkeypatch.setattr(platform, "processes", lambda *_: iter([running]))
    with pytest.raises(ControlError, match="Stop the server"):
        steamcmd.install(server)


def test_not_in_steams_folder(tmp_path, valve, monkeypatch):
    monkeypatch.setattr(steam, "libraries", lambda: [tmp_path / "Steam"])
    with pytest.raises(ControlError, match="belongs to Steam"):
        steamcmd.install(tmp_path / "Steam/steamapps/common" / steamcmd.FOLDER)
    assert not valve[1] and not (tmp_path / "Steam").exists()


def test_newest_build(valve):
    codes, runs = valve
    codes += ["Updating SteamCMD", ANSWER % 250]
    program = steamcmd.checker(None)
    assert steamcmd.newest_build(program) == "250"
    assert program.is_file() and len(runs) == 2 and "+app_info_print" in runs[0]
    codes += ["", "", ""]
    with pytest.raises(ControlError, match="did not say"):
        steamcmd.newest_build(program)


@pytest.mark.parametrize(
    "newest, installed, newer",
    [("250", "100", True), ("1000", "999", True), ("100", "100", False), ("99", "100", False),
     ("", "100", False), ("250", "", False)],
)
def test_is_newer(newest, installed, newer):
    assert steamcmd.is_newer(newest, installed) == newer


@pytest.mark.skipif(sys.platform == "win32", reason="a shell script")
def test_a_hung_steamcmd_is_ended(tmp_path):
    script = tmp_path / "steamcmd.sh"
    script.write_text("#!/bin/sh\necho one\nsleep 30 &\nwait\n")
    script.chmod(0o755)
    start = time.monotonic()
    code, output = steamcmd.run([str(script)], limit=1)
    assert output == "one\n" and code != 0 and time.monotonic() - start < 10


def test_cancel_ends_the_program_at_once(tmp_path):
    """A real program that starts another, as SteamCMD does. Its output ends only with both."""
    code = "import subprocess, sys; print('one', flush=True); "
    code += "subprocess.run([sys.executable, '-c', 'import time; time.sleep(30)'])"
    download = steamcmd.Download()
    begin = time.monotonic()
    Timer(1, download.cancel).start()
    process = platform.start_hidden([sys.executable, "-c", code], tmp_path / "home")
    download.follow(process)
    assert process.stdout.read().split() == [b"one"]
    assert process.wait(10) != 0 and time.monotonic() - begin < 15


def test_cancelled_install(tmp_path, valve):
    codes, runs = valve
    codes += [8, 8, 8]
    download = steamcmd.Download()
    with pytest.raises(steamcmd.Cancelled, match="kept"):
        steamcmd.install(tmp_path / steamcmd.FOLDER, lambda _: download.cancel(), download)
    assert len(runs) == 1
