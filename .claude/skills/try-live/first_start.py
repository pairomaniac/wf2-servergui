"""first_start.py: resets and starts through the window. The first start has a log and usable tabs.

The server then has its usual port, so this needs a network of its own:
    unshare -rn sh -c 'ip link set lo up; cd .claude/skills/try-live; ./run.sh first_start.py'
"""

import json
import socket
import sys

from lab import Lab
from PySide6.QtWidgets import QMessageBox

from wf2_servergui.core.settings import Settings, save_settings

if [name for _, name in socket.if_nameindex()] != ["lo"]:
    sys.exit("Not in a network of its own: see the top of this file.")
wrong = []


def check(name, good):
    print("ok  " if good else "FAIL", name)
    wrong.extend([] if good else [name])


def start(seconds):
    """Whether the Log tab shows this start. It also has the lines of earlier ones."""
    page, runner = window.log.text, window.runner
    before = page.toPlainText().count("Server Started")
    window.bar.start_button.click()
    return lab.until(
        lambda: runner.running and page.toPlainText().count("Server Started") > before, seconds
    )


QMessageBox.warning = lambda *_: QMessageBox.StandardButton.Yes
with Lab(30399) as lab:
    window, path = lab.window, lab.save / "server_config.scnf"
    for turn in range(3):
        window.settings.reset_button.click()
        check("the reset took the config away", not path.exists())
        check("the Log tab shows the start", start(25))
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

with Lab(30399) as lab:  # a new computer: no save folder, and no Proton prefix
    lab.window.close()
    save_settings(Settings(proton_dir=str(lab.proton)))
    lab.open()
    window = lab.window
    check("there is no save folder", window.save_dir is None and not (lab.root / "compat").exists())
    check("the Log tab shows the very first start", start(40))
    lab.wait(2)
    check("the server runs", window.runner.running and lab.say("cup").startswith("Cup is inactive"))
    check("all tabs can be used", all(window.tabs.isTabEnabled(tab) for tab in range(5)))
    check("it has its races and cups", len(list(window.save_dir.glob("*.[bc]*"))) >= 2)
    lab.stop()
sys.exit(bool(wrong))
