import socket
import subprocess
import sys
import unittest


class NoNetworkTest(unittest.TestCase):
    """Unit tests must not reach the network. The guard is in tests/__init__.py."""

    def assert_blocked(self, call):
        with self.assertRaisesRegex(RuntimeError, "no network in unit tests"):
            call()

    def test_name_lookup_is_blocked(self):
        self.assert_blocked(lambda: socket.getaddrinfo("localhost", 80))

    def test_connecting_is_blocked(self):
        for name in ("connect", "connect_ex"):
            with self.subTest(name), socket.socket() as sock:
                self.assert_blocked(lambda: getattr(sock, name)(("127.0.0.1", 9)))

    def test_blocked_in_a_subprocess_too(self):
        child = subprocess.run(
            [sys.executable, "-c", "import socket; socket.getaddrinfo('localhost', 80)"],
            capture_output=True, text=True,
        )
        self.assertIn("no network in unit tests", child.stderr)
