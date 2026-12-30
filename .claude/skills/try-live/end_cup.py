"""end_cup.py [PICTURE]: what is in the way of a cup asks whether to end it, and then goes on."""

import sys

from lab import Lab
from PySide6.QtWidgets import QMessageBox

asked, answer, wrong, errors = [], ["End cup"], [], []


def press(box):
    box.show()
    lab.wait(0.3)
    if len(sys.argv) > 1 and not asked:
        box.grab().save(sys.argv[1])
    asked.append(box.text())
    next(button for button in box.buttons() if answer[0] in button.text()).click()


def check(name, good):
    print("ok  " if good else "FAIL", name)
    wrong.extend([] if good else [name])


def in_cup():
    return "Cup is active" in lab.say("cup")


def press_and_wait(action):
    action()
    lab.until(lambda: not lab.window.commands.changing, 20)
    lab.wait(1)


QMessageBox.exec = press
with Lab(30401) as lab:
    lab.start()
    window, events = lab.window, lab.window.events
    window.show_error = lambda *text: errors.append(text)
    commands, page = window.commands, events.loops_page
    events.tree.setCurrentItem(events.loop_items["default_loop"])
    race = events.open("default_loop").rows()[4]
    jump = ["eventloop select 4"], {"track": race.track}
    lab.say("cup start 1")
    lab.wait(2)
    answer[0] = "Cancel"
    press_and_wait(lambda: commands.change(*jump))
    check("Cancel leaves the cup", len(asked) == 1 and in_cup())
    answer[0] = "End cup"
    press_and_wait(lambda: commands.change(*jump))
    check("jump ends the cup", len(asked) == 2 and not in_cup())
    check("the race is the one asked for", race.track in lab.levels[-1])
    for number, seconds in ((1, 0), (3, 0), (2, 2), (4, 2)):  # 0: the cup's own track still loads
        track = events.open("default_loop").rows()[number].track
        lab.say("cup start 2")
        lab.wait(seconds)
        errors.clear()
        press_and_wait(lambda: commands.change([f"eventloop select {number}"], {"track": track}))
        here = track in lab.levels[-1]
        check(f"race {number} after {seconds} s {errors or ''}", here and not errors)
    asked[2:] = []
    lab.say("cup start 1")
    lab.wait(2)
    page.table.selectRow(0)
    page.editor.numbers["laps"].setValue(7)
    window.foot.save_button.click()
    press_and_wait(window.foot.apply_button.click)
    check("Apply now ends the cup", len(asked) == 3 and not in_cup())
    check("the new laps are there", '"laps": 7' in lab.say("rules"))
    check("nothing is left to apply", window.foot.apply_button.isHidden())
    lab.say("cup start 1")
    lab.wait(2)
    track = next(each for each in events.tracks if each.id == "track17_1")
    commands.change([f"level {track.id}"], {"track": track.id})
    lab.until(lambda: not commands.changing, 20)
    check("Play now does not ask, and the cup goes on", len(asked) == 3 and in_cup())
    lab.stop()
sys.exit(bool(wrong))
