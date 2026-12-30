import json
import time

import pytest
from helpers import ID, SERVER, START, key, set_build, wait_until
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QMessageBox,
)

from wf2_servergui.core import (
    control,
    players,
)
from wf2_servergui.ui import roles_tab
from wf2_servergui.ui.players_dialog import PlayersDialog
from wf2_servergui.ui.roles_tab import until


def test_untested_build_may_have_other_roles(window, library, save_dir):
    entry = {"platform id": ID, "role": "boss"}
    path = save_dir / "server_privilege.sprv"
    path.write_text(json.dumps({"roles": [entry], "bans": []}), "utf-8")
    window.reload()
    assert "will not start. Role boss" in window.notice.text()
    set_build(library, "5")
    window.reload()
    assert "will not start" not in window.notice.text() and "role boss" in window.news.text()
    window.roles.ban_id.setText(str(ID))
    window.roles.ban_add.click()
    window.foot.save_button.click()
    assert json.loads(path.read_text("utf-8"))["roles"][0]["role"] == "boss"


def privileges(save_dir):
    return json.loads((save_dir / "server_privilege.sprv").read_text("utf-8"))


def test_roles_and_bans(window, save_dir):
    roles = window.roles
    roles.role_id.setText(f" {ID} ")
    roles.role_add.click()
    roles.ban_id.setText(str(ID + 2))
    roles.permanent.setChecked(True)
    roles.ban_add.click()
    roles.permanent.setChecked(False)
    roles.ban_id.setText(str(ID + 3))
    roles.minutes.setValue(60)
    roles.ban_type.setCurrentText("Censored")
    roles.ban_add.click()
    window.foot.save_button.click()
    data = privileges(save_dir)
    assert data["bbmeta"] == "sprv v0 n1"
    assert data["roles"] == [{"bbmeta": "ssrl v0 n1", "platform id": ID, "role": "admin"}]
    first, second = data["bans"]
    assert first == {
        "bbmeta": "sban v0 n2",
        "banned id": ID + 2,
        "last moderator id": 0,
        "unban time point": 18446744073709551615,
        "times banned": 1,
        "ban type": "suspended",
    }
    assert second["ban type"] == "censored"
    assert abs(second["unban time point"] / 1000 - time.time() - 3600) < 60
    assert roles.roles.item(0, 0).text() == str(ID)
    assert roles.bans.item(0, 2).text() == "Permanent"

    roles.roles.selectRow(0)
    roles.role.setCurrentText("Moderator")
    roles.role_add.click()
    roles.bans.selectRow(0)
    roles.ban_remove.click()
    window.foot.save_button.click()
    data = privileges(save_dir)
    assert data["roles"] == [{"bbmeta": "ssrl v0 n1", "platform id": ID, "role": "moderator"}]
    assert data["bans"] == [{"bbmeta": "sban v0 n1", **second}]


def test_unknown_role_blocks_saving(window, save_dir):
    """The server does not start with one. Version 0.1 of the GUI offered Leader."""
    entry = {"bbmeta": "ssrl v0 n1", "platform id": ID, "role": "leader"}
    path = save_dir / "server_privilege.sprv"
    path.write_text(json.dumps({"roles": [entry], "bans": []}), "utf-8")
    window.reload()
    roles = window.roles
    assert roles.role.findText("Leader") < 0
    assert "will not start. Role leader" in window.notice.text()
    roles.ban_id.setText(str(ID))
    roles.ban_add.click()
    assert "role leader" in window.foot.changes.text() and not window.foot.save_button.isEnabled()
    roles.role_id.setText(str(ID))
    roles.role.setCurrentText("VIP")
    roles.role_add.click()
    assert window.foot.save_button.isEnabled()


def test_default_role_is_no_problem(window, save_dir):
    """The server starts with it. It means no role, so it is not offered."""
    entry = {"bbmeta": "ssrl v0 n1", "platform id": ID, "role": "default"}
    path = save_dir / "server_privilege.sprv"
    path.write_text(json.dumps({"roles": [entry], "bans": []}), "utf-8")
    window.reload()
    assert "will not start" not in window.notice.text()
    assert window.roles.role.findText("Default") < 0
    window.roles.ban_id.setText(str(ID + 1))
    window.roles.ban_add.click()
    window.foot.save_button.click()
    data = privileges(save_dir)
    assert data["roles"][0]["role"] == "default" and len(data["bans"]) == 1


def test_tag_version_is_kept(window, save_dir):
    data = {"roles": [{"bbmeta": "ssrl v3 n1", "platform id": ID, "role": "vip"}], "bans": []}
    (save_dir / "server_privilege.sprv").write_text(json.dumps(data), "utf-8")
    window.reload()
    window.roles.role_id.setText(str(ID + 1))
    window.roles.role_add.click()
    window.foot.save_button.click()
    assert [entry.get("bbmeta") for entry in privileges(save_dir)["roles"]] == ["ssrl v3 n2", None]


def test_bad_steam_id(window, monkeypatch):
    shown = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: shown.append(args[2]))
    for text in ("", "abc", "123", "76561190000000001"):
        window.roles.role_id.setText(text)
        window.roles.role_add.click()
    assert len(shown) == 4 and not window.dirty


@pytest.mark.parametrize(
    "text, problem", [("{", "cannot be read"), ('{"roles": [5]}', "roles: not a list of objects")]
)
def test_damaged_roles_file(window, save_dir, text, problem):
    (save_dir / "server_privilege.sprv").write_text(text, "utf-8")
    window.reload()
    assert problem in window.roles.error.text()
    assert not window.roles.role_add.isEnabled()
    assert window.server.name.text() == "Test Server"


def test_picked_ban_keeps_its_duration(window):
    roles = window.roles
    roles.file.set_ban(ID, "suspended", None)
    roles.file.set_ban(ID + 1, "suspended", 60)
    roles.show_file()
    for row in (0, 1):
        roles.bans.selectRow(row)
        roles.ban_type.setCurrentText("Silenced")
        roles.ban_add.click()
    first, second = roles.file.bans
    assert first["ban type"] == second["ban type"] == "silenced"
    assert first["unban time point"] == 2**64 - 1
    assert abs(second["unban time point"] / 1000 - time.time() - 3600) < 90


def test_changing_a_role_adds_missing_tags(window, save_dir):
    """The server hangs at start without them."""
    ban = {"banned id": ID, "unban time point": 2**64 - 1, "ban type": "censored"}
    data = {"roles": [{"platform id": ID, "role": "vip"}], "bans": [ban]}
    (save_dir / "server_privilege.sprv").write_text(json.dumps(data), "utf-8")
    window.reload()
    window.roles.role_id.setText(str(ID))
    window.roles.role_add.click()
    window.foot.save_button.click()
    data = privileges(save_dir)
    assert data["roles"][0]["bbmeta"] == "ssrl v0 n1"
    assert data["bans"][0]["bbmeta"] == "sban v0 n1"


def test_players(window, processes, errors, monkeypatch):
    anna = players.Player(3, "<b>Anna</b>", 76561200000000021, "admin", "Connected")
    ben = players.Player(4, "Ben", 76561200000000022, "default", "Connected")
    done, asked = [], []
    monkeypatch.setattr(players, "read", lambda folder: [anna, ben])

    def ban(folder, player, *values):
        done.append((player, *values[:2]))
        return [ben]

    def kick(folder, player, answered):
        raise control.ControlError("still on it")

    def answer(box):
        asked.append((box.text(), box.textFormat()))
        return QMessageBox.StandardButton.Yes

    monkeypatch.setattr(players, "ban", ban)
    monkeypatch.setattr(players, "kick", kick)
    monkeypatch.setattr(QMessageBox, "exec", answer)
    assert window.bar.players_button.isHidden()
    processes.append((5, [SERVER]))
    window.poll()
    window.bar.players_button.click()
    dialog = window.commands.players_dialog
    assert "Reading" in dialog.note.text() and not dialog.refresh_button.isEnabled()
    wait_until(lambda: dialog.ready)
    assert dialog.table.rowCount() == 2 and "2 players" in dialog.note.text()
    assert not dialog.kick_button.isEnabled() and not dialog.ban_button.isEnabled()
    dialog.table.selectRow(0)
    dialog.minutes.setValue(30)
    dialog.ban_button.click()
    assert "<b>Anna</b>" in asked[0][0] and "for 30 min?" in asked[0][0]
    assert "stops being Admin" in asked[0][0] and asked[0][1] == Qt.TextFormat.PlainText
    wait_until(lambda: dialog.ready)
    assert done == [(anna, "suspended", 30)]
    assert dialog.table.rowCount() == 1 and "1 player," in dialog.note.text()
    assert not dialog.kick_button.isEnabled()  # nobody is chosen now
    typed = []
    monkeypatch.setattr(control, "send", lambda _, text: typed.append(text) or "role set to vip")
    monkeypatch.setattr(players, "read", lambda folder: [ben])
    dialog.table.selectRow(0)
    assert dialog.role.currentText() == "No role"
    dialog.role.setCurrentText("VIP")
    dialog.role_button.click()
    wait_until(lambda: dialog.ready)
    assert typed == [f"role {ben.steam_id},vip"]
    dialog.table.selectRow(0)
    dialog.kick_button.click()
    wait_until(lambda: dialog.ready)
    assert errors == ["still on it"]
    assert dialog.player() == ben  # the list and the choice stay
    dialog.reject()
    window.commands.show_players(dialog, [anna], "")
    assert dialog.table.rowCount() == 1


def test_unban_while_running(window, processes, save_dir, errors, monkeypatch):
    roles, typed = window.roles, []
    for number, permanent in ((1, True), (2, False)):
        roles.ban_id.setText(str(ID + number))
        roles.permanent.setChecked(permanent)
        roles.ban_add.click()
    roles.file.bans[1]["unban time point"] = 1000  # over
    window.foot.save_button.click()
    before = (save_dir / "server_privilege.sprv").read_bytes()
    monkeypatch.setattr(control, "send", lambda _, text: typed.append(text) or "")
    processes.append((5, [SERVER]))
    window.poll()
    assert roles.ban_remove.text() == "Unban" and not roles.ban_remove.isEnabled()
    roles.bans.selectRow(1)
    assert not roles.ban_remove.isEnabled()
    roles.bans.selectRow(0)
    assert roles.ban_remove.isEnabled()
    roles.ban_remove.click()
    wait_until(lambda: errors)
    assert typed == [f"pardon {ID + 1}"] and "did not unban" in errors[0]
    assert (save_dir / "server_privilege.sprv").read_bytes() == before  # the server writes it
    processes.clear()
    window.poll()
    assert roles.ban_remove.text() == "Remove"


def test_roles_and_bans_while_running(window, processes, save_dir, errors, monkeypatch):
    roles, typed = window.roles, []
    roles.role_id.setText(str(ID))
    roles.role_add.click()
    window.foot.save_button.click()
    before = (save_dir / "server_privilege.sprv").read_bytes()

    def send(folder, text):
        typed.append(text)
        return "x role set to y" if text.startswith("role") else "Ban ignored."

    monkeypatch.setattr(control, "send", send)
    processes.append((5, [SERVER]))
    window.poll()
    roles.role_id.setText(str(ID + 1))
    roles.role.setCurrentText("Moderator")
    roles.role_add.click()
    wait_until(lambda: typed == [f"role {ID + 1},moderator"])
    roles.roles.selectRow(0)
    roles.role_remove.click()
    wait_until(lambda: typed[1:] == [f"role {ID},default"])
    roles.ban_id.setText(str(ID + 2))
    roles.minutes.setValue(30)
    roles.ban_add.click()
    wait_until(lambda: errors)
    assert typed[2:] == [f"ban {ID + 2},30"] and "stricter ban" in errors[0]
    assert not window.dirty  # the server writes the file
    assert (save_dir / "server_privilege.sprv").read_bytes() == before


def test_enter_adds_a_role(window, save_dir):
    roles = window.roles
    window.tabs.setCurrentWidget(window.roles_page)
    roles.role_id.setText(str(ID))
    key(roles.role_id, Qt.Key.Key_Return)
    assert roles.roles.rowCount() == 1
    roles.roles.selectRow(0)
    key(roles.roles, Qt.Key.Key_Delete)
    assert roles.roles.rowCount() == 0


def test_list_follows_the_server_while_something_else_is_unsaved(window, console, save_dir):
    window.server.name.setText("Other")
    window.server.name.textEdited.emit("Other")
    assert window.dirty
    path = save_dir / "server_privilege.sprv"
    path.write_text(json.dumps({"roles": [{"platform id": ID, "role": "admin"}], "bans": []}))
    window.roles_changed("")
    assert window.roles.roles.rowCount() == 1
    assert window.dirty and window.server.name.text() == "Other"
    window.roles_changed("")  # nothing new
    assert window.roles.roles.rowCount() == 1


def test_length_of_a_ban_only_if_it_ends(window):
    dialog = PlayersDialog(window)
    dialog.show_players([players.Player(1, "A", ID, "default", "")])
    dialog.table.clearSelection()
    dialog.show_state()
    assert not dialog.minutes.isEnabled()
    dialog.table.selectRow(0)
    assert dialog.minutes.isEnabled() and dialog.ban_button.isEnabled()
    dialog.permanent.setChecked(True)
    dialog.show_state()
    assert not dialog.minutes.isEnabled() and dialog.ban_button.isEnabled()


def test_buttons_follow_the_choice(window):
    roles = window.roles
    assert roles.minutes.isEnabled() and not roles.role_remove.isEnabled()
    roles.role_id.setText(str(ID))
    roles.role_add.click()
    roles.roles.selectRow(0)
    roles.permanent.setChecked(True)
    roles.set_locked(False)
    assert roles.role_remove.isEnabled() and not roles.minutes.isEnabled()
    roles.permanent.setChecked(False)
    roles.set_locked(True)
    assert not roles.role_remove.isEnabled() and not roles.minutes.isEnabled()


def test_a_ban_that_has_ended_says_so():
    now = time.time() * 1000
    assert until(now - 60_000).endswith("(over)") and "over" not in until(now + 60_000)


def test_a_ban_ends_while_it_is_shown(window, save_dir, monkeypatch):
    now = [1_800_000_000.0]
    monkeypatch.setattr(roles_tab.time, "time", lambda: now[0])
    bans = [{"banned id": ID, "ban type": "suspended", "unban time point": int(now[0] + 60) * 1000}]
    path = save_dir / "server_privilege.sprv"
    path.write_text(json.dumps({"roles": [], "bans": bans}), "utf-8")
    window.poll()
    assert "(over)" not in window.roles.bans.item(0, 2).text()
    window.roles.bans.selectRow(0)
    now[0] += 61
    window.poll()
    assert "(over)" in window.roles.bans.item(0, 2).text()
    assert window.roles.bans.currentRow() == 0 and not window.dirty


def test_the_selected_ban_stays_when_the_server_writes_the_list(window, save_dir):
    path, roles = save_dir / "server_privilege.sprv", window.roles

    def write(*ids):
        bans = [{"banned id": each, "ban type": "suspended"} for each in ids]
        path.write_text(json.dumps({"roles": [], "bans": bans}), "utf-8")
        window.poll()

    write(ID, ID + 1)
    roles.bans.selectRow(1)
    roles.ban_id.setText("typing")
    write(ID + 2, ID, ID + 1)
    assert roles_tab.selected_id(roles.bans) == str(ID + 1) and roles.ban_id.text() == "typing"
    write(ID)
    assert not roles_tab.selected_id(roles.bans)


def test_the_open_list_of_players_follows_the_log(window, console, save_dir, errors):
    answers, typed = console
    head = "player-id, name              user-id, role                status\n"
    rows = [f"{n}  Player{n}      {ID + n}  default   \n" for n in range(3)]
    log = save_dir / "server.log"
    time = "20:13:14.874: "
    log.write_text(START + time + "Server Started\n", "utf-8")
    window.config.net["log file name"] = "server.log"
    window.config.save(lambda: False)
    window.reload()
    answers["users"] = head + rows[0] + rows[1]
    window.poll()
    window.bar.players_button.click()
    dialog = window.commands.players_dialog
    wait_until(lambda: dialog.ready)
    dialog.table.selectRow(1)
    dialog.role.setCurrentIndex(2)  # chosen, but not sent yet
    answers["users"] = head + "".join(rows)
    with log.open("a", encoding="utf-8") as file:
        file.write(f"{time}Player joined: 2, Player2 (id: {ID + 2})\n")
    window.poll()
    wait_until(lambda: dialog.table.rowCount() == 3)
    assert dialog.player().steam_id == ID + 1 and dialog.role.currentIndex() == 2
    asked = typed.count("users")
    window.poll()
    assert typed.count("users") == asked and not errors
    dialog.reject()
