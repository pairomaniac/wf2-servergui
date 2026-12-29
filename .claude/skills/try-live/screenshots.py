"""screenshots.py OUTPUT_FOLDER [dark]: the README pictures, with made-up names and IDs.

The README has two kinds: over the full width, or two of the same size beside each other.
"""

import json
import os
import sys
from dataclasses import replace
from pathlib import Path

os.environ["QT_SCALE_FACTOR"] = "1.5"

from lab import REPO, Lab  # noqa: E402
from PySide6.QtCore import QItemSelectionModel, QPoint, QRect, QSize, Qt  # noqa: E402
from PySide6.QtGui import QImage, QPainter  # noqa: E402

from wf2_servergui.core import presets  # noqa: E402
from wf2_servergui.core.control import command_line  # noqa: E402
from wf2_servergui.core.generator import Plan  # noqa: E402
from wf2_servergui.core.players import NO_ROLE, Player  # noqa: E402
from wf2_servergui.core.update import VERSION  # noqa: E402
from wf2_servergui.ui.backups_dialog import BackupsDialog  # noqa: E402
from wf2_servergui.ui.car_rules import CarsDialog  # noqa: E402
from wf2_servergui.ui.generator_dialog import GeneratorDialog  # noqa: E402
from wf2_servergui.ui.players_dialog import PlayersDialog  # noqa: E402
from wf2_servergui.ui.points_dialog import PointsDialog  # noqa: E402
from wf2_servergui.ui.split_dialog import SplitDialog  # noqa: E402

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
NAMES = {"name": "Friday Night Wreckfest", "password": "dummy",
         "description": "Bangers every Friday. No hard feelings."}
GAP = 8  # around a part of the window
WINDOW = QSize(1080, 760)  # small, so that its text can be read in the README
LOOPS = ("derby_evening", "friday_night", "long_races", "short_tracks")  # beside default_loop
WIDE = 860  # of what is about as wide as the README
HALF = 456  # of each picture of a pair


class Part:
    """A part of the window with its open menus, which are windows of their own."""

    def __init__(self, window, menus, area):
        self.window, self.menus, self.area = window, menus, area

    def grab(self):
        whole = self.window.grab()
        painter = QPainter(whole)
        for menu, place in self.menus:
            painter.drawPixmap(place, menu.grab())
        painter.end()
        ratio = whole.devicePixelRatio()
        corner, size = self.area.topLeft() * ratio, self.area.size() * ratio
        return whole.copy(QRect(corner, size))


def save(lab, shown, path):
    """`shown` instead of the window."""
    window, lab.window = lab.window, shown
    lab.save_picture(path)
    lab.window = window


def dialog_picture(lab, dialog, path, width, height):
    dialog.show()
    dialog.resize(width, height)
    lab.wait(0.4)
    size = dialog.size()
    assert (size.width(), size.height()) == (width, height), f"{path.name}: {size}"
    save(lab, dialog, path)
    dialog.reject()


def half_picture(lab, widget, path, height, button=None, inner=None):
    """The top of `widget`, with the menu of `button` open, and in that the menu `inner`."""
    window = lab.window
    widget.setFixedWidth(HALF - 2 * GAP)
    lab.wait(0.3)
    corner = widget.mapTo(window, QPoint(0, 0)) - QPoint(GAP, GAP)
    area, menus = QRect(corner, QSize(HALF, height)), []
    if button:
        menu = button.menu()
        spot = button.mapTo(window, QPoint(0, button.height()))
        menu.popup(window.mapToGlobal(spot))
        spot.setX(min(spot.x(), area.right() - menu.width() - 2 * GAP))
        menus.append((menu, spot))
        if inner:
            menu.setActiveAction(inner.menuAction())
            inner.popup(window.mapToGlobal(spot))
            top = menu.actionGeometry(inner.menuAction()).top()
            menus.append((inner, spot + QPoint(-inner.width() + 2, top)))
        lab.wait(0.3)
    save(lab, Part(window, menus, area), path)
    for menu, _ in menus:
        menu.close()
    widget.setMinimumWidth(0)
    widget.setMaximumWidth(16777215)


def section_picture(lab, inside, path, last=None):
    """The section of the settings that has the widget `inside`, up to the one that has `last`."""
    lab.wait(0.3)
    area = QRect()
    for section in (inside.parentWidget(), (last or inside).parentWidget()):
        area |= QRect(section.mapTo(lab.window, QPoint(0, 0)), section.size())
    area.adjust(-GAP, -GAP, GAP, GAP)
    save(lab, Part(lab.window, [], area), path)


with Lab(30392, NAMES, dark="dark" in sys.argv[2:]) as lab:
    lab.start()  # the server makes its own event loop and cups
    lab.stop()
    (lab.save / "server.log").unlink()
    lab.wait(2)
    window, events, roles = lab.window, lab.window.events, lab.window.roles
    window.resize(WINDOW)
    for name in LOOPS:
        (lab.save / f"{name}.becl").write_bytes((lab.save / "default_loop.becl").read_bytes())
    window.reload()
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
    window.resize(1200, 760)  # room for the name of the loop and the layouts
    lab.picture(events, out / "event-loop.png")
    window.resize(WINDOW.width(), 880)
    lab.picture(window.server_page, out / "server.png")
    window.resize(WINDOW.width(), 540)
    lab.picture(window.roles_page, out / "roles-and-bans.png")

    # As if there were new versions.
    window.resize(WIDE, 1000)
    window.tabs.setCurrentWidget(window.settings_page)
    about = window.settings.about
    about.setText(about.text().replace(VERSION, "0.3.0"))  # an installed copy can say another one
    window.updates.show_release("0.4.0", "")
    window.updates.show_newest_build("27500000", "")
    section_picture(lab, window.settings.release_text, out / "app-update.png")
    section_picture(lab, window.settings.update_text, out / "server-update.png")
    window.updates.show_release("", "")
    window.updates.show_newest_build("", "")
    # As with the usual save folder: the lab's own would be in the command.
    settings = window.settings
    settings.runs.setText(command_line(replace(settings.settings, save_dir="")))
    launch, files = settings.runs.parentWidget(), settings.export_button
    section_picture(lab, launch, out / "launch-export-reset.png", files)

    window.resize(WINDOW)
    counts = {"bangerrace": 12, "gauntlet": 2, "suiciderace": 2, "waypointrace": 1, "derby": 3}
    generator = GeneratorDialog(events, Plan(counts=counts))
    generator.name.setText("saturday_mix")
    dialog_picture(lab, generator, out / "generator.png", WINDOW.width(), WINDOW.height())

    evening = events.open("friday_night")
    del evening.items[20:]
    split = SplitDialog(events, "friday_night")
    names = ("Turnip Cup", "Rockies Rally", "Mud and Glory", "The Long Way Round")
    split.replace.setChecked(True)
    for line, name in zip(split.names, names, strict=False):
        line.setText(name)
        split.renamed(line)
    dialog_picture(lab, split, out / "split-into-cups.png", WINDOW.width(), 560)
    window.reload()

    lab.start()
    # As if it were online with players on it. The addresses are made up.
    window.timer.stop()
    window.resize(1200, WINDOW.height())
    log = window.log.reader
    log.address, log.reachable, log.players = "203.0.113.5:30100", True, {"1", "2", "3", "4", "5"}
    window.state_text = "Running (online)"
    window.refresh()
    lab.wait(0.3)
    window.refresh()
    window.addresses.local_text.setText("192.168.1.20:30100")
    bar = window.stop_button.parentWidget()
    save(lab, Part(window, [], QRect(bar.mapTo(window, QPoint(0, 0)), bar.size())),
         out / "running.png")
    log.address, log.reachable, log.players = "", None, set()
    window.resize(WINDOW)
    window.timer.start()
    window.tabs.setCurrentWidget(events)
    events.tree.setCurrentItem(events.find("group Tracks"))
    tracks = events.tracks_page
    ids = [track.id for track in tracks.shown_tracks]
    tracks.table.selectRow(ids.index("track12_1"))  # Dalsbanen: its map has two routes
    window.message = ""
    half_picture(lab, tracks.side, out / "play-now.png", 448)
    window.commands.read_race()
    assert lab.until(lambda: window.commands.race_dialog.old, 15), "the server did not answer"
    dialog_picture(lab, window.commands.race_dialog, out / "current-race.png", HALF, 448)
    tracks.type_filter.setCurrentIndex(tracks.type_filter.findData("bangerrace"))
    for row in (1, 2, 4):
        flag = QItemSelectionModel.SelectionFlag
        tracks.table.selectionModel().select(
            tracks.table.model().index(row, 1), flag.Select | flag.Rows
        )
    half_picture(lab, tracks.list_part, out / "add-to.png", 390, tracks.add_button)
    tracks.type_filter.setCurrentIndex(0)
    names = (("Piplup", "admin"), ("Wobbuffet", "moderator"), ("Meowth", NO_ROLE),
             ("Jigglypuff", "vip"), ("Oshawott", NO_ROLE))
    people = PlayersDialog(window)
    people.show_players([
        Player(number, name, 76561200000000031 + number, role, "")
        for number, (name, role) in enumerate(names)
    ])
    people.table.selectRow(2)
    dialog_picture(lab, people, out / "players.png", WIDE, 370)
    window.resize(WIDE, 540)
    lab.say("players")
    window.tabs.setCurrentWidget(window.log)
    lab.wait(0.3)
    window.log.note.setText("~/Wreckfest 2/server.log")
    corner = window.log.mapTo(window, QPoint(0, 0))
    save(lab, Part(window, [], QRect(corner, window.log.size())), out / "log.png")
    lab.stop()
    lab.wait(2)

    # Presets, and the menus of a race and a cup.
    window.resize(WINDOW)
    no_buses = ("except", {"school_bus", "motorhome"})
    presets.save("cars", "No buses", no_buses)
    hard = presets.RULES | {"laps": 8, "bots": 12, "flags": "disable upgrades | disable tuning"}
    presets.save("race", "Hard night", hard)
    presets.save("race", "Long race", presets.RULES | {"laps": 15, "bots": 8})
    presets.save("race", "Quick and full", presets.RULES | {"laps": 3, "bots": 23})
    points = [25, 15, 10, 6, 4, 3, 2, 1]
    presets.save("points", "Winner takes most", points)
    window.tabs.setCurrentWidget(events)
    events.tree.setCurrentItem(events.loop_items["default_loop"])
    page, editor = events.loops_page, events.loops_page.editor
    page.table.selectRow(4)
    editor.use_preset(hard)
    window.save_button.click()
    more = editor.more_button
    half_picture(lab, page.side, out / "presets.png", 390, editor.preset_button)
    half_picture(lab, page.side, out / "apply-to-all.png", 390, more, editor.apply_menu)
    cars = CarsDialog(window, no_buses, editor.car_names)
    cars.show()
    cars.box.cars.setCurrentRow(-1)
    ticked = [row for row in range(cars.box.cars.count())
              if cars.box.cars.item(row).checkState() == Qt.CheckState.Checked]
    lab.wait(0.3)
    cars.box.cars.scrollToItem(cars.box.cars.item(ticked[-1] - 1))
    dialog_picture(lab, cars, out / "allowed-cars.png", HALF, 390)
    events.tree.setCurrentItem(events.cup_group.child(2))
    half_picture(lab, events.cups_page.side, out / "cup.png", 460)
    dialog_picture(lab, PointsDialog(window, points), out / "points.png", HALF, 460)

    folder = lab.save / "backups"
    for old in folder.iterdir():
        old.unlink()
    races = json.loads((lab.save / "default_loop.becl").read_text("utf-8"))["events"]
    for name, time, count in (
        ("default_loop", "20261228-213005", 44), ("default_loop", "20261227-190412", 38),
        ("default_loop", "20261220-174951", 30), ("friday_night", "20261226-201530", 20),
    ):
        content = json.dumps({"events": races[:count]})
        (folder / f"{name}.becl.{time}-000000.bak").write_text(content, "utf-8")
    for name in ("server_config.scnf", "cups.ccnl"):
        if (lab.save / name).exists():
            copy = folder / f"{name}.20261228-212210-000000.bak"
            copy.write_bytes((lab.save / name).read_bytes())
    backups = BackupsDialog(window, lab.save)
    for row in range(backups.tree.topLevelItemCount()):
        top = backups.tree.topLevelItem(row)
        if top.text(0).startswith("default_loop"):
            top.setExpanded(True)
            backups.tree.setCurrentItem(top.child(1))
    dialog_picture(lab, backups, out / "backups.png", WIDE, 370)
for path in sorted(out.glob("*.png")):
    old = QImage(str(REPO / "assets/readme" / path.name))
    print(path.name, "same" if QImage(str(path)) == old else "differs")
