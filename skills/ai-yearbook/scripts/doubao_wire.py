"""Loopback WebSocket transport adapted from the user-supplied desktop exporter."""
import base64
import hashlib
import os
import re
import socket
import struct
import urllib.parse


class WS:
    def __init__(self, url, port, timeout=30):
        u = urllib.parse.urlparse(url)
        if u.scheme != "ws" or u.hostname != "127.0.0.1" or u.port != port or u.query or not re.fullmatch(r"/devtools/page/[a-zA-Z0-9-]+", u.path):
            raise ConnectionError("unexpected_target")
        self.host = "127.0.0.1"
        self.port = u.port or 80
        path = u.path or "/"
        self.sock = socket.create_connection((self.host, self.port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            "GET %s HTTP/1.1\r\n"
            "Host: %s:%d\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            "Sec-WebSocket-Key: %s\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n" % (path, self.host, self.port, key)
        )
        self.sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            if len(buf) > 16384:
                raise ConnectionError("invalid_upgrade")
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("websocket 握手失败：连接被关闭")
            buf += chunk
        head, rest = buf.split(b"\r\n\r\n", 1)
        status_line = head.split(b"\r\n")[0]
        if b" 101 " not in status_line:
            raise ConnectionError("websocket 握手失败")
        expected = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest())
        if not any(line.lower().startswith(b"sec-websocket-accept:") and line.split(b":", 1)[1].strip() == expected
                   for line in head.splitlines()):
            raise ConnectionError("invalid_upgrade")
        self._buf = bytearray(rest)

    def _recv_exact(self, n):
        while len(self._buf) < n:
            chunk = self.sock.recv(max(65536, n - len(self._buf)))
            if not chunk:
                raise ConnectionError("websocket 连接已断开")
            self._buf += chunk
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out

    def _send_frame(self, opcode, payload):
        header = bytearray([0x80 | opcode])
        n = len(payload)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header += struct.pack(">H", n)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", n)
        mask = os.urandom(4)
        header += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def send(self, text):
        self._send_frame(0x1, text.encode("utf-8"))

    def recv(self, timeout=None):
        if timeout is not None:
            self.sock.settimeout(max(0.5, timeout))
        frags = []
        while True:
            b0, b1 = self._recv_exact(2)
            fin = b0 & 0x80
            op = b0 & 0x0F
            ln = b1 & 0x7F
            if ln == 126:
                ln = struct.unpack(">H", self._recv_exact(2))[0]
            elif ln == 127:
                ln = struct.unpack(">Q", self._recv_exact(8))[0]
            if ln > 64 * 1024 * 1024:
                raise ConnectionError("oversize")
            masked = b1 & 0x80
            mk = self._recv_exact(4) if masked else None
            payload = self._recv_exact(ln)
            if masked and mk:
                payload = bytes(b ^ mk[i % 4] for i, b in enumerate(payload))
            if op == 0x9:  # ping -> pong
                self._send_frame(0xA, payload)
                continue
            if op == 0xA:
                continue
            if op == 0x8:
                raise ConnectionError("websocket 被对端关闭")
            if op in (0x1, 0x2):
                frags = [payload]
            elif op == 0x0:
                frags.append(payload)
            if fin:
                return b"".join(frags).decode("utf-8")

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass
