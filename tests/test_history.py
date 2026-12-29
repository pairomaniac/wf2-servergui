import json

import pytest

from wf2_servergui.core.events import EventLoop
from wf2_servergui.core.history import LIMIT, History
from wf2_servergui.core.privileges import PrivilegeFile
from wf2_servergui.core.server_config import ServerConfig


@pytest.fixture
def loop(tmp_path):
    path = tmp_path / "races.becl"
    path.write_text(json.dumps({"events": [{"bot count": n} for n in range(3)]}), "utf-8")
    return EventLoop(path)


def bots(loop):
    return [loop.get(row, "bots") for row in range(len(loop.items))]


def test_steps_go_back_one_by_one(loop):
    history = History()
    history.reset([loop])
    loop.set(1, "bots", 9)
    history.record([loop])
    history.record([loop])  # nothing new
    loop.remove(0)
    history.record([loop])
    assert len(history.steps) == 2
    (undone,) = history.undo()
    assert bots(loop) == [0, 9, 2] and undone.item == 0 and not undone.gone
    (undone,) = history.undo()
    assert undone.item == 1 and not loop.changed and not history.steps
    loop.set(0, "bots", 4)  # the items are still those of the file
    assert loop.data["events"][0]["bot count"] == 4


def test_typing_is_one_step(loop):
    history = History()
    history.reset([loop])
    for value in (1, 12):
        loop.set(0, "bots", value)
        history.record([loop], same_field=value == 12)
    assert len(history.steps) == 1
    history.undo()
    assert bots(loop) == [0, 1, 2]


def test_a_new_file_goes_away_and_an_opened_one_is_no_step(loop, tmp_path):
    history = History()
    history.reset([])
    history.record([loop])
    assert not history.steps
    new = EventLoop(tmp_path / "new.becl", {"events": []})
    new.append_default()
    loop.set(0, "bots", 7)
    history.record([loop, new])
    done = {each.path.name: each.gone for each in history.undo()}
    assert done == {"races.becl": False, "new.becl": True} and not loop.changed


def test_steps_end_when_a_file_is_saved_read_again_or_gone(loop, tmp_path):
    history = History()
    history.reset([loop])
    loop.set(0, "bots", 7)
    history.record([loop])
    loop.save(lambda: False)
    history.record([loop])
    assert not history.steps
    loop.set(0, "bots", 8)
    history.record([loop])
    assert len(history.steps) == 1
    again = EventLoop(loop.path)
    history.record([again])
    assert not history.steps
    again.set(0, "bots", 8)
    history.record([again])
    history.record([])
    assert not history.steps


def test_only_so_many_steps(loop):
    history = History()
    history.reset([loop])
    for value in range(1, LIMIT + 20):
        loop.set(0, "bots", value)
        history.record([loop])
    assert len(history.steps) == LIMIT


def test_the_parts_of_other_files_follow(save_dir):
    config, roles = ServerConfig(save_dir), PrivilegeFile(save_dir)
    history = History()
    history.reset([config, roles])
    config.game["countdown time"] = 1234
    roles.set_role(76561200000000001, "admin")
    history.record([config, roles])
    history.undo()
    assert not config.changed and not roles.changed
    config.game["countdown time"] = 4321
    assert config.changed
    before = len(roles.roles)
    roles.set_role(76561200000000002, "vip")
    assert len(roles.data["roles"]) == before + 1
