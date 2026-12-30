"""first_start.py: resets and starts through the window. The first start has a log and usable tabs.

The server then has its usual port, so this needs a network of its own:
    unshare -rn sh -c 'ip link set lo up; cd .claude/skills/try-live; ./run.sh first_start.py'
"""

import json
import socket
import sys

from lab import Lab
from PySide6.QtWidgets import QMessageBox

if [name for _, name in socket.if_nameindex()] != ["lo"]:
    sys.exit("Not in a network of its own: see the top of this file.")
wrong = []


def check(name, good):
    print("ok  " if good else "FAIL", name)
    wrong.extend([] if good else [name])


QMessageBox.warning = lambda *_: QMessageBox.StandardButton.Yes
with Lab(30399) as lab:
    window, path = lab.window, lab.save / "server_config.scnf"
    for turn in range(3):
        window.settings.reset_button.click()
        check("the reset took the config away", not path.exists())
        window.bar.start_button.click()
        came = lab.until(lambda: "Server Started" in window.log.text.toPlainText(), 25)
        check("the Log tab shows the start", came)
        lab.wait(2)
        check("all tabs can be used", all(window.tabs.isTabEnabled(tab) for tab in range(5)))
        check("no notice", not any(window.config_error))
        config = json.loads(path.read_text("utf-8-sig"))
        net, game = config["net server config"][0], config["game server config"][0]
        check("the config is complete", net["game port"] == 30100 and "voting time" in game)
        limits = [n for n in game["auto ban report limits"][0].values() if type(n) is int]
        check("with its own values", net["description"] and limits == [2, 4, 8])
        check("the race is shown", bool(window.log.current_race()))
        lab.stop()
        lab.wait(1)
sys.exit(bool(wrong))
