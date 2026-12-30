import json
import time

from helpers import (
    order,
    stored,
)
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import (
    QApplication,
    QInputDialog,
    QMessageBox,
)

from wf2_servergui.core import (
    presets,
)
from wf2_servergui.core.generator import Plan
from wf2_servergui.ui import theme
from wf2_servergui.ui.generator_dialog import GeneratorDialog, RulesDialog


def answer_generator(monkeypatch, fill_in, accept=True):
    """Fill the window in instead of showing it. Returns the dialogs."""
    opened = []

    def answer(dialog):
        opened.append(dialog)
        fill_in(dialog)
        return accept and dialog.generate_button.isEnabled()

    monkeypatch.setattr(GeneratorDialog, "exec", answer)
    return opened


def test_generate_a_new_event_loop(window, editing, save_dir, monkeypatch):
    def fill_in(dialog):
        assert not dialog.generate_button.isEnabled()
        dialog.counts["bangerrace"].setValue(4)
        dialog.counts["derby"].setValue(1)
        dialog.derbies["deathmatch"].click()
        dialog.derbies["lastmanstanding"].click()
        dialog.name.setText("default_loop")
        assert "exists" in dialog.problem.text() and not dialog.generate_button.isEnabled()
        dialog.name.setText("mix")
        dialog.numbers["bots"].setValue(3)
        assert dialog.generate_button.text() == "Generate 5 races"

    tracks = editing.tracks
    answer_generator(monkeypatch, fill_in)
    editing.generate_action.trigger()
    page = editing.loops_page
    assert page.shown_loop == "mix" and window.dirty and not (save_dir / "mix.becl").exists()
    assert editing.loop_items["mix"].text(0) == "mix *"
    modes = [event.mode for event in page.loop().rows()]
    assert modes == ["bangerrace"] * 2 + ["demolitionderby"] + ["bangerrace"] * 2
    assert {event.bots for event in page.loop().rows()} == {"3"}
    monkeypatch.setattr(QInputDialog, "getText", lambda *_: ("mix", True))
    errors = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *text: errors.append(text[-1]))
    editing.create(None)  # the unsaved one has the name already
    assert "mix exists already." in errors[0] and not (save_dir / "mix.becl").exists()
    page.use_button.click()
    window.foot.save_button.click()
    saved = json.loads((save_dir / "mix.becl").read_text())["events"]
    assert len(saved) == 5 and not window.dirty
    assert stored(save_dir)["game server config"][0]["event loop name"] == "mix"

    editing.tracks = tracks  # there is no server to read them from again
    window.refresh()
    opened = answer_generator(monkeypatch, lambda dialog: dialog.counts["gauntlet"].setValue(2))
    page.generate_action.trigger()
    assert opened[0].counts["bangerrace"].value() == 4 and opened[0].plan.replace
    assert len(page.loop().items) == 7 and window.dirty
    window.reload()
    assert len(editing.open("mix").items) == 5


def test_generated_loop_is_gone_after_revert(window, editing, monkeypatch):
    def fill_in(dialog):
        dialog.counts["bangerrace"].setValue(2)
        dialog.name.setText("mix")

    answer_generator(monkeypatch, fill_in)
    editing.generate()
    window.reload()
    assert "mix" not in editing.loop_items and "mix" not in editing.plans and not window.dirty


def test_generate_into_an_open_event_loop(window, editing, monkeypatch):
    tracks = editing.tracks
    opened = answer_generator(monkeypatch, lambda dialog: dialog.counts["gauntlet"].setValue(2))
    editing.loops_page.generate_action.trigger()
    assert opened[0].target() == "default_loop" and opened[0].name_field.isHidden()
    old = ["track01_1", "track02_1", "track03_1"]
    assert order(editing)[:3] == old and len(order(editing)) == 5
    assert editing.page.table.currentRow() == 3
    window.reload()
    editing.tracks = tracks
    window.refresh()

    def replace_all(dialog):
        dialog.counts["gauntlet"].setValue(2)
        dialog.how.setCurrentIndex(1)

    answer_generator(monkeypatch, replace_all)
    editing.loops_page.generate_action.trigger()
    assert sorted(order(editing)) == ["track01_1", "track02_1"]
    window.reload()
    editing.tracks = tracks
    window.refresh()
    answer_generator(monkeypatch, replace_all, accept=False)
    editing.loops_page.generate_action.trigger()
    assert order(editing) == old and not window.dirty


def test_changes_while_the_generator_is_open(window, editing, save_dir, processes, monkeypatch):
    errors = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *text: errors.append(text[-1]))
    tracks = editing.tracks

    def generate(meanwhile, target=""):
        editing.tracks = tracks

        def fill_in(dialog):
            dialog.counts["bangerrace"].setValue(2)
            dialog.name.setText("mix")
            meanwhile()

        answer_generator(monkeypatch, fill_in)
        editing.generate(target)

    generate(window.reload)  # its list of tracks stays
    assert len(editing.loops["mix"].items) == 2
    window.reload()

    generate(lambda: (save_dir / "mix.becl").write_text('{"events": []}'))
    assert "mix exists already." in errors.pop() and not window.dirty
    (save_dir / "mix.becl").unlink()
    window.reload()

    def start():
        window.runner.starting_since = time.monotonic()
        window.refresh()

    generate(start)
    assert "is starting" in errors.pop() and not window.dirty
    window.runner.starting_since = None
    window.refresh()

    def delete():
        (save_dir / "default_loop.becl").unlink()
        window.poll()

    generate(delete, "default_loop")
    assert "default_loop.becl" in errors.pop() and not window.dirty


def test_generator_tracks(window, editing, monkeypatch):
    dialog = GeneratorDialog(editing, Plan())
    table = dialog.table
    assert table.item(0, 3).text() == "3" and table.item(2, 3).text() == "–"  # a derby
    dialog.name.setText("mix")
    dialog.counts["waypointrace"].setValue(1)
    assert dialog.generate_button.isEnabled()
    dialog.search.setText("way venue")
    assert [row for row in range(4) if not table.isRowHidden(row)] == [3]
    dialog.untick_button.click()
    assert dialog.plan.unticked == {"track04_1"} and dialog.ticked.text() == "1 not ticked"
    assert dialog.problem.text() == "No ticked track allows Waypoint Race."
    assert dialog.counts["waypointrace"].property("bad")
    assert not dialog.generate_button.isEnabled()
    table.item(3, 0).setCheckState(Qt.CheckState.Checked)
    assert not dialog.counts["waypointrace"].property("bad")
    assert "No ticked" not in dialog.problem.text() and dialog.generate_button.isEnabled()
    dialog.search.clear()
    table.item(0, 3).setData(Qt.ItemDataRole.EditRole, 12)
    assert dialog.plan.laps["track01_1"] == 12

    def own(rules):
        assert rules.editor.numbers["bots"].value() == 8
        rules.editor.numbers["bots"].setValue(4)
        rules.editor.flags["disable tuning"].setChecked(False)
        return True

    monkeypatch.setattr(RulesDialog, "exec", own)
    table.selectRow(1)
    dialog.edit_button.click()
    assert dialog.plan.own == {"track02_1": {"bots": 4, "flags": "disable tuning"}}
    assert table.item(1, 4).text() == "Bots 4, No tuning"
    dialog.numbers["bots"].setValue(4)  # now the same as the others
    assert table.item(1, 4).text() == "No tuning"

    def common(rules):
        rules.editor.flags["disable upgrades"].setChecked(False)
        return True

    monkeypatch.setattr(RulesDialog, "exec", common)
    dialog.rules.click()
    assert dialog.rules.text() == "Custom…" and "disable upgrades" in dialog.rules.toolTip()


def test_generator_derbies_and_order(window, editing):
    dialog = GeneratorDialog(editing, Plan())
    dialog.name.setText("mix")
    dialog.show()
    QApplication.processEvents()
    fields = (*dialog.counts.values(), dialog.order)
    places = {box: box.mapTo(dialog, QPoint(0, 0)) for box in fields}
    assert not any(check.isEnabled() for check in dialog.derbies.values())
    dialog.counts["derby"].setValue(4)
    assert dialog.generate_button.isEnabled()
    for check in dialog.derbies.values():
        check.click()
    assert "type of derby" in dialog.problem.text() and not dialog.generate_button.isEnabled()
    QApplication.processEvents()
    assert all(box.mapTo(dialog, QPoint(0, 0)) == place for box, place in places.items())
    dialog.derbies["deathmatch"].click()
    assert dialog.plan.derbies == {"deathmatch"} and dialog.generate_button.isEnabled()
    dialog.untick_button.click()
    assert dialog.problem.text() == "No ticked track allows Derby."
    dialog.order.setCurrentIndex(dialog.order.findData("types"))
    assert dialog.plan.order == "types"


def test_generate_from_the_heading(window, editing, monkeypatch):
    editing.tree.setCurrentItem(editing.loop_group)
    opened = answer_generator(monkeypatch, lambda _: None, accept=False)
    editing.loops_page.generate_button.click()
    assert opened[0].plan.target == ""


def test_generator_follows_the_theme(window, editing, styled):
    app = QApplication.instance()
    dialog = GeneratorDialog(editing, Plan(unticked={"track02_1"}))
    for dark, colors in ((True, theme.DARK), (False, theme.LIGHT)):
        theme.apply(app, dark)
        QApplication.processEvents()
        shown = [dialog.table.item(row, 0).foreground().color().name() for row in (0, 1)]
        assert shown == [colors["text"], colors["disabled"]]


def test_preset_name_for_the_rules_of_the_generator(window, editing):
    presets.save("race", "No tuning", presets.RULES | {"flags": "disable tuning", "laps": 9})
    presets.save("race", "Long", presets.RULES | {"laps": 50})
    dialog = GeneratorDialog(editing, Plan())
    assert dialog.rules.text() == "Default…"  # Long differs only in what is not in these rules
    dialog.plan.common["flags"] = "disable tuning"
    dialog.show_rules()
    assert dialog.rules.text() == "No tuning…"


def test_the_rules_button_names_the_chosen_preset(window, editing, monkeypatch):
    presets.save("race", "Few cars", presets.RULES | {"cars": 12})
    presets.save("race", "Few & long", presets.RULES | {"cars": 12, "laps": 50})
    presets.save("cars", "No bus", ("except", {"school_bus"}))
    dialog = GeneratorDialog(editing, Plan())
    chosen = []

    def choose(rules):
        for kind, name in chosen:
            menu = rules.editor.presets if kind == "race" else rules.editor.car_presets
            menu.use(name, presets.read(kind).get(name, presets.RULES))
        return True

    monkeypatch.setattr(RulesDialog, "exec", choose)
    for names, text in (
        ([("race", "Few cars")], "Few cars…"),
        ([("race", "Few & long")], "Few && long…"),  # not the first with the same rules
        ([("cars", "No bus")], "Custom…"),  # the cars are only a part of the rules
        ([("race", "Default")], "Default…"),
    ):
        chosen[:] = names
        dialog.rules.click()
        assert dialog.rules.text() == text
    assert "max 24 cars" in dialog.rules.toolTip()


def test_generated_races_have_the_waypoint_order(window, editing):
    dialog = GeneratorDialog(editing, Plan())
    dialog.plan.common["order"] = "Collecting Free"
    dialog.show_rules()
    assert dialog.rules.text() == "Custom…" and "waypoints free" in dialog.rules.toolTip()
    assert dialog.own_text({"order": "Collecting Random"}) == "Waypoints random"


def test_a_key_ticks_the_selected_track(window, editing, monkeypatch):
    def fill_in(dialog):
        table = dialog.table
        table.clearSelection()
        table.setCurrentItem(None)
        dialog.toggle_track()  # nothing is selected
        assert not dialog.plan.unticked
        table.selectRow(1)
        dialog.toggle_track()
        assert dialog.plan.unticked == {dialog.tracks[1].id}
        dialog.toggle_track()
        assert not dialog.plan.unticked

    opened = answer_generator(monkeypatch, fill_in, accept=False)
    editing.generate_action.trigger()
    assert opened
