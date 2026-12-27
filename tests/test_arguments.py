import pytest

from wf2_servergui.core.platform import linux, windows
from wf2_servergui.core.settings import parse_extra_arguments


def test_allowed():
    text = '--server-address=1.2.3.4 --title "a b"'
    assert parse_extra_arguments(text) == ["--server-address=1.2.3.4", "--title", "a b"]


@pytest.mark.parametrize("text", ["--server", "--Local-Server", "--save-dir=/x", '"--server"', '"'])
def test_rejected(text):
    with pytest.raises(ValueError):
        parse_extra_arguments(text)


def test_windows_keeps_backslashes():
    text = r'--a="C:\My games\x" --b=D:\y #c'
    assert windows.split_arguments(text) == [r"--a=C:\My games\x", r"--b=D:\y", "#c"]


def test_linux_quotes():
    assert linux.split_arguments("--a='x y' z") == ["--a=x y", "z"]
