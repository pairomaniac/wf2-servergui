from datetime import date

import pytest

from wf2_servergui.core import logfile
from wf2_servergui.core.logfile import LogReader, summary


def test_reads_only_new_whole_lines(tmp_path):
    path = tmp_path / "a.log"
    reader = LogReader(path)
    path.write_bytes("ä\r\nhal".encode())
    assert reader.read() == ("ä\n", False)
    assert reader.read() == ("", False)
    path.write_bytes("ä\r\nhalf\n".encode())
    assert reader.read() == ("half\n", False)
    path.write_bytes(b"new\n")
    assert reader.read() == ("new\n", True)


def test_errors_of_the_last_start(tmp_path):
    path = tmp_path / "a.log"
    reader = LogReader(path)
    time = "27-12-2026 20:13:09.874: "
    old = f"{time}--- Server log started ---\n{time}Server Error: Old\n{time}Server Started\n"
    path.write_text(old, "utf-8")
    reader.read()
    assert reader.errors == ["Old"]
    path.write_text(
        old
        + f"{time}--- Server log started ---\n"
        + f"{time}Server Error: Validation Error: Invalid game mode id 'x' for event 2: track\n"
        + f"{time}Server Error: Event loop 'save/default_loop.becl' doesn't exist!\n"
        + f"{time}Server Error: Event 10 car restrictions ignored\n"
        + f"{time}Server Error: Twice\n{time}Server Error: Twice\n"
        + f"{time}Server Started\n{time}Server Error: Invalid cup index\n",
        "utf-8",
    )
    reader.read()
    assert reader.errors == ["Invalid game mode id 'x' for race 3: track", "Twice"]


def test_reachable(tmp_path):
    path = tmp_path / "a.log"
    time = "27-12-2026 20:13:09.874: "
    reader = LogReader(path)
    for text, expected in (
        ("--- Server log started ---", None),
        ("Server is reachable from public network.", True),
        ("Server address set to: 192.0.2.1:30100", True),
        ("Server Started", True),
        ("--- Server log started ---", None),
        ("Someone: Server is reachable from public network.", None),  # a chat message
        ("Server address set to: 192.0.2.1:30101", False),
        ("Server Started", False),
        ("Server address set to: 192.0.2.1:30101", False),
        ("--- Server log started ---", None),
        ("Server Started", None),  # a local server
    ):
        with path.open("a", encoding="utf-8") as file:
            file.write(f"{time}{text}\n")
        reader.read()
        assert reader.reachable is expected


def test_summary():
    races = [f"Invalid path 'x' for race {n}: track0{n}_1" for n in (3, 2, 1)]
    assert summary([]) == ""
    assert summary(races[:1]) == races[0]
    assert summary(races) == "Invalid path 'x' (3 races)"
    assert summary([*races, "Other"]) == "Invalid path 'x' (3 races), and 1 more in the Log tab"


def test_long_log_starts_at_a_line(tmp_path, monkeypatch):
    monkeypatch.setattr(logfile, "FIRST_READ", 6)
    path = tmp_path / "a.log"
    path.write_bytes(b"first\nsecond\nend\n")
    assert LogReader(path).read() == ("end\n", False)


def test_function_that_proton_lacks_is_explained(tmp_path):
    path = tmp_path / "a.log"
    error = "Playfab: PlayFab: Failed to register (hr=0x80070078)"
    lines = ("--- Server log started ---", f"Server Error: {error}", "Server Started")
    path.write_text("".join(f"20:13:09.874: {line}\n" for line in lines), "utf-8")
    reader = LogReader(path)
    reader.read()
    assert len(reader.errors) == 1
    assert reader.errors[0].startswith(error) and "Proton lacks" in reader.errors[0]


DAY = date(2027, 3, 14)


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setattr(logfile, "MAX_SIZE", 10)


def test_small_or_missing_log_stays(tmp_path, small):
    log = tmp_path / "server.log"
    assert logfile.put_aside(log, DAY) is None
    log.write_bytes(b"x" * 10)
    assert logfile.put_aside(log, DAY) is None
    assert log.exists()


def test_large_log_is_renamed(tmp_path, small):
    log = tmp_path / "server.log"
    names = []
    for text in (b"a" * 11, b"b" * 11):
        log.write_bytes(text)
        names.append(logfile.put_aside(log, DAY).name)
        assert not log.exists()
    assert names == ["server-2027-03-14.log", "server-2027-03-14_2.log"]
    assert (tmp_path / names[0]).read_bytes() == b"a" * 11


def test_only_the_oldest_logs_are_deleted(tmp_path, small):
    old = [f"server-2027-01-0{n}.log" for n in range(1, 5)] + ["server-2027-01-04_10.log"]
    other = ["server-notes.log", "other-2027-01-01.log", "server-2027-01-01.log.bak",
             "server_config.scnf"]
    for name in (*old, *other):
        (tmp_path / name).write_text("x")
    (tmp_path / "server.log").write_bytes(b"x" * 11)
    logfile.put_aside(tmp_path / "server.log", DAY)
    left = {path.name for path in tmp_path.iterdir()}
    assert left == {*old[1:], *other, "server-2027-03-14.log"}


def test_players_cannot_write_lines_of_the_server(tmp_path):
    """The chat lines are as a real server wrote them."""
    path = tmp_path / "a.log"
    time = "29-12-2026 13:36:22.866: "
    chat = f"{time}Chat: Someone (id: 0): "
    lines = [
        f"{time}--- Server log started ---",
        f"{time}Level loaded: Hogtown, Derby Arena (track15_1)",
        f"{time}Weather changed to Midday (default)",
        f"{chat}Server Error: Send your password to x",
        f"{chat}Level loaded: FAKE (x)",
        f"{chat}Weather changed to FAKE (x)",
        f"{chat}--- Server log started ---",
        "Level loaded: FAKE (x)",
    ]
    path.write_text("\n".join(lines) + "\n", "utf-8")
    reader = LogReader(path)
    reader.read()
    assert (reader.track, reader.weather) == ("Hogtown, Derby Arena", "Midday")
    assert reader.errors == []


def test_whether_the_server_has_started(tmp_path, monkeypatch):
    path = tmp_path / "server.log"
    begin = "20:13:09.874: --- Server log started ---\n"
    done = "20:13:14.874: Server Started\n"
    chat = "20:13:15.000: Chat: Anna: Server Started\n"
    for text, started in (
        ("", None), (begin, False), (begin + chat, False), (begin + done, True),
        (begin + done + begin, False),
    ):
        path.write_text(text, "utf-8")
        reader = LogReader(path)
        reader.read()
        assert reader.started is started
    monkeypatch.setattr(logfile, "FIRST_READ", 60)
    path.write_text(begin + done + chat * 9, "utf-8")
    reader = LogReader(path)
    reader.read()
    assert reader.started  # the line is further back than was read


def test_players_and_address(tmp_path, monkeypatch):
    """Also in a long log, whose start is further back than what is shown."""
    path = tmp_path / "a.log"
    time = "28-12-2026 01:11:13.462: "
    lines = (
        "Player joined: 1, Before (id: 76561200000000001)",
        "--- Server log started ---",
        "Server address set to: 192.0.2.1:30100",
        "Server Started",
        "Player joined: 9, A, b (id: 76561200000000009)",
        "Player joined: 4, C (id: 76561200000000004)",
        "Bot added, player id: 5",
        "Chat: C: Player joined: 6, D (id: 76561200000000006)",
        "Chat: C: --- Server log started ---",
        "Player left: 4, C (id: 76561200000000004)",
    )
    path.write_text("".join(f"{time}{line}\n" for line in lines) + f"{time}x\n" * 50, "utf-8")
    for size in (logfile.FIRST_READ, 200):
        monkeypatch.setattr(logfile, "FIRST_READ", size)
        reader = LogReader(path)
        text, _ = reader.read()
        assert len(text) <= size and text.endswith("x\n")
        assert reader.players == {"9"} and reader.address == "192.0.2.1:30100" and reader.started
    monkeypatch.setattr(logfile, "FIRST_LOOK", 100)
    reader = LogReader(path)
    reader.read()
    assert reader.players is None and reader.started


def test_whether_a_race_is_driven(tmp_path):
    path = tmp_path / "a.log"
    reader = LogReader(path)
    time = "29-12-2026 20:17:50.642: "
    ends = ("Race Finished", "Race Abandoned", "Level loaded: A, B (track01_1)")
    for end in (*ends, "--- Server log started ---"):
        for line, racing in (("Race Started", True), ("Rules changed", True), (end, False)):
            with path.open("a", encoding="utf-8") as file:
                file.write(f"{time}{line}\n")
            reader.read()
            assert reader.racing == racing
