"""Phosphor's LAN-only VFD bridge. Runs under ESP32 MicroPython 1.26.1."""
import asyncio
import binascii
import hashlib
import json
import os
import sys
try:
    from . import slots
except ImportError:
    import slots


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
        with open(slots.asset("index.html.gz"), "rb") as page:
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
    n = len(payload)
    if n <= 125:
        writer.write(bytes((128 | opcode, n)) + payload)
    else:
        writer.write(bytes((128 | opcode, 126, n >> 8, n & 255)))
        # Stream the editor state without creating a second full-size copy.
        for at in range(0, n, 1024):
            writer.write(payload[at:at + 1024])
            await writer.drain()
    await writer.drain()


async def ping(writer, session=None, button=None):
    while True:
        if button and button.enabled:
            for _ in range(150):
                await asyncio.sleep(.2)
                if button.pending:
                    button.pending = False
                    try:
                        await reply(writer, b'{"event":"wifi"}')
                    except OSError:
                        return
        else:
            await asyncio.sleep(30)
        if session and session.sending_header:
            continue  # A large binary reply is still draining in chunks.
        try:
            await reply(writer, b"", 9)
        except OSError:
            return


class Bridge:
    def __init__(self, board, player=None, clock=None, firmware=None):
        self.firmware = firmware
        self.board = board
        self.owner = None
        self.player = player
        self.clock = clock
        self.maintenance = False
        self.sending_header = False

    def set_time(self, msg):
        epoch = msg.get("epoch")
        if self.clock and type(epoch) is int and 1704067200 <= epoch < 4102444800:
            self.clock.set_time(epoch)

    async def storage(self, writer, kind, msg):
        player = self.player
        if kind == 2 and msg:
            count = player.append(msg)
            await reply(writer, ('{"received":%d}' % count).encode())
            return
        if kind != 1:
            raise ValueError("expected playlist command")
        req = json.loads(msg.decode())
        action = req.get("cmd") if isinstance(req, dict) else None
        if action == "load":
            data = player.header()
            if not data:
                raise ValueError("no playlist on this board")
            self.sending_header = True
            try:
                await reply(writer, data, 2)
            finally:
                self.sending_header = False
        elif action == "wifi" and player.status:
            if not player.size() or player.paused or player.error:
                raise ValueError("save a working playlist first")
            player.status.trigger()
            await reply(writer, b'{"showing":true}')
        elif action == "begin":
            await player.pause()
            player.begin(req.get("size"), req.get("crc32"))
            await reply(writer, b'{"ready":true}')
        elif action == "finish":
            size = player.finish()
            self.set_time(req)
            player.resume()
            await reply(writer, ('{"saved":%d}' % size).encode())
        elif action == "clear":
            await player.pause()
            player.abort()
            player.clear()
            player.resume()
            await reply(writer, b'{"cleared":true}')
        else:
            raise ValueError("unknown playlist command")

    async def release(self, reader, writer):
        """A paired browser chooses a version, never a URL or program bytes."""
        update = self.firmware
        current = slots.version()
        await reply(writer, json.dumps(dict(v=1, ok=True, mode="firmware", current=current,
                                            trial=slots.trial, size=self.player.size(strict=True))).encode())
        kind, msg = await asyncio.wait_for(read_frame(reader), 12)
        if kind == 8:
            await reply(writer, b"", 8)
            return
        if kind != 1 or slots.trial:
            raise ValueError("wait for a healthy boot before updating")
        req = json.loads(msg.decode())
        cmd = req.get("cmd")
        if cmd not in ("check", "install"):
            raise ValueError("unsupported firmware command")
        try:
            info = await asyncio.wait_for(update.check(), 85)
        except Exception:
            raise ValueError("cannot verify release, check Wi-Fi and internet")
        if cmd == "check":
            await reply(writer, json.dumps(info).encode())
            return
        if not info["available"] or info["latest"] != req.get("version"):
            raise ValueError("release changed, check for updates again")
        if self.player.error:
            raise ValueError("resolve saved show error before updating")

        async def progress():
            previous = -1
            while True:
                await asyncio.sleep(.4)
                rx = update.receiver
                if rx and previous != rx.count:
                    previous = rx.count
                    await reply(writer, ('{"event":"download","received":%d}' % previous).encode())

        await self.player.pause()
        task = asyncio.create_task(progress())
        try:
            try:
                slot = await asyncio.wait_for(update.stage(info["latest"]), 100)
            except ValueError:
                raise
            except Exception:
                raise ValueError("firmware download failed, previous version kept")
        finally:
            task.cancel()
        # The browser must acknowledge the verified image. Losing the
        # connection before this point leaves the boot selection unchanged.
        try:
            await reply(writer, json.dumps(dict(staged=info["latest"])).encode())
            kind, msg = await asyncio.wait_for(read_frame(reader), 15)
            if kind != 1 or json.loads(msg.decode()) != {"cmd": "apply", "version": info["latest"]}:
                raise ValueError("firmware installation canceled")
        except BaseException:
            import ota
            ota.discard()
            raise
        slots.arm(slot)
        try:
            await reply(writer, b'{"rebooting":true}')
        finally:
            await asyncio.sleep(.35)
            self.board.restart()

    async def serve(self, reader, writer):
        upgraded = False
        heartbeat = None
        storage = False
        button = live = None
        try:
            fields = await asyncio.wait_for(headers(reader), 5)
            writer.write(handshake(fields, self.board.ip()))
            await writer.drain()
            upgraded = True
            kind, msg = await asyncio.wait_for(read_frame(reader), 5)
            if kind != 1:
                raise ValueError("send a JSON hello")
            baud, fmt = login(msg, self.board.token)
            hello = json.loads(msg.decode())
            mode = hello.get("mode", "live")
            if (mode not in ("live", "playlist", "firmware") or
                    (mode != "live" and not self.player) or (mode == "firmware" and not self.firmware)):
                raise ValueError("unsupported session mode")
            if slots.trial and mode != "firmware":
                raise ValueError("new firmware is performing startup checks")
            if self.owner is not None or self.maintenance:
                raise ValueError("bridge busy")
            self.owner = writer
            storage = mode in ("playlist", "firmware")
            self.set_time(hello)
            if mode == "firmware":
                await self.release(reader, writer)
                return
            if storage:
                info = {"v": 1, "ok": True, "mode": mode, "free": self.player.capacity(),
                        "size": self.player.size(), "fault": self.player.error[:80]}
                if self.player.feeds:
                    info["feeds"] = self.player.feeds.info()
            else:
                if self.player:
                    await self.player.pause()
                    # Only negotiated browser sessions may interrupt a live
                    # UART stream. A raw VFD/IP client retains exclusive use.
                    status = self.player.status
                    live = hello.get("wifi")
                    if status:
                        status.pending = status.enabled = False
                        if isinstance(live, dict) and isinstance(live.get("output"), dict):
                            button = status
                            live["baud"], live["format"] = baud, fmt
                            status.enabled = live.get("prefs", {}).get("wifiButton") is True
                self.board.open_uart(baud, fmt)
                info = {"v": 1, "ok": True, "baud": baud, "format": fmt}
            await reply(writer, json.dumps(info).encode())
            heartbeat = asyncio.create_task(ping(writer, self, button))
            while True:
                kind, msg = await asyncio.wait_for(read_frame(reader), 120)
                if kind == 8:
                    await reply(writer, b"", 8)
                    return
                if kind == 9:
                    await reply(writer, msg, 10)
                elif kind == 10:
                    continue
                elif storage:
                    await self.storage(writer, kind, msg)
                elif kind == 1 and button and json.loads(msg.decode()).get("cmd") == "wifi":
                    # The browser has stopped submitting frames. All preceding
                    # writes have already drained. Require a fresh frame after.
                    await button.show(live)
                    await reply(writer, b'{"event":"resume"}')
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
                try:
                    if storage:
                        self.player.abort()
                    else:
                        if button:
                            button.enabled = button.pending = False
                        self.board.close_uart()
                finally:
                    if self.player:
                        self.player.resume()
                    self.owner = None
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
        except OSError as exc:
            # Only a missing key on a fresh install permits initialization.
            # Transient NVS failures must never overwrite existing credentials.
            if slots.trial or not exc.args or exc.args[0] not in (-0x1102, 0x1102):
                raise
            self.ssid, self.password, self.tx = "", "", 4
            self.token = binascii.hexlify(os.urandom(16)).decode()
            self.save()
        if self.ssid:
            try:
                self.connect()
            except OSError:
                # The USB setup console must survive a missing or invalid network.
                pass

    def restart(self):
        import machine
        machine.reset()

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
                        if isinstance(req, dict) and req.get("cmd") in ("reset", "setup"):
                            if slots.trial:
                                raise ValueError("wait for firmware startup checks")
                            if bridge.owner is not None:
                                raise ValueError("disconnect display before setup")
                            bridge.maintenance = True
                            try:
                                await bridge.player.pause()
                                if req["cmd"] == "reset":
                                    bridge.player.clear()
                                    board.command(req, False)
                                else:
                                    print(json.dumps(board.command(req, False)))
                            finally:
                                bridge.maintenance = False
                                bridge.player.resume()
                        else:
                            print(json.dumps(board.command(req, bridge.owner is not None)))
                    except ValueError as exc:
                        print(json.dumps({"error": str(exc)}))
                    except Exception:
                        print('{"error":"setup failed"}')
                    data = bytearray()
            elif len(data) < 512:
                data.extend(c)
        await asyncio.sleep_ms(10)


async def startup(board, saved):
    # Only a trial needs a network to boot. A confirmed show always starts
    # offline. The previous slot remains active until these checks pass.
    import ota
    if slots.trial:
        for second in range(60):
            await asyncio.sleep(1)
            if saved.error:
                break
            if second >= 4 and board.ip() and (not saved.size(strict=True) or (saved.checked and saved.active)):
                slots.confirm()
                break
        if slots.trial:
            board.restart()
            return
    try:
        ota.discard()
    except (OSError, ValueError):
        pass  # A stray file must not prevent the working release from running.


async def main():
    import player
    import ota
    import ticker
    import clockface
    import feeds
    import httpsfeed
    import status
    import gc
    if hasattr(gc, "threshold"):
        gc.threshold(8192)
    board = Board()
    transport = httpsfeed.Client(board)
    news = feeds.Feeds(board, transport.fetch)
    wifi = status.Status(board)
    saved = player.Player(board, news, wifi, reserve=ota.LIMIT + 16*4096)
    bridge = Bridge(board, saved, clockface, ota.Update(board, transport.fetch))
    playback = asyncio.create_task(saved.run())
    ntp = asyncio.create_task(clockface.sync_ntp(board))
    updates = asyncio.create_task(news.run())
    button = asyncio.create_task(wifi.monitor())
    site = await asyncio.start_server(webpage, "0.0.0.0", 80, backlog=2)
    endpoint = await asyncio.start_server(bridge.serve, "0.0.0.0", 81, backlog=2)
    await startup(board, saved)
    await console(board, bridge)


def run():
    asyncio.run(main())
