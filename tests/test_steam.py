import sys

import pytest

from wf2_servergui.core import platform, settings, steam
from wf2_servergui.core.settings import Settings


@pytest.fixture
def library(tmp_path, monkeypatch):
    """A Steam install whose server is in a second library."""
    root = tmp_path / "steam"
    library = tmp_path / "Second library"
    (root / "steamapps").mkdir(parents=True)
    (library / "steamapps/common/Wreckfest 2 Dedicated Server").mkdir(parents=True)
    escaped = str(library).replace("\\", "\\\\")
    (root / "steamapps/libraryfolders.vdf").write_text(f'"0" {{ "path" "{escaped}" }}', "utf-8")
    (library / "steamapps/appmanifest_3519390.acf").write_text(
        '"installdir" "Wreckfest 2 Dedicated Server"', "utf-8"
    )
    monkeypatch.setattr(platform, "steam_roots", lambda: [root])
    monkeypatch.setattr(platform, "config_dir", lambda: tmp_path / "config")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    return library


def local_appdata(library):
    server = library / "steamapps/common/Wreckfest 2 Dedicated Server"
    return platform.local_appdata(server, steam.SERVER_APP)


def test_finds_install_in_second_library(library):
    server = library / "steamapps/common/Wreckfest 2 Dedicated Server"
    assert Settings().find_server() == server
    assert Settings().find_game() is None


@pytest.mark.parametrize(
    "present, expected",
    [([], None), (["WF2"], "WF2"), (["WF2", "Wreckfest 2"], "Wreckfest 2")],
)
def test_save_dir(library, present, expected):
    base = local_appdata(library)
    for name in present:
        (base / name).mkdir(parents=True)
    assert Settings().find_save_dir() == (base / expected if expected else None)


@pytest.mark.skipif(sys.platform == "win32", reason="Proton prefix")
def test_save_dir_is_in_the_proton_prefix(library):
    prefix = library / "steamapps/compatdata/3519390/pfx"
    assert local_appdata(library) == prefix / "drive_c/users/steamuser/AppData/Local"


def test_chosen_folders_win(library, tmp_path):
    chosen = Settings(server_dir=str(tmp_path), save_dir=str(tmp_path / "save"))
    assert chosen.find_server() == tmp_path
    assert chosen.find_save_dir() == tmp_path / "save"


def test_settings_round_trip(library):
    assert settings.load_settings() == Settings()
    stored = Settings(server_dir="/srv/ä", extra_arguments="--disable-eventloop")
    settings.save_settings(stored)
    assert settings.load_settings() == stored


@pytest.mark.parametrize("text", ["", "{", "[]", '{"server_dir": 5, "unknown": 1}'])
def test_damaged_settings_give_defaults(library, text):
    settings.settings_path().parent.mkdir()
    settings.settings_path().write_text(text, "utf-8")
    assert settings.load_settings() == Settings()
