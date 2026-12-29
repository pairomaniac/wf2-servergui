"""Start, answer, change track, survive a closed window, stop. A pattern for other checks."""

from lab import Lab

RACES = [
    {"level": [{"level id": track, "game mode id": "bangerrace"}],
     "rules": [{"laps": 3, "time limit": 5}], "bot count": 2}
    for track in ("track10_2", "track04_1")
]

with Lab(30391, files={"default_loop.becl": {"events": RACES}}) as lab:
    events = lab.window.events
    lab.window.server.name.setText("Renamed")
    lab.window.server.name.textEdited.emit("Renamed")
    lab.window.foot.save_button.click()
    lab.start()
    print("started:", lab.levels)
    print("name kept:", "Renamed" in lab.say("name"))
    print("players answered:", "BOT" in lab.say("players"))
    events.tree.setCurrentItem(events.find("group Tracks"))
    ids = [track.id for track in events.tracks_page.shown_tracks]
    events.page.table.selectRow(ids.index("track15_1"))
    before = len(lab.levels)
    events.tracks_page.play_button.click()
    print("play now:", lab.until(lambda: len(lab.levels) > before, 10), lab.levels[-1])
    lab.window.close()
    lab.open()
    print("reopened, running:", lab.window.runner.running)
    lab.stop()
    print("stopped")
