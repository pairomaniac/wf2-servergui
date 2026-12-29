from helpers import DAMAGE, SERVER, add_to, cells, group, saved_loop, show_tracks, shown, wait_until

from wf2_servergui.core import (
    control,
)
from wf2_servergui.core.track_map import TrackMap
from wf2_servergui.core.tracks import Track
from wf2_servergui.ui import events_tab, tracks_page
from wf2_servergui.ui.race_table import LAYOUT


def test_play_now_and_jump(window, processes, save_dir, monkeypatch):
    commands = []
    monkeypatch.setattr(control, "send", lambda folder, text: commands.append(text))
    events = window.events  # no answer, as from a console that is visible
    track = Track("track10_1", "track10", "Crash Canyon", "Waypoint Race", "", "", "")
    events.set_game_data(None, [track], {}, {}, {})
    events.load(window.config, save_dir)
    assert events.loops_page.jump_button.isHidden()
    processes.append((5, [SERVER]))
    window.poll()
    assert events.loops_page.jump_button.isEnabled()
    events.page.table.selectRow(0)
    events.loops_page.jump_button.click()
    wait_until(lambda: commands == ["cup", "eventloop select 0"])
    wait_until(lambda: not window.commands.changing)
    show_tracks(window, "", 0)
    assert events.page is events.tracks_page
    events.tracks_page.play_button.click()
    wait_until(lambda: commands[2:] == ["level track10_1"])
    wait_until(lambda: not window.commands.changing)
    assert "own window" in window.foot.changes.text()
    events.tree.setCurrentItem(group(window, 0)[1])  # a loop that is not in use
    assert events.loops_page.jump_button.isHidden()
    assert not shown(events.tracks_page.play_button, events)


def test_play_now_needs_a_running_server(window, save_dir):
    track = Track("track10_1", "track10", "Crash Canyon", "Waypoint Race", "", "", "")
    window.events.set_game_data(None, [track], {}, {}, {})
    window.events.load(window.config, save_dir)
    show_tracks(window, "", 0)
    assert window.events.tracks_page.play_button.isHidden()


def test_change_track(editing):
    editing.page.table.selectRow(0)
    combo = editing.loops_page.editor.venue  # each has one layout here
    combo.setCurrentIndex(combo.findData("track04"))
    loop = editing.loops_page.loop()
    assert [loop.get(0, field) for field in ("track", "mode", "weather")] == [
        "track04_1", "waypointrace", ""
    ]
    types = editing.loops_page.editor.mode
    assert [types.itemData(row) for row in range(types.count())] == ["waypointrace"]
    editing.page.table.selectRow(1)
    types.setCurrentIndex(types.findData("gauntlet"))
    combo.setCurrentIndex(combo.findData("track01"))
    assert loop.get(1, "mode") == "gauntlet"  # not the usual one, so it is kept if possible
    combo.setCurrentIndex(combo.findData("track03"))
    assert loop.get(1, "mode") == "deathmatch"


def test_add_all_layouts_of_a_race_type(window, editing, save_dir):
    types = editing.tracks_page.type_filter
    assert [types.itemText(index) for index in range(types.count())] == [
        "All race types", "Banger Racing", "Deathmatch", "Demolition Derby", "Chase",
        "Last Man Standing", "Waypoint Race",
    ]
    before = [event.track for event in editing.open("default_loop").rows()]
    show_tracks(window, "gauntlet")
    assert [editing.page.table.item(row, 1).data(LAYOUT) for row in (0, 1)] == ["Main", "Oval"]
    assert editing.tracks_page.add_button.text() == "Add all to"
    add_to(editing, "default_loop")
    rows = editing.loops["default_loop"].rows()
    assert [event.track for event in rows] == [*before, "track01_1", "track02_1"]
    assert [event.mode for event in rows[-2:]] == ["gauntlet", "gauntlet"]
    assert editing.page is editing.tracks_page and types.currentData() == "gauntlet"  # to add more
    window.foot.save_button.click()
    assert len(saved_loop(save_dir)) == len(rows) and not window.dirty


def test_add_selected_layouts_of_a_race_type(window, editing):
    show_tracks(window, "gauntlet")
    page = editing.tracks_page
    page.table.selectAll()
    assert page.add_button.text() == "Add 2 to" and page.heading.text() == "2 tracks selected"
    editing.page.table.selectRow(1)
    assert page.add_button.text() == "Add to" and "Id: track02_1" in page.about.text()
    assert editing.page.table.isColumnHidden(4)
    add_to(editing, "default_loop")
    assert editing.loops["default_loop"].rows()[-1].track == "track02_1"
    editing.tree.setCurrentItem(editing.loop_items["default_loop"])
    assert not editing.page.table.isColumnHidden(4)
    show_tracks(window)
    assert cells(window, 0)[2] == "Banger Racing, Chase"
    assert not editing.page.table.isColumnHidden(2)


def test_track_map(window, save_dir, monkeypatch):
    shapes = {
        "Loop": TrackMap([(0, 0), (90, 0), (90, 90)], [[(0, 0), (5, 50), (90, 90)]]),
        "Arena": TrackMap([(0, 0), (90, 0), (90, 90)], is_arena=True),
        "Unreadable": None,
    }
    monkeypatch.setattr(tracks_page, "read_map", lambda folder, track: shapes[track.layout])
    tab = window.events
    tab.set_game_data(save_dir, [Track(n, "v", "Venue", n, "", "", "") for n in shapes], {}, {}, {})
    tab.load(window.config, save_dir)
    show_tracks(window)
    for index, shape in enumerate(shapes.values()):
        tab.page.table.selectRow(index)
        assert (tab.tracks_page.map.map is None) == (shape is None)
        tab.tracks_page.map.grab()  # draws it
    tab.page.table.selectRow(0)
    tab.tree.setCurrentItem(group(window, 0)[0])
    assert not shown(tab.tracks_page.map, tab)


def test_play_now_with_weather(window, processes, save_dir, monkeypatch):
    commands = []
    monkeypatch.setattr(control, "send", lambda folder, text: commands.append(text))
    monkeypatch.setattr(events_tab, "weathers", lambda folder, track: {"dry": "Bright Day"})
    events = window.events
    track = Track("track10_1", "track10", "Crash Canyon", "Waypoint Race", "", "", "")
    events.set_game_data(save_dir, [track], {}, {}, {})
    events.load(window.config, save_dir)
    show_tracks(window, "", 0)
    assert events.tracks_page.weather.isHidden()
    processes.append((5, [SERVER]))
    window.poll()
    events.tracks_page.weather.setCurrentIndex(1)
    events.tracks_page.play_button.click()
    wait_until(lambda: commands == ["level track10_1", "weather dry"])


def test_choose_layout(window, editing, save_dir):
    tracks = [
        Track(f"track01_{n}", "track01", "Venue 1", f"Layout {n}", "", "", "", ("bangerrace",))
        for n in (1, 2)
    ]
    editing.loops_page.editor.set_game_data(tracks, {}, DAMAGE)
    editing.page.table.selectRow(1)
    editing.page.table.selectRow(0)
    layouts = editing.loops_page.editor.track
    assert [layouts.itemText(index) for index in range(layouts.count())] == ["Layout 1", "Layout 2"]
    layouts.setCurrentIndex(1)
    assert editing.loops_page.loop().get(0, "track") == "track01_2"


def test_add_menu_lists_the_loop_in_use_first(window, editing):
    editing.tree.setCurrentItem(editing.loop_items["other"])  # only looked at
    show_tracks(window)
    editing.tracks_page.fill_add_menu()
    texts = [action.text() for action in editing.tracks_page.add_menu.actions()]
    assert texts == ["default_loop (in use)", "other"]


def test_nothing_is_selected_when_tracks_open(window, editing):
    loop = editing.loops_page.loop()
    for _ in range(10):
        loop.duplicate(0)
    editing.edited()
    editing.page.table.selectRow(12)
    editing.tree.setCurrentItem(editing.find("group Tracks"))
    assert editing.tracks_page.selected_tracks() == []
    assert editing.tracks_page.add_button.text() == "Add all to"


def test_play_now_needs_one_track_and_no_other_change(window, editing):
    show_tracks(window)
    button = editing.tracks_page.play_button
    assert not button.isEnabled()
    show_tracks(window, "", 0)
    assert button.isEnabled()
    window.commands.changing = True
    window.refresh()
    assert not button.isEnabled()


def test_the_number_of_layouts_and_the_add_button(window, editing):
    page = editing.tracks_page
    show_tracks(window)
    assert page.count.text() == "4 layouts" and shown(page.count, editing)
    assert page.add_button.isEnabled()
    show_tracks(window, "waypointrace")
    assert page.count.text() == "1 layout"
    window.runner.starting_since = 0.0
    window.refresh()
    assert not page.add_button.isEnabled()


def test_a_double_click_needs_a_track_and_an_event_loop(window, editing, save_dir, monkeypatch):
    opened = []
    page = editing.tracks_page
    monkeypatch.setattr(page.add_button, "showMenu", lambda: opened.append(1))
    show_tracks(window)
    page.open_add_menu()
    assert not opened
    page.table.selectRow(0)
    page.open_add_menu()
    assert opened == [1]
    page.add_button.setEnabled(False)
    page.open_add_menu()
    assert opened == [1]
