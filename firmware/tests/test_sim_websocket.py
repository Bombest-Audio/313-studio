import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sim.websocket import accept_key, handshake_response, origin_allowed, read_frame, text_frame  # noqa: E402


def masked(text, opcode=1):
    data = text.encode()
    key = b"\x01\x02\x03\x04"
    body = bytes(b ^ key[i % 4] for i, b in enumerate(data))
    n = len(data)
    head = bytes([0x80 | opcode, 0x80 | n]) if n < 126 else bytes([0x80 | opcode, 0x80 | 126]) + n.to_bytes(2, "big")
    return head + key + body


class WebSocketTests(unittest.TestCase):
    def test_accept_key_matches_the_rfc_example(self):
        self.assertEqual(accept_key("dGhlIHNhbXBsZSBub25jZQ=="), "s3pPLMBiTxaQ9kYGzzhZRbK+xOo=")

    def test_handshake_replies_only_to_websocket_requests(self):
        ok = handshake_response("GET / HTTP/1.1\r\nOrigin: http://localhost:5173\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n\r\n")
        self.assertIn(b"101 Switching Protocols", ok)
        self.assertIsNone(handshake_response("GET / HTTP/1.1\r\nHost: x\r\n\r\n"))

    def test_only_pages_from_this_computer_may_connect(self):
        self.assertTrue(origin_allowed("GET /\r\nOrigin: http://localhost:5173\r\n\r\n"))
        self.assertTrue(origin_allowed("GET /\r\nOrigin: http://127.0.0.1:4173\r\n\r\n"))
        for bad in ("GET /\r\n\r\n", "GET /\r\nOrigin: https://evil.example\r\n\r\n",
                    "GET /\r\nOrigin: http://localhost.evil.example\r\n\r\n"):
            self.assertFalse(origin_allowed(bad), bad)
        key = "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ=="
        self.assertIsNone(handshake_response("GET /\r\nOrigin: https://evil.example\r\n%s\r\n\r\n" % key))

    def test_reads_a_masked_browser_frame_and_leaves_the_rest(self):
        opcode, payload, rest = read_frame(masked("hello") + b"extra")
        self.assertEqual((opcode, payload, rest), (1, b"hello", b"extra"))

    def test_waits_for_the_whole_frame(self):
        whole = masked("hello world")
        self.assertIsNone(read_frame(whole[:5]))
        self.assertIsNone(read_frame(b""))

    def test_long_frames_use_the_two_byte_length(self):
        text = "x" * 300
        self.assertEqual(read_frame(masked(text))[1], text.encode())

    def test_server_frames_round_trip_for_short_and_long_text(self):
        for n in (5, 200, 70000):
            frame = text_frame("y" * n)
            self.assertEqual(frame[0], 0x81)
            self.assertTrue(frame.endswith(b"y" * 5))
            self.assertGreater(len(frame), n)


if __name__ == "__main__":
    unittest.main()
