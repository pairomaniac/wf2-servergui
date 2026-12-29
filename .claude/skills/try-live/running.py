"""Change a running server through the window: settings, an event loop and an imported cup.

Then stop it and look at its files, and start it again.
"""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from lab import Lab
from PySide6.QtWidgets import QFileDialog, QMessageBox

FAILED = []


def check(what, good, more=""):
    print("ok  " if good else "FAIL", what, "" if good else more)
    if not good:
        FAILED.append(what)


def race(track, laps):
    level = {"level id": track, "game mode id": "bangerrace"}
    return {"level": [level], "rules": [{"laps": laps}], "bot count": 2}


def config(lab):
    data = json.loads((lab.save / "server_config.scnf").read_text("utf-8-sig"))
    return {**data["net server config"][0], **data["game server config"][0]}


def change_settings(lab):
    page, window = lab.window.server, lab.window
    page.name.setText('\u00c4 "two  words" \\ 100%')
    page.name.textEdited.emit(page.name.text())
    page.password.setText("dummy two")
    page.password.textEdited.emit("dummy two")
    page.countdown.setValue(45)
    page.flags["leader enabled"].toggle()
    wanted, levels = {**window.config.net, **window.config.game}, len(lab.levels)
    window.foot.save_button.click()
    lab.until(lambda: not window.commands.applying, 20)
    now = config(lab)
    for key in ("name", "password", "countdown time", "flags"):
        check(f"{key} is in the file", now[key] == wanted[key], (now[key], wanted[key]))
    check("no track was loaded again", len(lab.levels) == levels)
    check("the password is masked in the Log tab", "dummy two" not in window.log.text.toPlainText())


def change_loop(lab):
    window, events = lab.window, lab.window.events
    events.tree.setCurrentItem(events.loop_items["default_loop"])
    events.page.table.selectRow(0)
    events.loops_page.editor.numbers["laps"].setValue(9)
    window.foot.save_button.click()
    check("the server has the old race until Apply now", "Laps: 9" not in lab.say("eventloop list"))
    window.foot.apply_button.click()
    lab.until(lambda: not window.commands.changing, 20)
    check("and then the new one", "Laps: 9" in lab.say("eventloop list"))
    check("Apply now is gone", window.foot.apply_button.isHidden())


def import_cup(lab, folder):
    window, events = lab.window, lab.window.events
    (folder / "friend.becl").write_text(json.dumps({"events": [race("track04_1", 7)]}))
    cup = {"cup name": "Friend", "event loop": "friend.becl"}
    (folder / "cups (1).ccnl").write_text(json.dumps({"cups": [cup]}))
    QFileDialog.getOpenFileNames = lambda *_: ([str(folder / "cups (1).ccnl")], "")
    QMessageBox.exec = lambda box: next(b for b in box.buttons() if "Add" in b.text()).click()
    events.import_files()
    number = len(events.cups.items)
    window.foot.save_button.click()
    window.foot.apply_button.click()
    lab.until(lambda: not window.commands.changing, 20)
    lab.say(f"cup start {number}")
    lab.wait(5)
    check("the imported cup has its races", "Laps: 7" in lab.say("eventloop list"))
    lab.say("cup abandon")


files = {"default_loop.becl": {"events": [race("track10_2", 3), race("track17_1", 3)]}}
with Lab(30396, files=files) as lab, TemporaryDirectory() as folder:
    lab.start()
    change_settings(lab)
    change_loop(lab)
    import_cup(lab, Path(folder))
    before = {path.name: path.read_bytes() for path in lab.save.glob("*.[bcs]*[lf]")}
    lab.stop()
    after = {name: (lab.save / name).read_bytes() for name in before}
    check("the files are the same after the stop", before == after)
    lab.start()
    check("the next start uses the settings", "100%" in lab.say("name"))
    check("and the event loop", "Laps: 9" in lab.say("eventloop list"))
    lab.stop()
sys.exit(bool(FAILED))
