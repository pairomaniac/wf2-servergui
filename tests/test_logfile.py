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
        + f"{time}Server Error: Twice\n{time}Server Error: Twice\n"
        + f"{time}Server Started\n{time}Server Error: Invalid cup index\n",
        "utf-8",
    )
    reader.read()
    assert reader.errors == ["Invalid game mode id 'x' for race 3: track", "Twice"]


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
    path.write_text(f"--- Server log started ---\nServer Error: {error}\nServer Started\n", "utf-8")
    reader = LogReader(path)
    reader.read()
    assert len(reader.errors) == 1
    assert reader.errors[0].startswith(error) and "Proton lacks" in reader.errors[0]
