"""Block the network. Python imports this at startup when its folder is on PYTHONPATH."""

import socket


def _blocked(*args, **kwargs):
    raise RuntimeError("no network in unit tests: use a saved fixture")


socket.getaddrinfo = _blocked
socket.socket.connect = _blocked
socket.socket.connect_ex = _blocked
