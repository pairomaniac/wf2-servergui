"""Split the server's own event loop into cups, and compare what the server plays with the files.

The event loop of the first cup is renamed before.
"""

import json

from lab import Lab
from PySide6.QtWidgets import QInputDialog

from wf2_servergui.ui.split_dialog import SplitDialog

with Lab(30394) as lab:
    lab.start()  # the server makes its own event loop and cups
    lab.stop()
    lab.wait(2)
    window, events = lab.window, lab.window.events
    window.reload()
    loop = events.open("default_loop")
    for row in reversed(range(12, len(loop.items))):
        loop.remove(row)
    events.edited()

    def choose(dialog):
        dialog.replace.setChecked(True)
        print("window:", dialog.heading.text(), "|", dialog.problem.text())
        return dialog.make_button.isEnabled()

    SplitDialog.exec = choose
    events.split_loop("default_loop")
    window.foot.save_button.click()
    QInputDialog.getText = lambda *_, **__: ("renamed", True)
    events.rename_loop(events.cups.get(0, "loop").removesuffix(".becl"))
    cups = json.loads((lab.save / "server_cup_config.ccnl").read_text("utf-8"))["cups"]
    print("ok  " if cups[0]["event loop"] == "renamed.becl" else "FAIL", "renamed")
    lab.start()
    for number, cup in enumerate(cups, 1):
        races = json.loads((lab.save / cup["event loop"]).read_text("utf-8"))["events"]
        wanted, played = [race["level"][0]["level id"] for race in races], []
        for race in range(len(wanted)):
            before = len(lab.levels)
            lab.say(f"cup start {number}" if race == 0 else f"eventloop select {race}")
            lab.until(lambda: len(lab.levels) > before, 10)  # noqa: B023
            played.append(lab.levels[-1].rpartition("(")[2].rstrip(")"))
        print("ok  " if played == wanted else "FAIL", cup["cup name"], played, wanted)
        lab.say("cup abandon")
        lab.wait(1)
    refused = [line for line in lab.log.splitlines() if "Server Error" in line and "Cup" in line]
    print("refused:", refused or "none")
    lab.stop()
