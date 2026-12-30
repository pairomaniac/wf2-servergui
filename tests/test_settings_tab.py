import json
import shutil
import sys
import time
import zipfile
from pathlib import Path

import pytest
from helpers import (
    FIXTURE,
    SERVER,
    backups,
    set_build,
    stored,
    wait_until,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QMessageBox,
)

from wf2_servergui.core import (
    control,
    platform,
    settings,
    steam,
    steamcmd,
    update,
)
from wf2_servergui.core.settings import load_settings
from wf2_servergui.ui import settings_tab
from wf2_servergui.ui.backups_dialog import BackupsDialog
from wf2_servergui.ui.main_window import MainWindow


def test_settings(window, tmp_path):
    window.settings.edits["save_dir"].setText(str(tmp_path / "missing"))
    assert not window.foot.save_button.isEnabled()
    (tmp_path / "empty").mkdir()
    window.settings.edits["save_dir"].setText(str(tmp_path / "empty"))
    window.foot.save_button.click()
    assert load_settings().save_dir == str(tmp_path / "empty")
    assert "is missing" in window.notice.text()
    assert not window.tabs.isTabEnabled(0)
    window.settings.edits["save_dir"].clear()
    window.foot.save_button.click()
    assert window.server.name.text() == "Test Server"


def test_extra_parameters(window):
    window.settings.extra.setText("--disable-eventloop")
    assert window.settings.runs.text() == "Wreckfest2.exe --local-server --disable-eventloop"
    assert window.foot.save_button.isEnabled()
    window.settings.extra.setText("--server")
    assert "set by the app" in window.foot.changes.text()
    assert not window.foot.save_button.isEnabled()


def test_server_build_in_settings(window, library):
    assert "Not known" in window.settings.build.text()
    manifest = library / "steamapps/appmanifest_3519390.acf"
    text = manifest.read_text("utf-8")
    manifest.write_text(text + '\n"buildid"\t\t"123"\n', "utf-8")
    window.reload()
    assert window.settings.build.text().startswith("Build 123 (the app was last tested with")
    manifest.write_text(text + f'\n"buildid"\t\t"{steam.TESTED_BUILD}"\n', "utf-8")
    window.reload()
    assert "tested with this version" in window.settings.build.text()


def test_chosen_folders_are_checked_before_saving(library, processes, monkeypatch, tmp_path):
    """As when Steam is not found: the build and the save folder show without a save."""
    monkeypatch.setattr(platform, "steam_roots", lambda: [])
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.timer.stop()
    app.processEvents()
    manifest = library / "steamapps/appmanifest_3519390.acf"
    manifest.write_text(f'"buildid"\t\t"{steam.TESTED_BUILD}"\n', "utf-8")
    server = library / "steamapps/common/Wreckfest 2 Dedicated Server"
    assert "Not known" in window.settings.build.text()
    assert not window.notices.install_button.isHidden()
    window.settings.edits["server_dir"].setText(str(server))
    assert window.notices.install_button.isHidden()
    assert "tested with this version" in window.settings.build.text()
    assert "save folder was not found" in window.notice.text()
    folder = tmp_path / "saves"
    folder.mkdir()
    shutil.copy(FIXTURE, folder)
    window.settings.edits["save_dir"].setText(str(folder))
    assert "Save to open them" in window.notice.text()
    window.foot.save_button.click()
    assert window.server.name.text() == "Test Server"
    assert "Save to open them" not in window.notice.text()
    window.deleteLater()


def test_chosen_folder_without_the_server(window, library, tmp_path):
    edit = window.settings.edits["server_dir"]
    edit.setText(str(tmp_path))
    assert "Clear that field" in window.notice.text()
    assert window.notices.install_button.isHidden()  # Steam has it
    assert "no Wreckfest2.exe" in window.foot.changes.text()
    assert not window.foot.save_button.isEnabled()
    (library / "steamapps/appmanifest_3519390.acf").unlink()
    window.refresh()
    assert "choose another folder" in window.notice.text()
    assert not window.notices.install_button.isHidden()


def test_install_without_steam(library, processes, monkeypatch, tmp_path):
    (library / "steamapps/appmanifest_3519390.acf").unlink()
    monkeypatch.setattr(steamcmd, "AVAILABLE", True)
    monkeypatch.setattr(
        "wf2_servergui.ui.main_window.QFileDialog.getExistingDirectory",
        lambda *_: str(tmp_path / "games"),
    )
    results = [control.ControlError("no network"), None, control.ControlError("busy")]

    def install(server, progress, download):
        progress("42")
        if error := results.pop(0):
            raise error
        server.mkdir(parents=True)
        (server / "Wreckfest2.exe").touch()
        steamcmd.program(server).parent.mkdir()
        steamcmd.program(server).touch()
        return server

    monkeypatch.setattr(steamcmd, "install", install)
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.timer.stop()
    errors = []
    monkeypatch.setattr(window, "show_error", lambda title, text: errors.append(f"{title}: {text}"))
    window.show()
    app.processEvents()
    assert window.settings.update_button.isHidden()
    assert "one of the buttons" in window.notice.text()
    window.notices.no_steam_button.click()
    assert "Downloading" in window.notice.text() and window.notices.no_steam_button.isHidden()
    assert not window.bar.start_button.isEnabled()
    wait_until(lambda: errors)
    assert window.updates.progress == "42"
    assert errors == ["Not installed: no network"] and not window.notices.no_steam_button.isHidden()
    window.notices.no_steam_button.click()
    wait_until(lambda: not window.updates.installing)
    assert window.server_dir == tmp_path / "games" / steamcmd.FOLDER
    assert load_settings().server_dir == str(window.server_dir)
    assert window.notices.no_steam_button.isHidden() and window.bar.start_button.isEnabled()
    assert not window.settings.update_button.isHidden()
    assert "Press Start server" in window.notice.text()
    assert "SteamCMD" not in window.settings.build.text()
    window.settings.update_button.click()
    assert "Updating the server" in window.bar.state.text()
    assert window.notices.downloading.isHidden()
    assert "Downloading" in window.settings.update_text.text()
    wait_until(lambda: len(errors) == 2)
    assert errors[1] == "Not updated: busy"
    steamcmd.program(window.server_dir).unlink()
    window.settings.show_found()
    assert "busy" in window.settings.update_text.text()  # until the next check
    window.updates.check_error = ""
    window.refresh()
    assert "Your own SteamCMD" in window.settings.update_text.text()
    window.hide()
    window.deleteLater()


def has_tag(window):
    """Beside the title of the Settings tab."""
    bar = window.tabs.tabBar()
    return bar.tabButton(4, bar.ButtonPosition.RightSide) is window.update_tag


def test_the_tag_moves_nothing_and_a_click_on_it_opens_the_tab(window, styled):
    bar = window.tabs.tabBar()
    QApplication.processEvents()  # the style is new
    before = bar.height(), [bar.tabRect(tab) for tab in range(4)]
    window.updates.show_release("99.0", "")
    QApplication.processEvents()
    assert has_tag(window) and window.update_tag.isVisible() and window.tabs.currentIndex() == 0
    assert before == (bar.height(), [bar.tabRect(tab) for tab in range(4)])
    middle = window.update_tag.geometry().center()
    assert bar.tabRect(4).contains(window.update_tag.geometry())
    place = bar.mapTo(window, middle)
    QTest.mouseClick(window.windowHandle(), Qt.MouseButton.LeftButton, pos=place)
    assert window.tabs.currentIndex() == 4
    window.updates.show_release("", "")
    assert not has_tag(window) and window.update_tag.isHidden()


@pytest.fixture
def valve(window, tmp_path, monkeypatch):
    """Steam's answers about the newest build, and which program was asked."""
    answers, asked = [], []

    def newest_build(program):
        asked.append(program)
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(platform, "cache_dir", lambda: tmp_path / "cache")
    monkeypatch.setattr(steamcmd, "newest_build", newest_build)
    manifest = window.server_dir.parent.parent / "appmanifest_3519390.acf"
    manifest.write_text('"installdir" "Wreckfest 2 Dedicated Server" "buildid" "100"', "utf-8")
    window.reload()
    return answers, asked, manifest


def test_server_update(window, valve, errors, processes, monkeypatch):
    answers, asked, manifest = valve
    # SteamCMD is not there, and nothing is downloaded unasked.
    window.updates.check_build(window.server_dir, window.build)
    assert not window.updates.checking
    assert "Press Check for updates once" in window.settings.update_text.text()
    replies = [QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, "question", lambda *_: replies.pop(0))
    button = window.settings.check_button
    button.click()
    assert not window.updates.checking and not asked
    answers.append(control.ControlError("no network"))
    button.click()
    text = window.settings.update_text.text
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    assert "Asking Steam" in text() and not button.isEnabled()
    wait_until(lambda: not window.updates.checking)
    assert text() == "Not checked: no network" and button.isEnabled()

    program = steamcmd.checker(window.server_dir)
    program.parent.mkdir(parents=True)
    program.touch()
    answers += ["100", control.ControlError("no network"), "250"]
    button.click()  # without a question now
    wait_until(lambda: not window.updates.checking)
    assert text().startswith("Up to date.") and window.settings.steam_button.isHidden()
    window.updates.check_build(window.server_dir, window.build)
    wait_until(lambda: not window.updates.checking)
    assert text() == "Not checked: no network"  # also when the app opened
    window.updates.check_build(window.server_dir, window.build)
    wait_until(lambda: not window.updates.checking)
    assert "Build 250 is out. Steam installs it" in text() and not errors
    assert has_tag(window)
    assert not window.settings.steam_button.isHidden() and window.settings.update_button.isHidden()
    assert not opened  # only the button opens Steam
    window.settings.steam_button.click()
    assert opened == ["steam://open/downloads"]
    processes.append((5, [SERVER]))
    window.poll()
    assert "Stop the server" in text()
    processes.clear()
    manifest.write_text(manifest.read_text("utf-8").replace("100", "250"), "utf-8")
    window.poll()
    assert "no newer build at" in text() and window.build == "250"
    assert not has_tag(window)


def test_reset(window, save_dir, processes, errors, monkeypatch):
    (save_dir / "server_cup_config.ccnl").write_text('{"cups": []}', "utf-8")
    roles = save_dir / "server_privilege.sprv"
    roles.write_text('{"roles": [], "bans": []}', "utf-8")
    window.reload()
    window.bar.mode.setCurrentIndex(1)
    before = {path.name: path.read_bytes() for path in save_dir.iterdir()}
    replies = [QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, "warning", lambda *_: replies.pop(0))
    button = window.settings.reset_button
    processes.append((5, [SERVER]))
    window.poll()
    assert not button.isEnabled()
    processes.clear()
    window.poll()
    window.server.port.setValue(30200)
    assert not button.isEnabled()
    window.reload()
    button.click()
    assert {path.name: path.read_bytes() for path in save_dir.iterdir()} == before
    button.click()
    left = {path.name for path in save_dir.iterdir() if path.name != "backups"}
    assert left == {"other.becl", "server_privilege.sprv"} and not errors
    for name in before.keys() - left:
        (backup,) = backups(save_dir, name)
        assert backup.read_bytes() == before[name]
    assert load_settings().mode == "local" and not window.dirty
    assert "is missing" in window.notice.text() and window.bar.start_button.isEnabled()
    assert not button.isEnabled()


@pytest.mark.parametrize("answer", ["Yes", "No", "Cancel"])
def test_export(window, save_dir, tmp_path, monkeypatch, answer):
    button = getattr(QMessageBox.StandardButton, answer)
    target = tmp_path / "out.zip"
    monkeypatch.setattr(QMessageBox, "question", lambda *_: button)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(target), ""))
    (save_dir / "backups").mkdir()
    (save_dir / "backups/server_config.scnf.1.bak").write_text("old", "utf-8")
    (save_dir / "telemetry").mkdir()
    (save_dir / "telemetry/config.json").write_text("{}", "utf-8")
    read = lambda: {p.name: p.read_bytes() for p in save_dir.rglob("*") if p.is_file()}  # noqa: E731
    before = read()
    window.settings.export_button.click()
    assert read() == before
    if answer == "Cancel":
        assert not target.exists()
        return
    with zipfile.ZipFile(target) as archive:
        files = {name: archive.read(name) for name in archive.namelist()}
    assert all(name.startswith("Wreckfest 2/") for name in files)
    files = {name.removeprefix("Wreckfest 2/"): raw for name, raw in files.items()}
    assert set(files) == {
        "server_config.scnf", "default_loop.becl", "other.becl", "telemetry/config.json"
    }
    assert files["default_loop.becl"] == before["default_loop.becl"]
    expected = stored(save_dir)
    if answer == "No":
        expected["net server config"][0]["password"] = ""
        assert b"dummy" not in files["server_config.scnf"]
    assert json.loads(files["server_config.scnf"]) == expected


def test_export_waits_for_saving(window):
    window.server.port.setValue(30200)
    assert not window.settings.export_button.isEnabled()


def test_new_version_notice(window):
    settings = window.settings
    assert settings.release_button.isHidden()
    window.updates.show_release("9.0", "")
    assert "9.0 is out" in settings.release_text.text() and not settings.release_button.isHidden()
    assert has_tag(window)


@pytest.mark.parametrize(
    "tag, found",
    [("v0.1", ""), ("v0.1.0", ""), ("v0.2", "0.2"), ("v0.10", "0.10"), ("v0.0.9", ""),
     ("latest", ""), ("releases", "")],
)
def test_newer_release(monkeypatch, tag, found):
    class Answer:
        url = f"{update.PROJECT}/releases/tag/{tag}"
        __enter__ = lambda self: self  # noqa: E731
        __exit__ = lambda *_: None  # noqa: E731

    monkeypatch.setattr(update, "VERSION", "0.1.0")
    monkeypatch.setattr(update, "urlopen", lambda *_, **__: Answer())
    assert update.newer_release() == found


def test_newer_release_offline(monkeypatch):
    def fail(*_, **__):
        raise OSError("offline")

    monkeypatch.setattr(update, "urlopen", fail)
    assert update.newer_release() is None


@pytest.mark.skipif(sys.platform == "win32", reason="Proton")
def test_choose_proton(window, library):
    folder = library.parent / "steam/compatibilitytools.d/GE"
    folder.mkdir(parents=True)
    (folder / "proton").touch()
    vdf = '// the display_name key\n"display_name" "GE-Proton 10"\n'
    (folder / "compatibilitytool.vdf").write_text(vdf, "utf-8")
    window.reload()
    proton = window.settings.proton
    assert [proton.itemText(n) for n in range(proton.count())] == [
        "Automatic: not found", "GE-Proton 10"
    ]
    assert not window.dirty
    proton.setCurrentIndex(1)
    window.foot.save_button.click()
    assert load_settings().proton_dir == str(folder) and not window.dirty
    assert proton.currentText() == "GE-Proton 10"
    (folder / "proton").unlink()
    window.reload()
    assert proton.currentText() == str(folder)
    assert "Proton: the chosen version is not installed" in window.settings.problems()


def test_backups_window(window, save_dir, processes, errors, monkeypatch):
    button = window.settings.backups_button
    path = save_dir / "default_loop.becl"
    before = path.read_bytes()
    loop = window.events.loops["default_loop"]
    loop.duplicate(0)
    window.events.edited()
    assert not button.isEnabled()  # unsaved changes would be lost
    window.save()
    processes.append((5, [SERVER]))
    window.poll()
    assert not button.isEnabled() and "Stop" in button.toolTip()
    processes.clear()
    window.poll()
    seen = []

    def choose_first(dialog):
        top = dialog.tree.topLevelItem(0)
        assert not dialog.restore_button.isEnabled()
        dialog.tree.setCurrentItem(top)
        assert not dialog.restore_button.isEnabled()  # a file, not one of its backups
        top.setExpanded(True)
        dialog.tree.setCurrentItem(top.child(0))
        assert dialog.restore_button.isEnabled()
        height = dialog.tree.visualItemRect(top.child(0)).height()
        assert height > dialog.tree.fontMetrics().height() + 4
        seen.append((top.text(0), top.child(0).text(1)))
        return True

    monkeypatch.setattr(BackupsDialog, "exec", choose_first)
    replies = [QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Yes]
    monkeypatch.setattr(QMessageBox, "question", lambda *_: replies.pop(0))
    button.click()
    assert path.read_bytes() != before
    button.click()
    assert path.read_bytes() == before and not errors
    assert seen[0] == ("default_loop.becl", "1 race")
    assert len(window.events.loops["default_loop"].items) == 1 and not window.dirty
    assert "Restored default_loop.becl" in window.foot.changes.text()


def test_colours_of_the_updates(window, valve, errors, monkeypatch):
    settings = window.settings
    window.updates.release_checked = False
    window.refresh()
    assert settings.release_text.property("tone") == "quiet"
    for found, tone in (("", "good"), ("9.0", "warn"), (None, "bad")):
        window.updates.show_release(found, "")
        assert settings.release_text.property("tone") == tone
        assert settings.release_button.isHidden() == (found != "9.0")
    for found, error, tone in (("100", "", "good"), ("250", "", "warn"), (None, "no", "bad")):
        window.updates.show_newest_build(found, error)
        assert settings.update_text.property("tone") == tone
    window.updates.show_installed("Not updated", None, "busy")
    assert settings.update_text.text() == "Not updated: busy"
    assert settings.update_text.property("tone") == "bad" and errors == ["busy"]


def test_cancel_a_download(window, errors, monkeypatch):
    def install(server, progress, download):
        progress("7")
        while not download.cancelled:
            time.sleep(0.01)
        raise steamcmd.Cancelled

    monkeypatch.setattr(steamcmd, "install", install)
    button = window.settings.cancel_button
    assert button.isHidden()
    window.run_steamcmd(window.server_dir)
    wait_until(lambda: window.updates.progress == "7")
    assert not button.isHidden() and button.isEnabled()
    button.click()
    assert not button.isEnabled()
    wait_until(lambda: not window.updates.installing)
    assert button.isHidden() and not errors
    assert "Not updated. Cancelled." in window.foot.changes.text()


def test_damaged_settings_are_kept(window):
    path = settings.settings_path()
    path.parent.mkdir(exist_ok=True)
    path.write_text("{broken", "utf-8")
    window.reload()
    kept = path.with_name("settings.damaged-1.json")
    assert kept.read_text("utf-8") == "{broken" and not path.exists()
    assert str(kept) in window.notice.text()
    window.bar.mode.setCurrentIndex(1)
    assert load_settings().mode == "online"
    path.write_text("[]", "utf-8")
    window.reload()
    assert path.with_name("settings.damaged-2.json").exists()
    assert kept.read_text("utf-8") == "{broken"


def test_mode_leaves_what_another_window_saved(window):
    settings.save_settings(settings.Settings(extra_arguments="--other"))
    window.bar.mode.setCurrentIndex(1)
    now = load_settings()
    assert (now.extra_arguments, now.mode) == ("--other", "online")


@pytest.mark.parametrize(
    "steams, own, how",
    [
        (True, False, " Steam installs it, not this app."),
        (False, True, " Update it with your own SteamCMD."),
        (False, False, ""),
    ],
)
def test_who_updates_the_server(window, tmp_path, monkeypatch, steams, own, how):
    """`own`: neither Steam's copy nor one that this app has installed."""
    tab = window.settings
    monkeypatch.setattr(settings_tab, "is_steams", lambda _: steams)
    monkeypatch.setattr(steamcmd, "AVAILABLE", True)
    program = tmp_path / "steamcmd.exe"
    monkeypatch.setattr(steamcmd, "program", lambda _: program)
    if not steams and not own:
        program.touch()
    monkeypatch.setattr(settings_tab, "server_build", lambda _: "100")
    tab.newest = "250"
    tab.show_found()
    tab.show_update(False, False, None, "")
    assert tab.update_text.text() == f"Build 250 is out.{how}"
    assert tab.update_button.isHidden() == (steams or own)


def test_folders_that_are_not_found_say_so(window, monkeypatch):
    tab = window.settings
    assert "Dedicated Server" in tab.edits["server_dir"].placeholderText()
    monkeypatch.setattr(platform, "steam_roots", lambda: [])
    tab.show_found()
    assert tab.edits["server_dir"].placeholderText() == "Automatic: not found"


def test_an_update_from_outside_shows_at_once(window, library):
    set_build(library, "100")
    window.reload()
    window.updates.show_newest_build("250", "")
    manifest = library / "steamapps/appmanifest_3519390.acf"
    manifest.write_text(manifest.read_text("utf-8").replace('"100"', '"250"'), "utf-8")
    window.poll()
    assert "Build 250 (" in window.settings.build.text()
    assert window.settings.update_text.text().startswith("Up to date.")


def test_open_the_folders(window, save_dir, tmp_path, monkeypatch):
    """The one in the field, before it is saved too. Also while the server runs."""
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()))
    settings = window.settings
    settings.set_locked(True)
    settings.open_buttons["server_dir"].click()
    settings.open_buttons["save_dir"].click()
    assert [Path(each) for each in opened] == [window.server_dir, save_dir]
    settings.set_locked(False)
    settings.edits["save_dir"].setText(str(tmp_path))
    settings.open_buttons["save_dir"].click()
    assert Path(opened[-1]) == tmp_path
    settings.edits["save_dir"].setText(str(tmp_path / "none"))
    assert not settings.open_buttons["save_dir"].isEnabled()


def test_a_notice_about_a_new_version_of_the_app(window, monkeypatch):
    opened, news = [], window.notices.new_version
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    for nothing in ("", None):  # up to date, or GitHub did not answer
        window.updates.show_release(nothing, "")
        assert news.isHidden()
    window.updates.show_release("9.0", "")
    assert news.text == "Version 9.0 of the app is out"
    window.notices.release_button.click()
    assert opened == [update.LATEST] and not news.isHidden()
    window.notices.not_now[0].click()
    window.poll()
    assert news.isHidden() and has_tag(window)


def test_a_notice_about_a_new_build_of_the_server(window, valve, processes, monkeypatch):
    opened, notices = [], window.notices
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    window.updates.show_newest_build("100", "")
    assert notices.new_build.isHidden()
    window.updates.show_newest_build("250", "")
    assert "newer build of the server is out. Steam installs it" in notices.new_build.text
    assert notices.update_button.isHidden() and not notices.steam_button.isHidden()
    notices.steam_button.click()
    assert opened == ["steam://open/downloads"]
    processes.append((5, [SERVER]))
    window.poll()
    assert "Stop the server" in notices.new_build.text
    notices.not_now[1].click()
    processes.clear()
    window.poll()
    assert notices.new_build.isHidden()  # the other text does not bring it back


def test_update_the_server_from_the_notice(window, valve, processes, monkeypatch):
    """One that was installed without Steam."""
    started, notices = [], window.notices
    monkeypatch.setattr(steamcmd, "install", lambda *args: started.append(args[0]) or args[0])
    monkeypatch.setattr(window, "use_installed", lambda _: None)
    window.settings.by_steam, window.settings.by_steamcmd = False, True
    monkeypatch.setattr(window.settings, "show_found", lambda: None)
    window.updates.show_newest_build("250", "")
    assert notices.new_build.text == "A newer build of the server is out"
    assert notices.steam_button.isHidden() and not notices.update_button.isHidden()
    processes.append((5, [SERVER]))
    window.runner.check_server()
    window.refresh()
    assert not notices.update_button.isEnabled() and "Stop" in notices.update_button.toolTip()
    processes.clear()
    window.runner.check_server()
    window.refresh()
    notices.update_button.click()
    assert window.tabs.currentWidget() is window.settings_page and window.updates.installing
    assert notices.new_build.isHidden()
    wait_until(lambda: not window.updates.installing)
    assert started == [window.server_dir]
