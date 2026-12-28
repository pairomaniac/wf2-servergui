"""speed.py [big]: how long common actions take. big: 1000 races, 30 more event loops, 200 roles.

December 2026, normal and big: event loop 5 and 53 ms, laps 4 and 30, Tracks 13 and 13,
reload 21 and 65, poll 5 and 6, window 130 and 283. Below 100 ms feels instant.
"""

import json
import shutil
import statistics
import sys
import time

from lab import Lab

big = "big" in sys.argv[1:]


def measure(name, action, before=lambda: None, times=15):
    taken = []
    for number in range(times):
        before()
        start = time.perf_counter()
        action(number)
        lab.app.processEvents()
        taken.append((time.perf_counter() - start) * 1000)
    print(f"{name:20}{statistics.median(taken):7.1f} ms, worst {max(taken):.1f}")


with Lab(30399 if big else 30398) as lab:
    lab.start()  # the server makes its own event loop and cups
    lab.stop()
    if big:
        path = lab.save / "default_loop.becl"
        data = json.loads(path.read_text("utf-8-sig"))
        data["events"] = (data["events"] * 30)[:1000]
        for event in data["events"]:
            event.pop("bbmeta", None)
        path.write_text(json.dumps(data), "utf-8")
        for number in range(30):
            shutil.copy(path, lab.save / f"extra{number}.becl")
        people = [{"platform id": 76561200000000000 + n, "role": "admin"} for n in range(200)]
        roles = {"roles": people, "bans": []}
        (lab.save / "server_privilege.sprv").write_text(json.dumps(roles), "utf-8")
    window, events = lab.window, lab.window.events
    window.timer.stop()
    window.tabs.setCurrentWidget(events)
    measure("reload", lambda _: window.reload(), times=5)
    measure("poll", lambda _: window.poll())
    loop, cup = events.loop_items["default_loop"], events.cup_group.child(0)
    select = events.tree.setCurrentItem
    measure("open an event loop", lambda _: select(loop), lambda: select(cup))
    print(f"  with {events.page.table.rowCount()} races")
    measure("select a race", lambda n: events.page.table.selectRow(n + 1))
    measure("change laps", lambda n: events.loops_page.editor.numbers["laps"].setValue(n + 3))
    measure("duplicate a race", lambda _: events.loops_page.duplicate())
    measure("Tracks page", lambda _: events.tracks_page.show_tracks())
    measure("switch tab", lambda n: window.tabs.setCurrentIndex(n % 5))
    window.reload()  # nothing to ask about when it closes
    window.close()
    measure("open the window", lambda _: lab.open(), times=1)
