import json
from datetime import datetime

import pytest

from wf2_servergui.core import backups, events, files, reset
from wf2_servergui.core.files import KEEP, SaveRefused, back_up

LOOP = '{"events": [{}, {}]}'


def old(path, number, text="{}"):
    """A backup from day `number` of 2025."""
    stamp = datetime.strptime(f"2025 {number}", "%Y %j").strftime(files.STAMP)
    backup = path.parent / files.BACKUPS / f"{path.name}.{stamp}.bak"
    backup.parent.mkdir(exist_ok=True)
    backup.write_text(text, "utf-8")
    return backup


@pytest.mark.parametrize("move", [False, True])
def test_only_the_newest_of_each_file_stay(tmp_path, move):
    path = tmp_path / "a.becl"
    path.write_text(LOOP, "utf-8")
    mine = [old(path, day) for day in range(1, KEEP + 6)]
    others = [
        old(tmp_path / "b.a.becl", 1),
        old(tmp_path / "A.becl2", 1),
        tmp_path / files.BACKUPS / "a.becl.bak",  # made by hand
        tmp_path / files.BACKUPS / "a.becl.old.bak",
        tmp_path / files.BACKUPS / "a.becl.20250101.bak",
        tmp_path / files.BACKUPS / "a.becl.20250101-000000-000000.bak.txt",
    ]
    for other in others[2:]:
        other.write_text("mine", "utf-8")
    backup = back_up(path, move)
    assert backup.read_text("utf-8") == LOOP and path.exists() != move
    assert [each for each in mine if each.exists()] == mine[-(KEEP - 1) :]
    assert all(other.exists() for other in others)


def test_the_new_backup_stays_when_the_clock_was_wrong(tmp_path):
    path = tmp_path / "a.becl"
    path.write_text(LOOP, "utf-8")
    (tmp_path / files.BACKUPS).mkdir()
    for number in range(KEEP + 3):
        name = f"a.becl.2999{number:04}-000000-000000.bak"
        (tmp_path / files.BACKUPS / name).write_text("{}", "utf-8")
    assert back_up(path).exists()
    assert len(list(tmp_path.glob("backups/*.bak"))) == KEEP


def test_a_backup_that_cannot_be_deleted_stops_nothing(tmp_path, monkeypatch):
    path = tmp_path / "a.becl"
    path.write_text(LOOP, "utf-8")
    for day in range(1, KEEP + 3):
        old(path, day)

    def refuse(*_):
        raise PermissionError

    monkeypatch.setattr(type(path), "unlink", refuse)
    assert back_up(path).exists()


def test_old_ones_beside_the_files_move_to_the_folder(tmp_path):
    names = ["a.becl.20250101-000000-000000.bak", "b.becl.20250101-000000-000000.bak"]
    others = ["a.becl", "a.becl.bak", "server-2025-01-01.log"]
    for name in names + others:
        (tmp_path / name).write_text(name, "utf-8")
    (tmp_path / "backups").mkdir()
    (tmp_path / "backups" / names[1]).write_text("there already", "utf-8")
    for _ in range(2):
        backups.gather(tmp_path)
        assert (tmp_path / "backups" / names[0]).read_text("utf-8") == names[0]
        assert (tmp_path / "backups" / names[1]).read_text("utf-8") == "there already"
        left = {path.name for path in tmp_path.iterdir()}
        assert left == {"backups", names[1], *others}  # nothing is written over


def test_no_folder_without_backups(tmp_path):
    (tmp_path / "a.becl").write_text(LOOP, "utf-8")
    backups.gather(tmp_path)
    assert backups.find(tmp_path) == {} and len(list(tmp_path.iterdir())) == 1


def test_find(tmp_path):
    for name in ("b.becl", "a.becl"):
        for day in (1, 3, 2):
            old(tmp_path / name, day)
    (tmp_path / files.BACKUPS / "c.becl.bak").touch()
    (tmp_path / files.BACKUPS / "c.becl.99999999-000000-000000.bak").touch()  # not a date
    found = backups.find(tmp_path)
    assert list(found) == ["a.becl", "b.becl"]
    assert [each.replaced.day for each in found["a.becl"]] == [3, 2, 1]
    assert found["a.becl"][0].target == tmp_path / "a.becl"


@pytest.mark.parametrize(
    "text, shown",
    [
        (LOOP, "2 races"),
        ('{"cups": [{}]}', "1 cup"),
        ('{"roles": [{}], "bans": []}', "1 role, 0 bans"),
        ('{"net server config": [{"name": "Mine", "password": "dummy"}]}', "Server name: Mine"),
        ('{"net server config": []}', "Settings"),
        ("no", "Cannot be read"),
        ("[]", "Cannot be read"),
        ("\x07\0\0\0", "The server's own format"),
    ],
)
def test_contents(tmp_path, text, shown):
    path = tmp_path / "a.becl"
    old(path, 1, text)
    (backup,) = backups.find(tmp_path)["a.becl"]
    assert backups.contents(backup) == shown
    path.write_text(text, "utf-8")
    ending = "" if shown == "Cannot be read" else ", same as now"
    assert backups.contents(backup) == shown + ending


def test_restore(tmp_path):
    path = tmp_path / "a.becl"
    path.write_text("{}", "utf-8")
    for day in range(1, KEEP + 1):  # full: the backup of the file now pushes out the oldest
        old(path, day, json.dumps({"events": [{}] * day}))
    oldest = backups.find(tmp_path)["a.becl"][-1]
    with pytest.raises(SaveRefused):
        backups.restore(oldest, lambda: True)
    assert path.read_text("utf-8") == "{}"
    backups.restore(oldest, lambda: False)
    assert json.loads(path.read_text("utf-8")) == {"events": [{}]}
    left = backups.find(tmp_path)["a.becl"]
    assert len(left) == KEEP and left[0].path.read_text("utf-8") == "{}"


def test_restore_a_deleted_event_loop(tmp_path):
    (tmp_path / "a.becl").write_text(LOOP, "utf-8")
    events.delete_loop(tmp_path, "a")
    assert events.event_loops(tmp_path) == []
    backups.restore(backups.find(tmp_path)["a.becl"][0], lambda: False)
    assert (tmp_path / "a.becl").read_text("utf-8") == LOOP


def test_a_damaged_backup_is_not_put_back(tmp_path):
    path = tmp_path / "a.becl"
    path.write_text(LOOP, "utf-8")
    old(path, 1, "{")
    with pytest.raises(SaveRefused):
        backups.restore(backups.find(tmp_path)["a.becl"][0], lambda: False)
    assert path.read_text("utf-8") == LOOP and len(list(tmp_path.iterdir())) == 2


def test_no_half_backup_on_a_full_disk(tmp_path, monkeypatch):
    path = tmp_path / "a.scnf"
    path.write_text("{}", "utf-8")

    def copy(source, target):
        target.write_text("{", "utf-8")
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(files.shutil, "copy2", copy)
    with pytest.raises(OSError, match="No space"):
        files.back_up(path)
    assert not list((tmp_path / "backups").iterdir()) and path.read_text("utf-8") == "{}"


def test_no_reset_while_the_server_runs(tmp_path):
    path = tmp_path / "server_config.scnf"
    path.write_text("{}", "utf-8")
    with pytest.raises(SaveRefused, match="running"):
        reset.reset(tmp_path, lambda: True)
    assert path.exists()
    assert len(reset.reset(tmp_path, lambda: False)) == 1 and not path.exists()


def test_a_failed_reset_puts_the_files_back(tmp_path, monkeypatch):
    for name in ("server_config.scnf", "default_loop.becl", "server_cup_config.ccnl"):
        (tmp_path / name).write_text(name, "utf-8")

    def back_up(path, move):
        if path.suffix == ".ccnl":
            raise PermissionError("in use")
        return files.back_up(path, move)

    monkeypatch.setattr(reset, "back_up", back_up)
    with pytest.raises(PermissionError):
        reset.reset(tmp_path, lambda: False)
    assert all(path.read_text("utf-8") == path.name for path in reset.files(tmp_path))
    assert len(reset.files(tmp_path)) == 3 and not list(tmp_path.glob("backups/*"))


@pytest.mark.parametrize("path, inside", [
    ("a.becl", True), ("data/x/a.becl", True), ("", False), ("../a", False), ("a/../../b", False),
    ("/a", False), ("//host/a", False), (r"\\host\a", False), ("C:a", False), ("a:b", False),
    ("a\0b", False),
])
def test_a_path_from_a_file_stays_in_its_folder(path, inside):
    assert files.stays_inside(path) is inside
