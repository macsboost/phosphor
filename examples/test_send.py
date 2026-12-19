"""Run with python -m unittest discover -s examples."""
import asyncio
from contextlib import contextmanager
import json
from threading import Thread
import unittest
from unittest.mock import patch

from websockets.exceptions import ConnectionClosedError
from websockets.sync.server import serve

from bridge import phosphor
from send import ProtocolError, iee_text, transmit


@contextmanager
def bridge(events, bad=None):
    def handle(socket):
        events.append((socket.request.path, socket.request.headers.get("Origin")))
        hello = json.loads(socket.recv(timeout=3))
        events.append(hello)
        ready = {"ok": True, "v": 1, "baud": hello["baud"], "format": hello["format"]}
        if bad == "format":
            ready["format"] = "7E2"
        if bad == "auth":
            ready = {"error": "auth"}
        socket.send(json.dumps(ready))
        try:
            for data in socket:
                events.append(data)
                socket.send(json.dumps({"ack": 0 if bad == "ack" else len(data)}))
        except ConnectionClosedError:
            if not bad:
                raise

    with serve(handle, "127.0.0.1", 0, compression=None) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.socket.getsockname()[1]
        finally:
            server.shutdown()
            thread.join(timeout=3)


class Sender(unittest.TestCase):
    def test_text(self):
        self.assertEqual(iee_text(["A", "B"]), b"\x0e\x16" + b"A".ljust(20) + b"B".ljust(20))
        self.assertEqual(iee_text(["HELLO"]), b"\x0e\x16" + b"HELLO".ljust(40))
        for lines in ([], ["x" * 21], ["A\x1bB"], ["x", "y", "z"], ["x\n"], ["\x7f"]):
            with self.assertRaises(ValueError):
                iee_text(lines)

    def test_stream(self):
        events = []
        payload = bytes(range(256)) * 4 + b"!"
        with bridge(events) as port:
            transmit("127.0.0.1", "a" * 32, payload, 9600, "8E1", port=port)
        self.assertEqual(events[0], ("/", None))
        self.assertEqual(events[1], {"v": 1, "token": "a" * 32, "baud": 9600, "format": "8E1"})
        self.assertEqual([len(x) for x in events[2:]], [512, 512, 1])
        self.assertEqual(b"".join(events[2:]), payload)

    def test_fail_closed(self):
        for failure in ("format", "auth", "ack"):
            events = []
            with bridge(events, failure) as port, self.assertRaises(ProtocolError):
                transmit("127.0.0.1", "a" * 32, b"x" * 513, port=port)
            self.assertEqual(len(events), 3 if failure == "ack" else 2)


class Firmware(unittest.IsolatedAsyncioTestCase):
    async def test_loopback(self):
        class MockBoard:
            token = "a" * 32
            data = bytearray()

            def ip(self):
                return "127.0.0.1"

            def open_uart(self, baud, fmt):
                self.serial = (baud, fmt)

            async def write(self, data):
                self.data.extend(data)

            def close_uart(self):
                pass

        board = MockBoard()
        receiver = phosphor.Bridge(board)
        server = await asyncio.start_server(receiver.serve, board.ip(), 0)
        port = server.sockets[0].getsockname()[1]
        original = phosphor.handshake

        def handshake(fields, ip):
            # Host adaptation avoids binding privileged port 81 on the test machine.
            self.assertEqual(fields["host"], f"{ip}:{port}")
            fields["host"] = f"{ip}:81"
            return original(fields, ip)

        async with server:
            with patch.object(phosphor, "handshake", handshake):
                text = iee_text(["HELLO", "WORLD"])
                raw = bytes(range(256)) * 5
                await asyncio.to_thread(transmit, board.ip(), board.token, text, port=port)
                self.assertEqual(board.data, text)
                self.assertEqual(board.serial, (19200, "8N1"))
                await asyncio.to_thread(transmit, board.ip(), board.token, raw, 9600, "8E1", port=port)
                self.assertEqual(board.data, text + raw)
                self.assertEqual(board.serial, (9600, "8E1"))
                with self.assertRaises(ProtocolError):
                    await asyncio.to_thread(transmit, board.ip(), "b" * 32, raw, port=port)
                self.assertEqual(board.data, text + raw)


if __name__ == "__main__":
    unittest.main()
