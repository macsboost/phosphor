"""Phosphor's LAN-only VFD bridge. Runs under ESP32 MicroPython 1.26.1."""
import asyncio
import binascii
import hashlib
import json
import os
import sys


def login(payload, token):
    req = json.loads(payload.decode())
    if not isinstance(req, dict) or req.get("v") != 1 or req.get("token") != token:
        raise ValueError("pairing failed")
    baud, fmt = req.get("baud"), req.get("format")
    if type(baud) is not int or not 300 <= baud <= 230400:
        raise ValueError("invalid baud")
    if (not isinstance(fmt, str) or len(fmt) != 3 or fmt[0] not in "78"
            or fmt[1] not in "NEO" or fmt[2] not in "12"):
        raise ValueError("invalid format")
    return baud, fmt


def setup_values(msg, chip):
    ssid, password, tx = msg.get("ssid"), msg.get("password"), msg.get("tx", 4)
    if not isinstance(ssid, str) or not 1 <= len(ssid.encode()) <= 32 or "\x00" in ssid:
        raise ValueError("SSID needs 1-32 bytes")
    if not isinstance(password, str) or not 8 <= len(password.encode()) <= 63 or "\x00" in password:
        raise ValueError("Wi-Fi password needs 8-63 bytes")
    if type(tx) is not int or not (tx in (0, 1, 3, 4, 5, 6, 7, 10) if chip == "ESP32-C3"
                                   else 1 <= tx <= 18 or tx in (21, 38, 39, 40, 41, 42, 47)):
        raise ValueError("unsupported TX pin")
    return ssid, password, tx


async def headers(reader):
    # Limit both the number of fields and total bytes, including unterminated lines.
    buf = bytearray()
    while len(buf) < 2048:
        chunk = await reader.read(128)
        if not chunk:
            raise ValueError("incomplete request")
        buf.extend(chunk)
        end = buf.find(b"\r\n\r\n")
        if end >= 0:
            break
    else:
        raise ValueError("oversize request")
    lines = bytes(buf[:end]).decode().split("\r\n")
    if len(lines) > 36 or lines[0] != "GET / HTTP/1.1":
        raise ValueError("use /")
    fields = {}
    for line in lines[1:]:
        key, val = line.split(":", 1)
        key = key.strip().lower()
        if key in ("origin", "host") and key in fields:
            raise ValueError("repeated header")
        fields[key] = val.strip()
    return fields


async def webpage(reader, writer):
    try:
        await asyncio.wait_for(headers(reader), 5)
        with open("index.html.gz", "rb") as page:
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\n"
                         b"Content-Encoding: gzip\r\nConnection: close\r\nCache-Control: no-store\r\n"
                         b"X-Frame-Options: DENY\r\nReferrer-Policy: no-referrer\r\n\r\n")
            while True:
                chunk = page.read(1024)
                if not chunk:
                    break
                writer.write(chunk)
                await asyncio.wait_for(writer.drain(), 5)
    except ValueError:
        writer.write(b"HTTP/1.1 404 Not Found\r\nConnection: close\r\n\r\n")
        await writer.drain()
    except Exception:
        pass
    finally:
        writer.close()
        await writer.wait_closed()


def handshake(fields, ip):
    if (not ip or fields.get("host") != ip + ":81"
            or fields.get("origin", "http://" + ip) != "http://" + ip
            or fields.get("upgrade", "").lower() != "websocket"
            or "upgrade" not in fields.get("connection", "").lower()
            or fields.get("sec-websocket-version") != "13"):
        raise ValueError("invalid host, origin or upgrade")
    key = fields.get("sec-websocket-key", "")
    if len(key) != 24 or len(binascii.a2b_base64(key)) != 16:
        raise ValueError("invalid WebSocket key")
    # Standard RFC 6455 upgrade, with no extension negotiation.
    tag = hashlib.sha1(key.encode() + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest()
    return (b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
            b"Connection: Upgrade\r\nSec-WebSocket-Accept: "
            + binascii.b2a_base64(tag).strip() + b"\r\n\r\n")


async def read_frame(reader):
    head, size = await reader.readexactly(2)
    if head not in (129, 130, 136, 137, 138) or not size & 128:
        raise ValueError("expected an unfragmented masked frame")
    size &= 127
    if size == 127 or (head >= 136 and size > 125):
        raise ValueError("oversize frame")
    if size == 126:
        hi, lo = await reader.readexactly(2)
        size = hi * 256 + lo
        if not 126 <= size <= 512:
            raise ValueError("invalid frame length")
    mask = await reader.readexactly(4)
    data = bytearray(await reader.readexactly(size))
    for i in range(size):
        data[i] ^= mask[i & 3]
    return head & 15, bytes(data)


async def reply(writer, payload, opcode=1):
    # Server control frames and all bridge replies fit in a short frame.
    writer.write(bytes((128 | opcode, len(payload))) + payload)
    await writer.drain()


async def ping(writer):
    while True:
        await asyncio.sleep(30)
        try:
            await reply(writer, b"", 9)
        except OSError:
            return


class Bridge:
    def __init__(self, board):
        self.board = board
        self.owner = None

    async def serve(self, reader, writer):
        upgraded = False
        heartbeat = None
        try:
            fields = await asyncio.wait_for(headers(reader), 5)
            writer.write(handshake(fields, self.board.ip()))
            await writer.drain()
            upgraded = True
            kind, msg = await asyncio.wait_for(read_frame(reader), 5)
            if kind != 1:
                raise ValueError("send a JSON hello")
            baud, fmt = login(msg, self.board.token)
            if self.owner is not None:
                raise ValueError("bridge busy")
            self.owner = writer
            self.board.open_uart(baud, fmt)
            await reply(writer, json.dumps({"v": 1, "ok": True, "baud": baud, "format": fmt}).encode())
            heartbeat = asyncio.create_task(ping(writer))
            while True:
                kind, msg = await asyncio.wait_for(read_frame(reader), 120)
                if kind == 8:
                    await reply(writer, b"", 8)
                    return
                if kind == 9:
                    await reply(writer, msg, 10)
                elif kind == 10:
                    continue
                elif kind == 2 and msg:
                    await self.board.write(msg)
                    await reply(writer, ('{"ack":%d}' % len(msg)).encode())
                else:
                    raise ValueError("send 1-512 bytes in binary")
        except Exception as exc:
            try:
                if upgraded:
                    error = str(exc) if isinstance(exc, ValueError) else "connection or UART error"
                    if len(error.encode()) > 64:
                        error = "invalid request"
                    await reply(writer, json.dumps({"error": error}).encode())
                    await reply(writer, b"", 8)
                else:
                    writer.write(b"HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n")
                    await writer.drain()
            except Exception:
                pass
        finally:
            if heartbeat:
                heartbeat.cancel()
            if self.owner is writer:
                self.owner = None
                self.board.close_uart()
            writer.close()
            await writer.wait_closed()


class Board:
    def __init__(self):
        import esp32
        import network
        self.chip = "ESP32-C3" if "ESP32C3" in os.uname().machine else "ESP32-S3"
        self.wlan = network.WLAN(network.STA_IF)
        self.wlan.active(True)
        self.uart = None
        self.nvs = esp32.NVS("phosphor")
        try:
            blob = bytearray(1024)
            size = self.nvs.get_blob("settings", blob)
            self.ssid, self.password, self.tx, self.token = json.loads(blob[:size].decode())
        except (OSError, ValueError):
            self.ssid, self.password, self.tx = "", "", 4
            self.token = binascii.hexlify(os.urandom(16)).decode()
            self.save()
        if self.ssid:
            try:
                self.connect()
            except OSError:
                # The USB setup console must survive a missing or invalid network.
                pass

    def save(self):
        data = json.dumps([self.ssid, self.password, self.tx, self.token])
        self.nvs.set_blob("settings", data.encode())
        self.nvs.commit()

    def connect(self):
        if self.wlan.isconnected() or self.wlan.status() != 0:
            self.wlan.disconnect()
        self.wlan.connect(self.ssid, self.password)

    def ip(self):
        return self.wlan.ifconfig()[0] if self.wlan.isconnected() else ""

    def open_uart(self, baud, fmt):
        from machine import UART
        # UART1 needs a spare RX input. Do not leave it on the C3 boot pin.
        self.uart = UART(1, baudrate=baud, bits=int(fmt[0]), parity={"N": None, "E": 0, "O": 1}[fmt[1]],
                         stop=int(fmt[2]), tx=self.tx, rx=5 if self.tx == 4 else 4, txbuf=1024)

    def close_uart(self):
        if self.uart:
            self.uart.deinit()
            self.uart = None

    async def write(self, data):
        if self.uart.write(data) != len(data):
            raise OSError("short write")
        while not self.uart.txdone():
            await asyncio.sleep_ms(1)

    def command(self, msg, active):
        if not isinstance(msg, dict):
            raise ValueError("invalid command")
        cmd = msg.get("cmd")
        if cmd == "setup":
            if active:
                raise ValueError("disconnect display before setup")
            self.ssid, self.password, self.tx = setup_values(msg, self.chip)
            self.save()
            self.connect()
        elif cmd == "reset":
            import machine
            import time
            self.nvs.erase_key("settings")
            self.nvs.commit()
            print('{"ok":true}')
            time.sleep_ms(250)
            machine.reset()
        elif cmd != "status":
            raise ValueError("unknown command")
        return {"bridge": "Phosphor", "v": 1, "chip": self.chip, "tx": self.tx,
                "ssid": self.ssid, "token": self.token, "ip": "" if cmd == "setup" else self.ip()}


async def console(board, bridge):
    import select
    poll = select.poll()
    poll.register(sys.stdin, select.POLLIN)
    data = bytearray()
    while True:
        while poll.poll(0):
            c = sys.stdin.buffer.read(1)
            if c in (b"\r", b"\n"):
                if data:
                    try:
                        req = json.loads(data.decode())
                        print(json.dumps(board.command(req, bridge.owner is not None)))
                    except ValueError as exc:
                        print(json.dumps({"error": str(exc)}))
                    except Exception:
                        print('{"error":"setup failed"}')
                    data = bytearray()
            elif len(data) < 512:
                data.extend(c)
        await asyncio.sleep_ms(10)


async def main():
    board = Board()
    bridge = Bridge(board)
    site = await asyncio.start_server(webpage, "0.0.0.0", 80, backlog=2)
    endpoint = await asyncio.start_server(bridge.serve, "0.0.0.0", 81, backlog=2)
    await console(board, bridge)


def run():
    asyncio.run(main())
