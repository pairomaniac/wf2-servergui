"""every_race.py PART OF: a generated loop of every layout, compared with a real server."""

import json
import random
import re
import sys
import time
from collections import Counter

from lab import Lab

from wf2_servergui.core import control, live
from wf2_servergui.core.events import FLAGS
from wf2_servergui.core.generator import DERBY
from wf2_servergui.core.server_config import split_flags
from wf2_servergui.core.tracks import DERBIES
from wf2_servergui.ui.generator_dialog import GeneratorDialog

SECONDS = 80  # run.sh stops everything after 100
SEED = 4  # the same for all parts, which share one loop
FIELDS = ("track", "mode", "laps", "cars", "bots", "runners", "damage")
RULES = {"minutes": "time limit", "reset_delay": "car reset delay (seconds)"}


def fill_in(dialog):
    """One race for each layout, and random settings of its own for some."""
    counts = Counter()
    for track in dialog.tracks:
        mode = random.choice(track.modes)
        counts[DERBY if mode in DERBIES else mode] += 1
        values = {
            "bots": random.randint(0, 12),
            "minutes": random.randint(1, 60),
            "cars": random.randint(13, 24),
            "reset_delay": random.randint(0, 20),
            "runners": random.randint(0, 100),
            "flags": " | ".join(random.sample(FLAGS, random.randint(1, 3))),
            "damage": random.choice(list(dialog.tab.damage)),
            "ai_set": random.choice(list(dialog.tab.ai_sets)),
            "cars_allowed": (
                random.choice(["only", "except"]),
                set(random.sample(list(dialog.tab.car_names), random.randint(1, 4))),
            ),
        }
        dialog.plan.own[track.id] = {
            name: value for name, value in values.items() if random.random() < 0.4
        }
    for mode, count in counts.items():
        dialog.counts[mode].setValue(count)
    dialog.name.setText("every_race")
    assert dialog.generate_button.isEnabled(), dialog.problem.text()
    return True


def flags(text):
    return set(split_flags(text, FLAGS)[0])


def differences(loop, index, server_dir):
    race, rules = live.read_race(server_dir), control.send(server_dir, "rules")
    wanted = {field: loop.get(index, field) for field in (*FIELDS, *RULES)}
    wanted["damage"] = wanted["damage"] or "normal"
    found = {field: getattr(race, field) for field in FIELDS}
    found["damage"] = found["damage"] or "normal"
    for field, key in RULES.items():
        found[field] = int(re.search(rf'"{re.escape(key)}": (\d+)', rules)[1])
    wanted["flags"] = flags(loop.get(index, "flags"))
    found["flags"] = flags(re.search(r'"flags": "(.*)"', rules)[1])
    return {name: (wanted[name], found[name]) for name in wanted if wanted[name] != found[name]}


part, of = int(sys.argv[1]), int(sys.argv[2])
end = time.monotonic() + SECONDS
random.seed(SEED)
with Lab(30410 + part) as lab:
    window, events = lab.window, lab.window.events
    GeneratorDialog.exec = fill_in
    events.generate()
    page = events.loops_page
    page.use_button.click()
    window.foot.save_button.click()
    assert not window.dirty, window.foot.changes.text()
    lab.start()
    loop = json.loads((lab.save / "every_race.becl").read_text("utf-8-sig"))["events"]
    mine, checked, wrong = range(part, len(loop), of), 0, 0
    for index in mine:
        if time.monotonic() > end:
            break
        control.send(window.server_dir, f"eventloop select {index}")
        track = {"track": page.tab.open("every_race").get(index, "track")}
        for _ in range(20):
            lab.wait(0.3)
            if live.read_values(window.server_dir, ["track"]) == track:
                break
        checked += 1
        if found := differences(page.tab.open("every_race"), index, window.server_dir):
            wrong += 1
            print(f"race {index + 1}, {track['track']}: (wanted, server) {found}")
    lab.stop()
print(f"part {part}: {checked} of {len(mine)} races compared, {wrong} differ")
sys.exit(wrong > 0 or checked < len(mine))
