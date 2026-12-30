import pytest

from wf2_servergui.core import control, players
from wf2_servergui.core.players import Player
from wf2_servergui.core.privileges import NO_ROLE

HEADER = "player-id, name              user-id, role                status\n"
ANNA = Player(3, "Anna B", 76561200000000021, "default", "Connected")
BEN = Player(12, "Ben", 76561200000000022, "admin", "Connected")


def users(*listed):
    """In the format that is in Wreckfest2.exe."""
    return HEADER + "\n".join(
        f" {p.number:<2} {p.name:<25} {p.steam_id:<16} {p.role:<10} {p.status}" for p in listed
    )


@pytest.fixture
def server(monkeypatch):
    """The players that are on it, and what was typed. Kicking works."""
    on, typed = [ANNA, BEN], []

    def send(folder, command):
        typed.append(command)
        if command == "users":
            return users(*on)
        if command.startswith("ban "):  # the server kicks them itself
            on[:] = [p for p in on if str(p.steam_id) not in command]
        if command.startswith("kick "):
            on[:] = [p for p in on if p.number != int(command[5:])]
        return ""

    monkeypatch.setattr(control, "send", send)
    monkeypatch.setattr(players, "LEAVE_PAUSE", 0)
    return on, typed


def ignore(command, answer):
    pass


def test_parse():
    assert players.parse(users(ANNA, BEN)) == [ANNA, BEN]
    assert players.parse(HEADER) == players.parse("No clients.") == []
    assert players.parse("00:07:06.236: Player joined: 12, x\n" + users(BEN)) == [BEN]


@pytest.mark.parametrize(
    "name",
    [
        "7 76561200000000099 admin",
        "a name that is longer than its column",
        "<b>x</b>",
        "Мария",
        "12 34",
    ],
)
def test_names_cannot_pass_for_other_columns(name):
    player = Player(5, name, 76561200000000023, "default", "Connected")
    assert players.parse(users(player)) == [player]


def test_unknown_row_is_an_error(server, monkeypatch, tmp_path):
    monkeypatch.setattr(control, "send", lambda *_: HEADER + "something else")
    with pytest.raises(control.ControlError, match="not understood: something else"):
        players.read(tmp_path)
    monkeypatch.setattr(control, "send", lambda *_: None)
    with pytest.raises(control.ControlError, match="own console window"):
        players.read(tmp_path)


def test_kick(server, tmp_path):
    assert players.kick(tmp_path, ANNA, ignore) == [BEN]
    assert server[1] == ["users", "kick 3", "users"]


def test_kick_does_not_hit_who_got_the_number_next(server, tmp_path):
    on, typed = server
    other = Player(3, "Cleo", 76561200000000023, "default", "Connected")
    on[0] = other
    assert players.kick(tmp_path, ANNA, ignore) == [other, BEN]
    on.append(Player(4, *(ANNA.name, ANNA.steam_id, ANNA.role, ANNA.status)))
    with pytest.raises(control.ControlError, match="joined again"):
        players.kick(tmp_path, ANNA, ignore)
    assert typed == ["users", "users"]


def test_kick_that_did_nothing(monkeypatch, server, tmp_path):
    monkeypatch.setattr(control, "send", lambda _, c: users(ANNA) if c == "users" else "")
    with pytest.raises(control.ControlError, match="still on it"):
        players.kick(tmp_path, ANNA, ignore)


@pytest.mark.parametrize(
    ("kind", "minutes", "command"),
    [
        ("suspended", 60, "ban 76561200000000021,60"),
        ("suspended", None, "ban 76561200000000021"),
        ("silenced", 5, "silence 76561200000000021,5"),
        ("censored", None, "censor 76561200000000021"),
    ],
)
def test_ban(server, tmp_path, kind, minutes, command):
    left = players.ban(tmp_path, ANNA, kind, minutes, ignore)
    assert server[1][0] == command
    assert left == ([BEN] if kind == "suspended" else [ANNA, BEN])


def test_unban(monkeypatch, tmp_path):
    typed, answers = [], ["12:00:01.123: 76561200000000021 unbanned", None, ""]
    monkeypatch.setattr(control, "send", lambda _, c: typed.append(c) or answers.pop(0))
    players.unban(tmp_path, ANNA.steam_id, ignore)
    players.unban(tmp_path, ANNA.steam_id, ignore)  # the answer is in the server's window
    with pytest.raises(control.ControlError, match="did not unban"):
        players.unban(tmp_path, ANNA.steam_id, ignore)
    assert typed == ["pardon 76561200000000021"] * 3


def test_stricter_ban_stays(monkeypatch, tmp_path):
    text = "Ban ignored. User already has a worse ban type. Pardon first."
    monkeypatch.setattr(control, "send", lambda *_: text)
    with pytest.raises(control.ControlError, match="stricter ban"):
        players.ban(tmp_path, ANNA, "silenced", 5, ignore)


def test_set_role(monkeypatch, tmp_path):
    typed, answers = [], ["x role set to vip", None, "Invalid role x."]
    monkeypatch.setattr(control, "send", lambda _, c: typed.append(c) or answers.pop(0))
    players.set_role(tmp_path, ANNA.steam_id, "vip", ignore)
    players.set_role(tmp_path, ANNA.steam_id, NO_ROLE, ignore)
    with pytest.raises(control.ControlError, match="Invalid role"):
        players.set_role(tmp_path, ANNA.steam_id, "x", ignore)
    assert typed[:2] == ["role 76561200000000021,vip", "role 76561200000000021,default"]
