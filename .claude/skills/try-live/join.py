"""join.py FOLDER [PORT] [ADMIN_ID]: a server that the user joins from the game.

Run it in the background with LIMIT=3h. FOLDER/races.json can hold the races; without it there is
one of each type. Each line added to FOLDER/commands.txt goes to the console and `stop` ends the
server. The answers are printed, and FOLDER/server.log is a copy of the log.
"""

import json
import shutil
import signal
import sys
from pathlib import Path

from lab import Lab

from wf2_servergui.core.process import find_server
from wf2_servergui.core.settings import load_settings

TYPES = {
    "bangerrace": "track10_2", "gauntlet": "track10_2", "deathmatch": "track15_1",
    "demolitionderby": "track15_1", "lastmanstanding": "track15_1", "suiciderace": "track13_2_sr",
    "waypointrace": "track10_1",
}

folder = Path(sys.argv[1])
port = int(sys.argv[2]) if len(sys.argv) > 2 else 30397
if port == 30100 and find_server(load_settings().find_server()):
    raise SystemExit("The user's own server runs on this port.")
races = [
    {"level": [{"level id": track, "game mode id": mode}],
     "rules": [{"laps": 3, "time limit": 5}], "bot count": 11}
    for mode, track in TYPES.items()
]
if (folder / "races.json").exists():
    races = json.loads((folder / "races.json").read_text("utf-8"))
files = {"default_loop.becl": {"events": races}}
if len(sys.argv) > 3:
    # Without the bbmeta tags the server hangs at its start.
    admin = {"bbmeta": "ssrl v0 n1", "platform id": int(sys.argv[3]), "role": "admin"}
    files["server_privilege.sprv"] = {"bbmeta": "sprv v0 n1", "roles": [admin], "bans": []}
commands = folder / "commands.txt"
commands.write_text("")
signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))  # so that the server ends too

config = {"game port": port, "name": "Throwaway test", "password": ""}
with Lab(30397, config, files) as lab:
    lab.start()
    print("READY on port", port, "with", len(races), "races")
    done = 0
    while lab.window.runner.running:
        lab.wait(1)
        shutil.copy(lab.save / "server.log", folder)
        lines = commands.read_text().splitlines()
        for line in lines[done:]:
            if line == "stop":
                lab.stop()
                break
            print(f"> {line}\n{lab.say(line)}")
        done = len(lines)
print("ended")
