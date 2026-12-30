"""Move and add several races, and rename and delete event loops while the server runs."""

import json
import sys

from lab import Lab
from PySide6.QtWidgets import QInputDialog, QMessageBox

from wf2_servergui.core.events import read_events

results = {}
with Lab(30400) as lab:
    lab.start()  # the server makes its own event loop and cups
    lab.stop()
    lab.wait(2)
    window, events = lab.window, lab.window.events
    window.reload()
    page = events.loops_page
    default = events.open("default_loop")
    del default.items[6:]
    for name in ("spare", "cup_races"):
        (lab.save / f"{name}.becl").write_text(json.dumps({"events": default.items[:2]}), "utf-8")
    events.edited()
    events.cups.set(0, "loop", "cup_races.becl")
    window.foot.save_button.click()

    # Several races are moved, and others go to another event loop. The server has to play that.
    events.tree.setCurrentItem(events.loop_items["default_loop"])
    page.select_races([0, 1], 0)
    page.reorder.step(1)
    page.select_races([3, 4], 3)
    page.add_to("spare")
    wanted = {
        name: [race.track for race in events.open(name).rows()]
        for name in ("default_loop", "spare")
    }
    window.foot.undo_button.click()
    window.foot.redo_button.click()
    window.foot.save_button.click()
    lab.start()

    def tracks():
        """What the server has in its event loop."""
        found = []
        for race in range(len(read_events(lab.save / f"{events.active_loop()}.becl"))):
            before = len(lab.levels)
            lab.say(f"eventloop select {race}")
            lab.until(lambda: len(lab.levels) > before, 10)
            found.append(lab.levels[-1].rpartition("(")[2].rstrip(")"))
        return found

    results["moved races"] = tracks() == wanted["default_loop"]
    names = ["spare_2"]
    QInputDialog.getText = lambda *_, **__: (names[0], True)
    QMessageBox.question = lambda *_: QMessageBox.StandardButton.Yes
    events.tree.setCurrentItem(events.loop_items["default_loop"])
    results["the one in use stays"] = not (
        page.rename_action.isEnabled() or page.delete_action.isEnabled()
    )
    events.tree.setCurrentItem(events.loop_items["spare"])
    page.rename_action.trigger()
    page.use_button.click()
    lab.until(lambda: events.active_loop() == "spare_2", 15)
    lab.wait(2)
    results["renamed and used"] = tracks() == wanted["spare"]

    names[0] = "cup_2"
    events.tree.setCurrentItem(events.loop_items["cup_races"])
    page.rename_action.trigger()
    results["the cup waits"] = "cups" in events.unapplied
    before = len(lab.levels)
    lab.say("cup start 1")
    results["cup before Apply now"] = lab.until(lambda: len(lab.levels) > before, 10)
    lab.say("cup abandon")
    lab.wait(2)
    window.foot.apply_button.click()
    results["applied"] = lab.until(lambda: not events.unapplied, 15)
    before = len(lab.levels)
    lab.say("cup start 1")
    results["cup after Apply now"] = lab.until(lambda: len(lab.levels) > before, 10)
    count = len(events.cups.items)
    events.tree.setCurrentItem(events.loop_items["cup_2"])
    page.delete_action.trigger()  # while its cup is played
    before = len(lab.levels)
    lab.say("eventloop select 1")
    results["next race of the deleted cup"] = lab.until(lambda: len(lab.levels) > before, 10)
    lab.say("cup abandon")
    lab.wait(2)
    window.foot.apply_button.click()
    results["applied without the cup"] = lab.until(lambda: not events.unapplied, 15)
    results["the cup is gone"] = len(events.cups.items) == count - 1
    results["files"] = {p.stem for p in lab.save.glob("*.becl")} == {"default_loop", "spare_2"}
    for name in ("one", "two", "three"):
        (lab.save / f"{name}.becl").write_bytes((lab.save / "default_loop.becl").read_bytes())
    window.reload()
    events.tree.setCurrentItem(events.loop_group)
    page.entries.choose(["one", "three"])
    page.delete_button.click()
    results["several deleted"] = {p.stem for p in lab.save.glob("*.becl")} == {
        "default_loop", "spare_2", "two"
    }
    page.entries.choose(["spare_2", "two"])
    results["not with the one in use"] = not page.delete_button.isEnabled()
    results["still runs"] = window.runner.running
    lab.stop()
for name, ok in results.items():
    print("ok  " if ok else "FAIL", name)
sys.exit(not all(results.values()))
