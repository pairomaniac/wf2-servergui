import json
import os
import shutil
from pathlib import Path

import pytest

from wf2_servergui.core.files import SaveRefused
from wf2_servergui.core.server_config import FILE_NAME, ServerConfig, set_flag, split_flags

FIXTURE = Path(__file__).parent / "fixtures" / FILE_NAME


def stopped():
    return False


@pytest.fixture
def path(tmp_path):
    return Path(shutil.copy(FIXTURE, tmp_path))


@pytest.mark.parametrize(
    "change",
    [
        lambda raw: raw,
        lambda raw: raw.replace(b"\n", b"\r\n"),
        lambda raw: b"\xef\xbb\xbf" + raw,
        lambda raw: raw.replace(b"    ", b"\t").rstrip(),
        lambda raw: raw.replace(b'"Fixture"', '"Ä 🏁"'.encode()),
        lambda raw: raw.replace(
            b'"game port"', b'"steam id": 76561190000000001,\n            "game port"'
        ),
    ],
    ids=["as is", "crlf", "bom", "tabs", "unicode", "unknown key"],
)
def test_unedited_save_keeps_every_byte(path, change):
    raw = change(FIXTURE.read_bytes().replace(b"\r\n", b"\n"))
    path.write_bytes(raw)
    ServerConfig(path.parent).save(stopped)
    assert path.read_bytes() == raw


def test_edit_changes_only_that_value(path):
    before = json.loads(path.read_text("utf-8"))
    old = path.read_bytes()
    config = ServerConfig(path.parent)
    config.net["name"] = "New"
    backup = config.save(stopped)
    before["net server config"][0]["name"] = "New"
    after = json.loads(path.read_text("utf-8"))
    assert json.dumps(after) == json.dumps(before)
    assert backup.read_bytes() == old
    config.net["name"] = "Again"
    config.save(stopped)
    assert len(list(path.parent.iterdir())) == 2  # the file and the folder
    assert len(list(path.parent.glob("backups/*"))) == 2


def refused(config, is_running=stopped):
    before = {file: file.read_bytes() for file in config.path.parent.iterdir()}
    with pytest.raises(SaveRefused):
        config.save(is_running)
    assert {file: file.read_bytes() for file in config.path.parent.iterdir()} == before


def test_refuses_while_running(path):
    refused(ServerConfig(path.parent), lambda: True)


def test_refuses_when_changed_on_disk(path):
    config = ServerConfig(path.parent)
    path.write_bytes(path.read_bytes() + b"\n")
    refused(config)


def test_failed_write_leaves_the_file(path, monkeypatch):
    config = ServerConfig(path.parent)
    old = path.read_bytes()
    config.net["name"] = "New"

    def fail(*_):
        raise PermissionError

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(PermissionError):
        config.save(stopped)
    assert path.read_bytes() == old
    assert not list(path.parent.glob("*.tmp"))


@pytest.mark.parametrize(
    "part, key, good, bad",
    [
        ("net", "name", "x" * 47, "ä" * 24),
        ("net", "description", "x" * 511, "x" * 512),
        ("net", "password", "x" * 31, "x" * 32),
        ("net", "log file name", "log.txt", "logs/log.txt"),
        ("net", "game port", 65535, 0),
        ("game", "event loop name", "loop", "loop.becl"),
        ("game", "countdown time", 30000, 29999),
        ("game", "voting time", 30000, 30001),
        ("game", "voting time", 10000, "10000"),
    ],
)
def test_limits(path, part, key, good, bad):
    config = ServerConfig(path.parent)
    getattr(config, part)[key] = good
    assert config.problems() == []
    getattr(config, part)[key] = bad
    assert len(config.problems()) == 1
    refused(config)


def test_ban_limits(path):
    config = ServerConfig(path.parent)
    config.game["auto ban report limits"][0]["censor report limit"] = 0
    config.game["server ban durations"][0]["censor duration"] = 525600
    assert config.problems() == []
    config.game["server ban durations"][0]["censor duration"] = 0
    assert len(config.problems()) == 1


@pytest.mark.parametrize("raw", [b"", b"{", b"[]", b"{}", b"\xff"])
def test_damaged_file_raises_value_error(path, raw):
    path.write_bytes(raw)
    with pytest.raises(ValueError):
        ServerConfig(path.parent)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("", ([], "")),
        ("cup auto rotate", (["cup auto rotate"], "")),
        ("cup auto rotate leader enabled", (["leader enabled", "cup auto rotate"], "")),
        ("leader enabled | new thing|cup auto rotate",
         (["leader enabled", "cup auto rotate"], "new thing")),
        ("Leader enabled", ([], "Leader enabled")),
    ],
)
def test_split_flags(text, expected):
    assert split_flags(text) == expected


@pytest.mark.parametrize(
    "text, flag, on, expected",
    [
        ("", "cup auto rotate", True, "cup auto rotate"),
        ("new thing", "cup auto rotate", True, "new thing | cup auto rotate"),
        ("new thing | cup auto rotate", "cup auto rotate", False, "new thing"),
        ("cup auto rotate|a  b", "cup auto rotate", False, "a  b"),
        ("leader enabled | cup auto rotate | x", "cup auto rotate", False, "leader enabled | x"),
        ("leader enabled cup auto rotate", "event loop disabled", True,
         "leader enabled | cup auto rotate | event loop disabled"),
        ("cup auto rotate leader enabled", "cup auto rotate", False, "leader enabled"),
        ("leader enabled", "leader enabled", True, "leader enabled"),
    ],
)
def test_set_flag(text, flag, on, expected):
    assert set_flag(text, flag, on) == expected
