from wf2_servergui.core import logfile
from wf2_servergui.core.logfile import LogReader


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


def test_long_log_starts_at_a_line(tmp_path, monkeypatch):
    monkeypatch.setattr(logfile, "FIRST_READ", 6)
    path = tmp_path / "a.log"
    path.write_bytes(b"first\nsecond\nend\n")
    assert LogReader(path).read() == ("end\n", False)
