# Just enough WebSocket (RFC 6455) for the simulator to talk to a browser: text frames, ping and close. Standard library only.
import base64
import hashlib
import struct

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def accept_key(client_key):
    return base64.b64encode(hashlib.sha1((client_key + GUID).encode()).digest()).decode()


ALLOWED_ORIGINS = ("http://localhost:", "http://127.0.0.1:")


def origin_allowed(request_text):
    """Only pages served from this computer may connect. Other websites open in the browser are turned away."""
    for line in request_text.split("\r\n"):
        if line.lower().startswith("origin:"):
            return line.split(":", 1)[1].strip().startswith(ALLOWED_ORIGINS)
    return False


def handshake_response(request_text):
    """The reply to a browser's upgrade request, or None if it is not a WebSocket request or comes from elsewhere."""
    if not origin_allowed(request_text):
        return None
    for line in request_text.split("\r\n"):
        if line.lower().startswith("sec-websocket-key:"):
            key = line.split(":", 1)[1].strip()
            return ("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                    "Sec-WebSocket-Accept: %s\r\n\r\n" % accept_key(key)).encode()
    return None


def text_frame(text):
    """A server-to-browser text frame (servers do not mask)."""
    data = text.encode()
    n = len(data)
    head = b"\x81" + (bytes([n]) if n < 126 else b"\x7e" + struct.pack(">H", n) if n < 65536 else b"\x7f" + struct.pack(">Q", n))
    return head + data


def read_frame(buffer):
    """Take one frame off the front of buffer (bytes). Returns (opcode, payload, rest) or None if not all there yet."""
    if len(buffer) < 2:
        return None
    opcode = buffer[0] & 0x0F
    masked = buffer[1] & 0x80
    n = buffer[1] & 0x7F
    pos = 2
    if n == 126:
        if len(buffer) < 4:
            return None
        n, pos = struct.unpack(">H", buffer[2:4])[0], 4
    elif n == 127:
        if len(buffer) < 10:
            return None
        n, pos = struct.unpack(">Q", buffer[2:10])[0], 10
    mask = b""
    if masked:
        mask, pos = buffer[pos:pos + 4], pos + 4
        if len(mask) < 4:
            return None
    if len(buffer) < pos + n:
        return None
    payload = buffer[pos:pos + n]
    if masked:
        payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    return opcode, payload, buffer[pos + n:]
