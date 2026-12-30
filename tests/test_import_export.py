"""Import on the Settings tab: go back to what Export has packed."""

import json
import shutil
import zipfile

import pytest
from helpers import SERVER, backups, stored
from PySide6.QtWidgets import QFileDialog, QMessageBox

from wf2_servergui.core import export, files, presets
from wf2_servergui.core.events import EventLoop
from wf2_servergui.core.files import SaveRefused
from wf2_servergui.core.server_config import ServerConfig


@pytest.fixture
def packed(window, save_dir, tmp_path, monkeypatch):
    """An export of the first state, which the file window returns. Also the answers and texts."""
    presets.save("points", "Mine", [3, 2, 1])
    (save_dir / "other.becl").write_text('{"events": []}', "utf-8")
    (save_dir / "server_cup_config.ccnl").write_text('{"cups": []}', "utf-8")
    window.reload()
    target = tmp_path / "out.zip"
    export.export(save_dir, target, True)
    answers, texts = [QMessageBox.StandardButton.Yes], []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(target), ""))
    monkeypatch.setattr(QMessageBox, "question", lambda *a: texts.append(a[2]) or answers[0])
    return target, answers, texts


def everything(save_dir):
    return {path.name: path.read_bytes() for path in save_dir.iterdir() if path.is_file()}


def change_all(window, save_dir):
    window.config.net["name"] = "Changed"
    window.config.save(lambda: False)
    (save_dir / "default_loop.becl").write_text('{"events": []}', "utf-8")
    (save_dir / "server_cup_config.ccnl").unlink()
    (save_dir / "mine.becl").write_text('{"events": [{}]}', "utf-8")
    presets.delete("points", "Mine")
    window.reload()


def zipped(path, files):
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return path


def test_everything_comes_back(window, save_dir, errors, packed):
    before = everything(save_dir)
    change_all(window, save_dir)
    window.settings.import_button.click()
    assert not errors and everything(save_dir) == before | {"mine.becl": b'{"events": [{}]}'}
    assert presets.read("points") == {"Mine": [3, 2, 1]} and not window.dirty
    assert "Imported 3 files" in window.foot.changes.text()
    assert "2 event loops" in packed[2][0] and "server settings" in packed[2][0]
    old = [json.loads(path.read_text("utf-8")) for path in backups(save_dir, "server_config.scnf")]
    assert "Changed" in [each["net server config"][0]["name"] for each in old]
    window.settings.import_button.click()
    assert "the same" in window.foot.changes.text()


@pytest.mark.parametrize("fails", ["write_atomic", "presets"])
def test_a_failed_import_changes_nothing(window, save_dir, errors, packed, monkeypatch, fails):
    change_all(window, save_dir)
    before, write = everything(save_dir), files.write_atomic

    def full(path, raw):
        if path.name == "server_cup_config.ccnl" or path.name == "presets.json":
            raise OSError("disk full")
        write(path, raw)

    monkeypatch.setattr(export if fails == "write_atomic" else presets, "write_atomic", full)
    window.settings.import_button.click()
    assert errors == ["disk full"] and everything(save_dir) == before
    assert not presets.read("points")


def test_cancel_changes_nothing(window, save_dir, packed):
    change_all(window, save_dir)
    before = everything(save_dir)
    packed[1][0] = QMessageBox.StandardButton.Cancel
    window.settings.import_button.click()
    assert everything(save_dir) == before and not presets.read("points")


def test_a_password_that_the_zip_lacks_stays(window, save_dir, packed):
    export.export(save_dir, packed[0], False)
    password = window.config.net["password"]
    window.config.net["name"] = "Changed"
    window.config.save(lambda: False)
    window.settings.import_button.click()
    net = stored(save_dir)["net server config"][0]
    assert password and net["password"] == password and net["name"] != "Changed"
    assert "yours stays" in packed[2][0] and password not in packed[2][0]


def test_on_another_computer(window, save_dir, packed, tmp_path):
    """There is nothing yet but the folder."""
    before = everything(save_dir)
    new = tmp_path / "new"
    new.mkdir()
    found = export.read(packed[0])
    assert not export.lacks_password(new, found)
    export.bring_back(new, found, lambda: False)
    assert everything(new) == before and not (new / "backups").exists()


def test_import_waits(window, processes, packed):
    button = window.settings.import_button
    window.server.port.setValue(30200)
    assert not button.isEnabled() and "Save" in button.toolTip()
    window.reload()
    assert button.isEnabled()
    processes.append((5, [SERVER]))
    window.poll()
    assert not button.isEnabled() and "Stop" in button.toolTip()
    with pytest.raises(SaveRefused):
        export.bring_back(window.save_dir, export.read(packed[0]), lambda: True)


@pytest.mark.parametrize("content, reason", [
    ({"other/readme.txt": "x"}, "nothing that was made"),
    ({"Wreckfest 2/../../evil.becl": '{"events": []}'}, "nothing that was made"),
    ({"Wreckfest 2/..\\evil.becl": '{"events": []}'}, "nothing that was made"),
    ({"Wreckfest 2/sub/evil.becl": '{"events": []}'}, "nothing that was made"),
    ({"Wreckfest 2/program.exe": "x"}, "nothing that was made"),
    ({"Wreckfest 2/a.becl": '{"events": 5}'}, "nothing that was made"),
    ({"Wreckfest 2/server_config.scnf": "{}"}, "server_config.scnf cannot be"),
    ({"Wreckfest 2/server_cup_config.ccnl": "[]"}, "server_cup_config.ccnl cannot be"),
])
def test_other_zips_are_refused(window, save_dir, errors, packed, content, reason):
    before = everything(save_dir)
    zipped(packed[0], content)
    window.settings.import_button.click()
    assert reason in errors[0] and everything(save_dir) == before and not packed[2]


def test_an_unreadable_event_loop_is_left_out(window, save_dir, errors, packed):
    zipped(packed[0], {"Wreckfest 2/a.becl": '{"events": []}', "Wreckfest 2/other.becl": "no"})
    window.settings.import_button.click()
    assert not errors and (save_dir / "a.becl").exists()
    assert (save_dir / "other.becl").read_text("utf-8") == '{"events": []}'
    assert "Left out" in packed[2][0] and "other.becl" in packed[2][0]


def test_a_file_that_is_no_zip(window, errors, packed):
    packed[0].write_bytes(b"PK no")
    window.settings.import_button.click()
    assert "out.zip cannot be read" in errors[0]


def test_a_damaged_zip(window, save_dir, errors, packed):
    raw = bytearray(packed[0].read_bytes())
    raw[60:90] = bytes(30)
    packed[0].write_bytes(raw)
    before = everything(save_dir)
    window.settings.import_button.click()
    assert errors and everything(save_dir) == before


def test_a_huge_file_is_refused(packed, monkeypatch):
    monkeypatch.setattr(export, "MOST", 10)
    with pytest.raises(ValueError, match="too large"):
        export.read(packed[0])


def test_damaged_presets_do_not_stop_it_halfway(window, save_dir, errors, packed):
    before = everything(save_dir)
    config = (save_dir / "server_config.scnf").read_text("utf-8").replace("30100", "30111")
    zipped(packed[0], {"Wreckfest 2/server_config.scnf": config, export.PRESETS: "no"})
    window.settings.import_button.click()
    assert errors and everything(save_dir) == before


def test_a_failure_puts_all_back(window, save_dir, errors, packed, monkeypatch):
    change_all(window, save_dir)
    before, real, written = everything(save_dir), files.write_atomic, []

    def write(path, raw):
        if path.parent == save_dir and path.name not in written:
            written.append(path.name)
            if len(written) == 3:
                raise OSError("No space left")
        real(path, raw)

    monkeypatch.setattr(export, "write_atomic", write)
    window.settings.import_button.click()
    assert "No space left" in errors[0] and everything(save_dir) == before


def test_it_can_be_unpacked_by_hand_too(window, save_dir, packed, tmp_path):
    shutil.unpack_archive(packed[0], tmp_path / "by hand")
    folder = tmp_path / "by hand/Wreckfest 2"
    assert ServerConfig(folder).data == window.config.data
    assert EventLoop(folder / "default_loop.becl").items
