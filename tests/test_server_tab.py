import json

import pytest
from helpers import FIXTURE, key, set_build, stored, wait_until
from PySide6.QtCore import QLocale, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QMessageBox,
)

from wf2_servergui.core import (
    control,
    live_config,
)
from wf2_servergui.ui.duration import DurationBox, duration_text, parse_duration
from wf2_servergui.ui.server_tab import NARROW


def test_edit_save(window, save_dir):
    expected = stored(save_dir)
    net, game = expected["net server config"][0], expected["game server config"][0]
    window.server.description.setPlainText("New")
    window.server.port.setValue(30200)
    window.server.countdown.setValue(45.5)
    window.server.flags["cup auto rotate"].setChecked(False)
    net.update({"description": "New", "game port": 30200})
    game.update({"countdown time": 45500, "flags": "cup auto rotate"})
    window.foot.save_button.click()
    assert stored(save_dir) == expected
    assert not window.dirty


def test_undone_edit_is_not_a_change(window):
    window.server.flags["cup auto rotate"].setChecked(False)
    assert window.dirty
    window.server.flags["cup auto rotate"].setChecked(True)
    assert not window.dirty


def test_a_tick_says_what_is_on(window):
    """Most of the server's flags switch something off."""
    server = window.server
    for flag, check in server.flags.items():
        window.config.game["flags"] = ""
        server.load(window.config)
        assert check.isChecked() == (flag != "leader enabled")
        check.click()
        assert window.config.game["flags"] == flag
        server.load(window.config)
        assert check.isChecked() == (flag == "leader enabled")


def test_narrow_server_and_roles_pages(window):
    window.resize(1100, 700)
    window.tabs.setCurrentWidget(window.server_page)
    QApplication.processEvents()
    top = lambda widget: widget.mapTo(window, QPoint(0, 0)).y()  # noqa: E731
    assert top(window.server.flag_panel) < top(window.server.voting)
    window.resize(720, 540)
    QApplication.processEvents()
    server = window.server
    if server.width() < NARROW * server.fontMetrics().horizontalAdvance("0"):
        assert top(server.flag_panel) > top(server.voting)
        assert server.flag_panel.width() == server.main_panel.width()
    else:  # narrow letters: there is room for both
        assert top(server.flag_panel) < top(server.voting)
    roles = window.roles
    window.tabs.setCurrentWidget(window.roles_page)
    QApplication.processEvents()
    assert top(roles.roles) < top(roles.bans)
    window.resize(1100, 700)
    QApplication.processEvents()
    assert abs(top(roles.roles) - top(roles.bans)) < 4


def test_out_of_range_value_is_shown_and_not_changed(window, save_dir):
    data = stored(save_dir)
    data["game server config"][0]["countdown time"] = 1500
    del data["game server config"][0]["voting time"]
    (save_dir / FIXTURE.name).write_text(json.dumps(data), "utf-8")
    window.reload()
    assert window.server.countdown.value() == 1.5
    assert not window.server.voting.isEnabled()
    assert not window.dirty


def test_untested_build_warns(window, library, save_dir):
    set_build(library, "5")
    window.reload()
    assert "app was tested" not in window.news.text()
    window.server.countdown.setValue(900)
    assert window.server.countdown.value() == 900
    assert "this is 5" in window.news.text() and "countdown time" in window.news.text()
    window.foot.save_button.click()
    assert stored(save_dir)["game server config"][0]["countdown time"] == 900000
    window.server.name.setText("")
    window.server.write("net", "log file name", "a/b")
    assert not window.foot.save_button.isEnabled()  # wrong for any build


def test_server_settings_while_running(window, console, save_dir, errors, monkeypatch):
    answers, typed = console
    path = save_dir / FIXTURE.name
    before = path.read_bytes()
    window.server.name.setText("Live")
    window.server.name.textEdited.emit("Live")
    window.server.countdown.setValue(45.5)
    assert "whole seconds" in window.foot.changes.text() and not window.foot.save_button.isEnabled()
    window.server.countdown.setValue(45)
    monkeypatch.setattr(live_config, "WRITE_SECONDS", 0.1)
    window.foot.save_button.click()
    assert window.commands.applying and window.server.name.isReadOnly() and window.events.locked
    assert not window.foot.save_button.isEnabled() and not window.foot.revert_button.isEnabled()
    wait_until(lambda: not window.commands.applying)
    assert typed == ["name Live", "countdown 45"] and path.read_bytes() == before
    assert "did not take" in errors[0] and window.server.name.text() == "Live" and window.dirty

    def send(_, command):  # like the server, which writes the file itself
        data = stored(save_dir)
        if command.startswith("name"):
            data["net server config"][0]["name"] = "Live"
        else:
            data["game server config"][0]["countdown time"] = 45000
        path.write_text(json.dumps(data), "utf-8")
        return ""

    monkeypatch.setattr(control, "send", send)
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Save)
    assert not window.close() and window.commands.applying  # it waits for the server
    wait_until(lambda: not window.isVisible())
    assert not window.dirty and len(errors) == 1 and window.server.name.text() == "Live"


def test_bad_number_blocks_saving(window, editing):
    editing.loops_page.loop().set(1, "laps", 501)
    window.refresh()
    assert "default_loop, race 2: laps must be 1-250" in window.foot.changes.text()
    assert not window.foot.save_button.isEnabled()


def test_new_password_is_masked_in_the_log(window):
    text = ">password dummy\r\nPassword set to 'dum'my'\r\n>"
    window.log.show_answer("password dum'my", control.answer("password dummy", text))
    shown = window.log.text.toPlainText()
    assert "Password set to '•••••'" in shown and "my" not in shown


def test_values_that_the_window_cannot_show(window, save_dir):
    data = stored(save_dir)
    data["net server config"][0]["log file name"] = 5
    data["game server config"][0]["server ban durations"][0]["censor duration"] = 3 * 10**9
    (save_dir / FIXTURE.name).write_text(json.dumps(data), "utf-8")
    race = {"level": [{"level id": "t1"}], "rules": [{"laps": 3 * 10**9}]}
    (save_dir / "big.becl").write_text(json.dumps({"events": [race]}), "utf-8")
    window.reload()
    window.events.tree.setCurrentItem(window.events.loop_items["big"])
    assert window.events.loops_page.editor.numbers["laps"].value() == 2**31 - 1
    assert window.config.data == data and not window.dirty


def test_public_address(window, save_dir):
    window.server.address.setText("name.example.com")
    window.server.address.textEdited.emit("name.example.com")
    assert "host:port" in window.foot.changes.text()
    assert not window.foot.save_button.isEnabled()
    window.server.address.setText("name.example.com:12345")
    window.server.address.textEdited.emit("name.example.com:12345")
    window.foot.save_button.click()
    assert stored(save_dir)["net server config"][0]["public address"] == "name.example.com:12345"


def test_public_address_can_be_added(window, save_dir):
    data = stored(save_dir)
    del data["net server config"][0]["public address"]
    (save_dir / FIXTURE.name).write_text(json.dumps(data), "utf-8")
    window.reload()
    assert window.server.address.isEnabled()
    assert not window.dirty


@pytest.mark.parametrize(
    "minutes, text",
    [(1, "1 min"), (60, "1 hour"), (90, "1 h 30 min"), (1111, "18 h 31 min"),
     (1500, "1 d 1 h"), (720, "12 hours"), (1440, "1 day"),
     (1441, "1 d 1 min"), (525599, "364 d 23 h 59 min"), (525600, "365 days"), (0, "0 min")],
)
def test_ban_length(minutes, text):
    assert duration_text(minutes) == text and parse_duration(text) == minutes


@pytest.mark.parametrize(
    "text, minutes",
    [("30", 30), ("2h", 120), (" 7 D ", 10080), ("3 days", 4320), ("", None), ("2 weeks", 20160),
     ("-5", None), ("1.5 h", 90), ("1,5 days", 2160), ("3 dayz", None),
     ("1 d 6 x", None), ("1 2", None)],
)
def test_typed_ban_length(text, minutes):
    assert parse_duration(text) == minutes


def test_ban_length_steps(window):
    box = DurationBox()
    box.setRange(1, 525600)
    seen = []
    box.setValue(50)
    for step in (1, 1, 1, -1, -1, -1, -10):
        box.stepBy(step)
        seen.append(box.value())
    assert seen == [60, 120, 180, 120, 60, 50, 1]
    box.setValue(1440)
    box.stepBy(1)
    assert box.text() == "2 days"
    box.stepBy(-1)
    box.stepBy(-1)
    assert box.text() == "23 hours"


def test_type_a_ban_length_on_the_server_tab(window, save_dir):
    _, section, key, *_ = next(f for f in window.server.fields if isinstance(f[0], DurationBox))
    box = next(f[0] for f in window.server.fields if isinstance(f[0], DurationBox))
    before = window.server.values(section)[key]
    assert box.text() == duration_text(before) and not window.dirty
    box.lineEdit().clear()
    QTest.keyClicks(box.lineEdit(), "3 days")
    assert window.server.values(section)[key] == 4320
    window.foot.save_button.click()
    assert stored(save_dir)["game server config"][0][section][0][key] == 4320


def enter(box, text):
    box.lineEdit().selectAll()
    QTest.keyClick(box.lineEdit(), Qt.Key.Key_Backspace)
    QTest.keyClicks(box.lineEdit(), text)
    QTest.keyClick(box.lineEdit(), Qt.Key.Key_Return)


@pytest.mark.parametrize(
    "text, shown",
    [("400 days", "365 days"), ("0", "1 min"), ("3 dayz", "2 days"), ("abc", "2 days"),
     ("", "2 days"), ("1.5 days", "1 d 12 h"), ("18h31min", "18 h 31 min"),
     ("1 d 6", "1 d 6 min"), ("400 d 1 h", "365 days"),
     ("9" * 20, "365 days"), ("7 weeks", "49 days")],
)
def test_ban_length_is_never_half_of_what_was_typed(window, text, shown):
    box = window.server.fields[-1][0]
    assert isinstance(box, DurationBox)
    box.setValue(2880)
    enter(box, text)
    assert box.text() == shown and box.value() == parse_duration(shown)


@pytest.mark.parametrize("text", ["45.5", "45,5"])
@pytest.mark.parametrize("language", [QLocale.Language.Finnish, QLocale.Language.English])
def test_decimal_seconds(window, text, language):
    box = window.server.countdown
    box.setLocale(QLocale(language))
    enter(box, text)
    assert box.value() == 45.5


def test_tab_leaves_the_description(window):
    window.tabs.setCurrentWidget(window.server_page)
    box = window.server.description
    before = box.toPlainText()
    key(box, Qt.Key.Key_Tab)
    assert not box.hasFocus() and box.toPlainText() == before
