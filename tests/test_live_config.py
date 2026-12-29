import shutil
from pathlib import Path

import pytest

from wf2_servergui.core import control, live_config
from wf2_servergui.core.errors import clean, details
from wf2_servergui.core.network import local_address
from wf2_servergui.core.server_config import ServerConfig, set_flag

FIXTURE = Path(__file__).parent / "fixtures/server_config.scnf"


@pytest.fixture
def config(tmp_path):
    shutil.copy(FIXTURE, tmp_path)
    return ServerConfig(tmp_path)


def test_commands(config):
    assert live_config.changes(config) == {} and live_config.problems(config) == []
    config.net.update({"name": "Äiti \"1\"", "password": "", "public address": "a.example:1"})
    config.game["countdown time"] = 45000
    flags = config.game["flags"]
    for flag in live_config.FLAGS:
        flags = set_flag(flags, flag, True)
    config.game["flags"] = flags
    assert live_config.problems(config) == []
    typed = live_config.commands(live_config.changes(config))
    assert set(typed) >= {
        'name Äiti "1"', "password disabled", "public_address a.example:1", "countdown 45",
    }
    assert set(typed[-4:]) <= {
        "race_director 1", "idle_kick 0", "race_end_timer 0", "cup_auto_rotate 1",
        "public_address a.example:1", "countdown 45",
    }


@pytest.mark.parametrize(
    "part, key, value, reason",
    [
        ("net", "game port", 30200, "stop the server"),
        ("net", "log file name", "x.log", "stop the server"),
        ("net", "name", "", "emptied"),
        ("net", "name", " x", "space"),
        ("net", "description", "a\nb", "one line"),
        ("net", "description", "x" * 500, "at most 499"),
        ("net", "password", "disabled", "the word"),
        ("game", "voting time", 11000, "stop the server"),
        ("game", "countdown time", 45500, "whole seconds"),
        ("game", "flags", "event loop disabled", "stop the server"),
    ],
)
def test_what_a_running_server_does_not_take(config, part, key, value, reason):
    getattr(config, part)[key] = value
    (problem,) = live_config.problems(config)
    assert reason in problem


def test_ban_settings_need_a_stop(config):
    config.bans["auto ban report limits"]["censor report limit"] = 77
    (problem,) = live_config.problems(config)
    assert "stop the server" in problem


def test_flags_separated_by_spaces_need_a_stop(config):
    config.game["flags"] = "leader enabled idle kicker disabled"
    config.save(lambda: False)
    config.game["flags"] = set_flag(config.game["flags"], "leader enabled", False)
    assert "separated by spaces" in live_config.problems(config)[0]


def test_apply_checks_the_file(config, monkeypatch):
    sent = []

    def send(_, command):
        sent.append(command)
        other = ServerConfig(config.path.parent)
        other.net["name"] = "New"
        other.path.write_bytes(other.encoded())
        return ""

    monkeypatch.setattr(control, "send", send)
    monkeypatch.setattr(live_config, "WRITE_SECONDS", 0.2)
    before = config.path.read_bytes()
    live_config.apply(config.path.parent, config.path, {"name": "New"}, lambda *_: None)
    (backup,) = config.path.parent.glob("backups/*.bak")
    assert sent == ["name New"] and backup.read_bytes() == before
    with pytest.raises(control.ControlError, match="did not take: countdown time"):
        live_config.apply(
            config.path.parent, config.path, {"name": "New", "countdown time": 50000},
            lambda *_: None,
        )


def test_error_text_has_no_secrets(monkeypatch, tmp_path):
    monkeypatch.setattr(Path, "home", lambda: Path("/home/someone"))
    try:
        raise ValueError("pass 'hunter\\2' 76561200000000011 /home/someone/x")
    except ValueError as error:
        text = details(error, {"Server build": "5"}, ["hunter\\2", ""])
    assert "Server build: 5" in text and "Traceback" in text and "ValueError" in text
    assert "hunter" not in text and "7656" not in text and "~/x" in text
    assert "someone" not in text.replace("someone/x\")", "")  # the source line has no paths


def test_clean_leaves_the_rest(monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: Path("/home/an"))
    text = clean(r"/home/an/a /home/anna Z:\\home\\an\\b line banana an", ["a"])
    assert text == r"~/••••• /home/anna Z:~\\b line banana an"


def test_local_address():
    address = local_address()
    assert address == "" or (address.count(".") == 3 and not address.startswith("127."))


def test_apply_stops_at_a_problem(config, monkeypatch):
    sent = []
    refusal = "This command can't be executed now"
    monkeypatch.setattr(control, "send", lambda _, command: sent.append(command) or refusal)
    apply = (config.path.parent, config.path, {"name": "New", "password": ""}, lambda *_: None)
    with pytest.raises(control.ControlError, match="can't be executed"):
        live_config.apply(*apply)
    assert len(sent) == 1

    def full(_):
        raise OSError("disk full")

    monkeypatch.setattr(live_config, "back_up", full)
    with pytest.raises(control.ControlError, match="No backup could be made: disk full"):
        live_config.apply(*apply)
    assert len(sent) == 1


@pytest.mark.parametrize("flag", live_config.FLAGS)
def test_a_flag_is_looked_up_in_the_file(config, flag):
    for on in (True, False):
        config.game["flags"] = set_flag(config.game["flags"], flag, on)
        config.path.write_bytes(config.encoded())
        assert live_config.not_taken(config.path, {flag: on}) == []
        assert live_config.not_taken(config.path, {flag: not on}) == [flag]
