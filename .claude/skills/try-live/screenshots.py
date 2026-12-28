"""screenshots.py OUTPUT_FOLDER [dark]: the README pictures, with made-up names and IDs."""

import os
import sys
from pathlib import Path

os.environ["QT_SCALE_FACTOR"] = "1.5"

from lab import REPO, Lab  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
NAMES = {"name": "Friday Night Wreckfest", "password": "dummy",
         "description": "Bangers every Friday. No hard feelings."}

with Lab(30392, NAMES, dark="dark" in sys.argv[2:]) as lab:
    lab.start()  # the server makes its own event loop and cups
    lab.stop()
    (lab.save / "server.log").unlink()
    lab.wait(2)
    window, events, roles = lab.window, lab.window.events, lab.window.roles
    for number, role in ((11, "Admin"), (12, "Moderator"), (13, "VIP")):
        roles.role_id.setText(str(76561200000000000 + number))
        roles.role.setCurrentText(role)
        roles.role_add.click()
    roles.ban_id.setText("76561200000000021")
    roles.permanent.setChecked(True)
    roles.ban_add.click()
    roles.permanent.setChecked(False)
    roles.ban_id.setText("76561200000000022")
    roles.ban_type.setCurrentText("Silenced")
    roles.ban_add.click()
    if not events.loops_page.ai_button.isHidden():
        events.loops_page.ai_button.click()
    window.save_button.click()
    events.tree.setCurrentItem(events.loop_items["default_loop"])
    events.page.table.selectRow(1)
    lab.picture(events, out / "event-loop.png")
    events.tree.setCurrentItem(events.cup_group.child(2))
    lab.picture(events, out / "cup.png")
    lab.picture(window.server_page, out / "server.png")
    lab.picture(window.roles_page, out / "roles-and-bans.png")
    lab.start()
    events.tree.setCurrentItem(events.find("group Tracks"))
    ids = [track.id for track in events.tracks_page.shown_tracks]
    events.page.table.selectRow(ids.index("track12_1"))  # Dalsbanen: its map has two routes
    lab.picture(events, out / "play-now.png")
    lab.say("players")
    window.tabs.setCurrentWidget(window.log)
    lab.wait(0.3)
    window.log.note.setText("~/Wreckfest 2/server.log")
    window.grab().save(str(out / "log.png"))
    lab.stop()
for path in sorted(out.glob("*.png")):
    old = QImage(str(REPO / "assets/readme" / path.name))
    print(path.name, "same" if QImage(str(path)) == old else "differs")
