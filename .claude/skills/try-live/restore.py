"""Export the config, import it into the files of a new server and start that."""

import sys

from lab import REPO, Lab
from PySide6.QtWidgets import QFileDialog, QMessageBox

from wf2_servergui.core.settings import Settings, save_settings

ADMIN, BANNED = "76561200000000011", "76561200000000021"

with Lab(30393) as lab:
    lab.start()  # the server makes its own event loop and cups
    lab.stop()
    lab.wait(2)
    window = lab.window
    server, events, roles = window.server, window.events, window.roles
    for edit, text in ((server.name, "Exported ä server"), (server.password, "dummy")):
        edit.setText(text)
        edit.textEdited.emit(text)
    server.countdown.setValue(77.5)
    roles.role_id.setText(ADMIN)
    roles.role_add.click()
    roles.ban_id.setText(BANNED)
    roles.permanent.setChecked(True)
    roles.ban_add.click()
    events.tree.setCurrentItem(events.loop_items["default_loop"])
    events.page.table.selectRow(0)
    events.loops_page.editor.numbers["laps"].setValue(17)
    window.foot.save_button.click()

    exported = lab.root / "export.zip"
    QFileDialog.getSaveFileName = lambda *_: (str(exported), "")
    QMessageBox.question = lambda *_: QMessageBox.StandardButton.Yes
    window.settings.export_button.click()
    window.close()
    first, lab.save = lab.save, lab.root / "new"
    lab.save.mkdir()
    usual = REPO / "tests/fixtures/server_config.scnf"
    (lab.save / usual.name).write_bytes(usual.read_bytes())
    save_settings(Settings(save_dir=str(lab.save), proton_dir=str(lab.proton)))
    lab.open()
    QFileDialog.getOpenFileName = lambda *_: (str(exported), "")
    lab.window.settings.import_button.click()
    print(lab.window.foot.changes.text())
    assert {p.name for p in first.glob("*.becl")} == {p.name for p in lab.save.glob("*.becl")}
    lab.start()
    config = lab.say("print_config")
    results = {
        "name": "Exported ä server" in config,
        "countdown": '"countdown time": 77500' in config,
        "password": lab.window.config.net["password"] == "dummy",
        "laps": '"laps": 17' in lab.say("rules"),
        "role": ADMIN in lab.say("roles"),
        "ban": BANNED in lab.say("banlist"),
        "no notice": not lab.window.notice.text(),
    }
    lab.stop()
for name, ok in results.items():
    print(f"{name}: {'ok' if ok else 'FAILED'}")
sys.exit(not all(results.values()))
