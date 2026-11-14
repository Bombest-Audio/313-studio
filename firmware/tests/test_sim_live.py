# Talks to a running pretend box over a real WebSocket, the way the app does. Start it first:
#   python3 firmware/sim/serve.py
# If nothing is listening, these tests are skipped.
import base64
import json
import os
import socket
import struct
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sim.websocket import read_frame

HOST, PORT = "127.0.0.1", 8313
LINE_START = "@313 "


def masked_text_frame(text):
    data = text.encode()
    mask = os.urandom(4)
    body = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
    head = bytes([0x81]) + (bytes([0x80 | len(data)]) if len(data) < 126 else bytes([0x80 | 126]) + struct.pack(">H", len(data)))
    return head + mask + body


class LiveClient:
    def __init__(self, origin="http://localhost:5173"):
        self.sock = socket.create_connection((HOST, PORT), timeout=2)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall(("GET / HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           "Origin: %s\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % (origin, key)).encode())
        self.buffer = b""
        self.text = ""
        self.reply_head = self._read_head()

    def _read_head(self):
        while b"\r\n\r\n" not in self.buffer:
            chunk = self.sock.recv(4096)
            if not chunk:
                break
            self.buffer += chunk
        head, _, self.buffer = self.buffer.partition(b"\r\n\r\n")
        return head.decode(errors="replace")

    def send(self, text):
        self.sock.sendall(masked_text_frame(text))

    def messages(self, seconds=0.5):
        """Everything the box printed in the next few seconds, with live-link lines parsed."""
        end = time.time() + seconds
        while time.time() < end:
            try:
                self.buffer += self.sock.recv(65536)
            except socket.timeout:
                break
            frame = read_frame(self.buffer)
            while frame:
                opcode, payload, self.buffer = frame
                if opcode == 1:
                    self.text += payload.decode(errors="replace")
                frame = read_frame(self.buffer)
        return [json.loads(line[len(LINE_START):]) for line in self.text.splitlines() if line.startswith(LINE_START)]

    def close(self):
        self.sock.close()


def server_is_up():
    try:
        socket.create_connection((HOST, PORT), timeout=0.5).close()
        return True
    except OSError:
        return False


@unittest.skipUnless(server_is_up(), "pretend box is not running (python3 firmware/sim/serve.py)")
class LiveSimTests(unittest.TestCase):
    def setUp(self):
        self.client = LiveClient()
        self.addCleanup(self.client.close)

    def test_a_local_page_gets_in_and_the_box_says_hello(self):
        self.assertIn("101", self.client.reply_head)
        hello = [m for m in self.client.messages(1.0) if "hello" in m]
        self.assertTrue(hello)
        self.assertIn("kick", hello[0]["hello"]["sounds"])

    def test_a_page_from_another_site_is_turned_away(self):
        other = LiveClient(origin="https://evil.example")
        self.addCleanup(other.close)
        self.assertNotIn("101", other.reply_head)

    def test_a_setting_is_acknowledged(self):
        self.client.messages(0.5)
        self.client.send('@313 {"set":"beat.tempo","v":140}\n')
        acks = [m for m in self.client.messages(0.5) if "ack" in m]
        self.assertEqual(acks[0], {"ack": "beat.tempo", "ok": True, "error": None})

    def test_a_bad_setting_is_refused_with_a_reason(self):
        self.client.messages(0.5)
        self.client.send('@313 {"set":"sounds.nope.pitch","v":100}\n')
        acks = [m for m in self.client.messages(0.5) if "ack" in m]
        self.assertFalse(acks[0]["ok"])
        self.assertTrue(acks[0]["error"])

    def test_the_beat_plays_and_reports_steps(self):
        self.client.messages(0.5)
        self.client.send('@313 {"cmd":"watch","on":true}\n')
        self.client.send('@313 {"cmd":"beat","action":"play"}\n')
        steps = [m for m in self.client.messages(1.5) if "step" in m]
        self.assertTrue(steps)
        self.client.send('@313 {"cmd":"beat","action":"stop"}\n')


if __name__ == "__main__":
    unittest.main()
