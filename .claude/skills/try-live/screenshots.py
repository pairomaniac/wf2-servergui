"""screenshots.py OUTPUT_FOLDER [dark]: the README pictures, with made-up names and IDs."""

import json
import os
import sys
from pathlib import Path

os.environ["QT_SCALE_FACTOR"] = "1.5"

from lab import REPO, Lab  # noqa: E402
from PySide6.QtCore import QItemSelectionModel, QPoint, QRect  # noqa: E402
from PySide6.QtGui import QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QMenu  # noqa: E402

from wf2_servergui.core import presets  # noqa: E402
from wf2_servergui.core.generator import Plan  # noqa: E402
from wf2_servergui.core.players import NO_ROLE, Player  # noqa: E402
from wf2_servergui.ui.backups_dialog import BackupsDialog  # noqa: E402
from wf2_servergui.ui.car_rules import CarsDialog  # noqa: E402
from wf2_servergui.ui.generator_dialog import GeneratorDialog  # noqa: E402
from wf2_servergui.ui.players_dialog import PlayersDialog  # noqa: E402
from wf2_servergui.ui.points_dialog import PointsDialog  # noqa: E402

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
NAMES = {"name": "Friday Night Wreckfest", "password": "dummy",
         "description": "Bangers every Friday. No hard feelings."}
GAP = 8  # between a menu and the edge


def picture_of(lab, dialog, path):
    """A small window by itself."""
    window, lab.window = lab.window, dialog
    lab.wait(0.4)
    lab.save_picture(path)
    lab.window = window
    dialog.reject()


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


def menu_picture(lab, button, inner, area, path):
    """`button` with its menu open, and in that the menu `inner` if there is one."""
    window, menu = lab.window, button.menu()
    corner = button.mapTo(window, QPoint(0, button.height()))
    menu.popup(window.mapToGlobal(corner))
    corner.setX(min(corner.x(), area.right() - menu.width() - GAP))
    menus = [(menu, corner)]
    if inner:
        menu.setActiveAction(inner.menuAction())
        inner.popup(window.mapToGlobal(corner))
        top = menu.actionGeometry(inner.menuAction()).top()
        menus.append((inner, corner + QPoint(-inner.width() + 2, top)))
    lab.wait(0.3)
    lab.window = Part(window, menus, area)
    lab.save_picture(path)
    lab.window = window
    for each in window.findChildren(QMenu):
        each.close()


def place(window, widget):
    return QRect(widget.mapTo(window, QPoint(0, 0)), widget.size())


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
    counts = {"bangerrace": 12, "gauntlet": 2, "suiciderace": 2, "waypointrace": 1, "derby": 3}
    generator = GeneratorDialog(events, Plan(counts=counts))
    generator.name.setText("friday_night")
    generator.resize(1200, 860)
    generator.show()
    picture_of(lab, generator, out / "generator.png")
    lab.start()
    events.tree.setCurrentItem(events.find("group Tracks"))
    ids = [track.id for track in events.tracks_page.shown_tracks]
    events.page.table.selectRow(ids.index("track12_1"))  # Dalsbanen: its map has two routes
    lab.picture(events, out / "play-now.png")
    more = [lab.save / f"{name}.becl" for name in ("derby_evening", "friday_night")]
    for path in more:
        path.write_bytes((lab.save / "default_loop.becl").read_bytes())
    window.reload()
    events.tree.setCurrentItem(events.find("group Tracks"))
    tracks = events.tracks_page
    tracks.type_filter.setCurrentIndex(tracks.type_filter.findData("suiciderace"))
    for row in (1, 2, 4):
        tracks.table.selectionModel().select(
            tracks.table.model().index(row, 1),
            QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows,
        )
    lab.wait(0.3)
    area = place(window, tracks.list_part).adjusted(-GAP, -GAP, GAP, 0)
    area.setHeight(290)
    menu_picture(lab, tracks.add_button, None, area, out / "add-to.png")
    tracks.type_filter.setCurrentIndex(0)
    for path in more:
        path.unlink()
    window.reload()
    lab.say("players")
    window.tabs.setCurrentWidget(window.log)
    lab.wait(0.3)
    window.log.note.setText("~/Wreckfest 2/server.log")
    lab.save_picture(out / "log.png")
    window.read_race()
    assert lab.until(lambda: window.race_dialog.old, 15), "the server did not answer"
    picture_of(lab, window.race_dialog, out / "current-race.png")
    people = PlayersDialog(window)
    people.show()
    names = (("RustyFender", "admin"), ("Mudflap", "moderator"), ("Sofa King", NO_ROLE),
             ("Banger Betty", "vip"), ("DentCollector", NO_ROLE))
    people.show_players([
        Player(number, name, 76561200000000031 + number, role, "")
        for number, (name, role) in enumerate(names)
    ])
    people.table.selectRow(2)
    people.resize(860, 380)
    picture_of(lab, people, out / "players.png")
    lab.stop()
    lab.wait(2)

    # Presets and rules in the list of races.
    no_buses = ("except", {"school_bus", "motorhome"})
    presets.save("cars", "No buses", no_buses)
    hard = presets.RULES | {"laps": 8, "bots": 12, "flags": "disable upgrades | disable tuning"}
    presets.save("race", "Hard night", hard)
    presets.save("race", "Long race", presets.RULES | {"laps": 15, "bots": 8})
    presets.save("race", "Quick and full", presets.RULES | {"laps": 3, "bots": 23})
    presets.save("points", "Winner takes most", [25, 15, 10, 6, 4, 3, 2, 1])
    events.tree.setCurrentItem(events.loop_items["default_loop"])
    loop, page = events.loops_page.loop(), events.loops_page
    for row in (1, 4, 8):
        page.table.selectRow(row)
        page.editor.use_preset(hard)
    for row in (2, 6):
        loop.set_cars(row, *no_buses)
    loop.set(6, "flags", "disable car resets")
    loop.set(10, "order", "Collecting Free")
    events.edited()
    window.save_button.click()
    window.tabs.setCurrentWidget(events)
    page.table.selectRow(4)
    lab.wait(0.3)
    area = place(window, page.side)
    area.setHeight(376)
    editor = page.editor
    menu_picture(lab, editor.more_button, editor.presets, area, out / "presets.png")
    menu_picture(lab, editor.more_button, editor.apply_menu, area, out / "apply-to-all.png")
    cars = CarsDialog(window, no_buses, editor.car_names)
    cars.show()
    picture_of(lab, cars, out / "allowed-cars.png")
    points = PointsDialog(window, [25, 15, 10, 6, 4, 3, 2, 1])
    points.show()
    picture_of(lab, points, out / "points.png")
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
    backups.resize(620, 370)
    backups.show()
    for row in range(backups.tree.topLevelItemCount()):
        top = backups.tree.topLevelItem(row)
        if top.text(0).startswith("default_loop"):
            top.setExpanded(True)
            backups.tree.setCurrentItem(top.child(1))
    picture_of(lab, backups, out / "backups.png")
for path in sorted(out.glob("*.png")):
    old = QImage(str(REPO / "assets/readme" / path.name))
    print(path.name, "same" if QImage(str(path)) == old else "differs")
