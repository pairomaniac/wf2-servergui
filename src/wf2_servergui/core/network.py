"""This computer's addresses, and its ports."""

import errno
import socket
from http.client import HTTPException
from ipaddress import IPv4Address
from urllib.request import urlopen

ASKED = "checkip.amazonaws.com"  # answers with the address that the question came from


def local_address() -> str:
    """The one that the way to the internet starts from. Empty if there is none.

    Nothing is sent: a UDP socket only picks its route. The address is one reserved for examples.
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as found:
            found.connect(("192.0.2.1", 9))
            address = found.getsockname()[0]
    except OSError:
        return ""
    return "" if address.startswith(("127.", "0.")) else address


def public_address() -> str:
    """The one that others on the internet see. Empty if the service does not answer."""
    try:
        with urlopen(f"https://{ASKED}", timeout=10) as answer:
            return str(IPv4Address(answer.read(64).decode("ascii").strip()))
    except (OSError, HTTPException, ValueError):
        return ""


def port_in_use(port: int) -> bool:
    """Whether a program on this computer has the UDP port. The server cannot start then."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("", port))
    except OSError as error:
        return error.errno == errno.EADDRINUSE
    except OverflowError:  # not a port at all
        return False
    return False
