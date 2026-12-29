import socket

from wf2_servergui.core import network


def test_port_in_use():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as other:
        other.bind(("", 0))
        port = other.getsockname()[1]
        assert network.port_in_use(port)
    assert not network.port_in_use(port)
    assert not network.port_in_use(99999)
