import zipfile
from io import BytesIO

import pytest

from wf2_servergui.core import platform, steam, steamcmd
from wf2_servergui.core.control import ControlError


@pytest.fixture
def valve(monkeypatch):
    """Valve's download, and a SteamCMD that ends with the codes in `codes`."""
    data = BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("steamcmd.exe", "program")
    codes, runs = [], []

    def run(command):
        runs.append(command)
        code = codes.pop(0)
        if code == 0:
            server = steamcmd.Path(command[command.index("+force_install_dir") + 1])
            (server / "steamapps").mkdir(parents=True, exist_ok=True)
            (server / "Wreckfest2.exe").touch()
            manifest = server / "steamapps/appmanifest_3519390.acf"
            manifest.write_text('"buildid" "123"', "utf-8")
        return code

    monkeypatch.setattr(steamcmd, "urlopen", lambda url, timeout: BytesIO(data.getvalue()))
    monkeypatch.setattr(platform, "run_in_window", run)
    monkeypatch.setattr(platform, "processes", lambda: iter(()))
    monkeypatch.setattr(steam, "libraries", lambda: [])
    return codes, runs


@pytest.mark.parametrize("ends", [[0], [7, 8, 0]])
def test_install(tmp_path, valve, ends):
    codes, runs = valve
    codes += ends
    server = tmp_path / "my servers" / steamcmd.FOLDER
    assert steamcmd.install(server) == server
    assert steamcmd.program(server).read_text() == "program"
    assert len(runs) == len(ends) and "anonymous" in runs[0]
    assert steam.server_build(server) == "123"


def test_install_fails(tmp_path, valve):
    valve[0].extend([8, 8, 8])
    with pytest.raises(ControlError, match="did not finish"):
        steamcmd.install(tmp_path / steamcmd.FOLDER)
    with pytest.raises(ControlError, match="no letters such as"):
        steamcmd.install(tmp_path / "Työ" / steamcmd.FOLDER)


def test_no_download(tmp_path, valve, monkeypatch):
    def fail(url, timeout):
        raise OSError("no network")

    monkeypatch.setattr(steamcmd, "urlopen", fail)
    with pytest.raises(ControlError, match="no network"):
        steamcmd.install(tmp_path / steamcmd.FOLDER)


def test_no_update_while_running(tmp_path, valve, monkeypatch):
    server = tmp_path / steamcmd.FOLDER
    server.mkdir()
    running = (5, [str(server / "Wreckfest2.exe")])
    monkeypatch.setattr(platform, "processes", lambda: iter([running]))
    with pytest.raises(ControlError, match="Stop the server"):
        steamcmd.install(server)


def test_not_in_steams_folder(tmp_path, valve, monkeypatch):
    monkeypatch.setattr(steam, "libraries", lambda: [tmp_path / "Steam"])
    with pytest.raises(ControlError, match="belongs to Steam"):
        steamcmd.install(tmp_path / "Steam/steamapps/common" / steamcmd.FOLDER)
    assert not valve[1] and not (tmp_path / "Steam").exists()
