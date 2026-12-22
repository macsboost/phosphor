"""Power-up playback and fail-safe PFP1 uploads for MicroPython on LittleFS."""
import asyncio
import binascii
import gc
import json
import os
import struct
import time

try:
    from . import clockface
except ImportError:
    import clockface

try:
    from time import ticks_ms, ticks_add, ticks_diff
    from asyncio import sleep_ms
except ImportError:  # Test on CPython using the same player and file format.
    ticks_ms = lambda: int(time.monotonic() * 1000)
    ticks_add = lambda t, delta: t + delta
    ticks_diff = lambda a, b: a - b
    sleep_ms = lambda delay: asyncio.sleep(delay / 1000)

FILE = "show.pfp"
PART = "show.part"
FEED = 65533
MARK = 65534
CLOCK = 65535
HEADER_MAX = 32768
STARTUP_MS = 900


def _remove(path):
    try:
        os.remove(path)
    except OSError as e:
        if e.args[0] != 2:  # ENOENT
            raise


def _exact(f, count):
    data = f.read(count)
    if len(data) != count:
        raise ValueError("truncated playlist")
    return data


def _length(prefix):
    if prefix[:4] != b"PFP1":
        raise ValueError("invalid playlist signature")
    size = struct.unpack("<I", prefix[4:])[0]
    if not 2 <= size <= HEADER_MAX:
        raise ValueError("invalid metadata size")
    return size


def _header(f):
    return _exact(f, _length(_exact(f, 8)))


def _valid_scene(scene):
    # Keep 72..127 reserved for native scenes. Text board (57) is live-only.
    return type(scene) is int and (0 <= scene <= 71 and scene != 57 or 128 <= scene <= 255)


def _metadata(raw, markers=()):
    config = json.loads(raw)
    if not isinstance(config, dict) or config.get("v") != 1:
        raise ValueError("unsupported playlist")
    rate, fmt = config.get("baud"), config.get("format")
    if type(rate) is not int or not 300 <= rate <= 230400:
        raise ValueError("invalid playlist baud")
    if (not isinstance(fmt, str) or len(fmt) != 3 or fmt[0] not in "78"
            or fmt[1] not in "NEO" or fmt[2] not in "12"):
        raise ValueError("invalid playlist format")
    for key in ("prefs", "output", "settings"):
        if not isinstance(config.get(key), dict):
            raise ValueError("invalid playlist settings")
    queue = config.get("queue")
    if not isinstance(queue, list) or not queue or any(not _valid_scene(i) for i in queue):
        raise ValueError("invalid scene list")
    packs = config.get("packs", {})
    if not isinstance(packs, dict) or len(packs) > 128:
        raise ValueError("invalid pack table")
    for key, pack in packs.items():
        if (not isinstance(key, str) or len(key) != 3 or not key.isdigit()
                or not 128 <= int(key) <= 255 or not isinstance(pack, dict)):
            raise ValueError("invalid pack marker")
        name, version, digest = pack.get("id"), pack.get("version"), pack.get("digest")
        if (not isinstance(name, str) or not 1 <= len(name) <= 96
                or not isinstance(version, str) or not 1 <= len(version) <= 32
                or not isinstance(digest, str) or len(digest) != 64
                or any(c not in "0123456789abcdef" for c in digest)):
            raise ValueError("invalid pack identity")
    if any(i >= 128 and str(i) not in packs for i in queue):
        raise ValueError("undeclared pack in scene list")
    if any(i not in queue for i in markers):
        raise ValueError("unqueued pack scene marker")
    return config


class _Check:
    """Validate record boundaries as data arrives, including split headers."""
    def __init__(self):
        self.skip = 0
        self.prefix = True
        self.tail = b""
        self.playable = False
        # At most 128 unique IDs. Skip buffering a second copy of the JSON on
        # upload and match these against the header on disk before commit.
        self.markers = bytearray()

    def feed(self, data):
        if self.tail:
            data = self.tail + data
            self.tail = b""
        pos = 0
        if self.prefix:
            if len(data) < 8:
                self.tail = data
                return
            self.skip = _length(data[:8])
            self.prefix = False
            pos = 8
        if self.skip:
            n = min(self.skip, len(data) - pos)
            self.skip -= n
            pos += n
        while pos < len(data):
            if len(data) - pos < 4:
                break
            delay, count = struct.unpack_from("<HH", data, pos)
            if count in (FEED, MARK, CLOCK):
                if len(data) - pos < 5:
                    break
                scene = data[pos + 4]
                if count == MARK:
                    if not _valid_scene(scene) or delay:
                        raise ValueError("invalid scene marker")
                    if scene >= 128 and scene not in self.markers:
                        self.markers.append(scene)
                else:
                    allowed = (9, 10) if count == FEED else (5, 56)
                    if scene not in allowed or not delay:
                        raise ValueError("invalid native scene")
                    self.playable = True
                pos += 5
            else:
                if count > 512 or not delay:
                    raise ValueError("invalid frame")
                if len(data) - pos < 4 + count:
                    break
                if count:
                    self.playable = True
                pos += 4 + count
        self.tail = data[pos:]

    def finish(self):
        if self.prefix or self.skip or self.tail or not self.playable:
            raise ValueError("incomplete or empty playlist")


def _brightness(config, scene):
    prefs = config["prefs"]
    night = False
    if prefs.get("dim"):
        stamp = clockface.local_time(config)
        if stamp:
            hm = "%02d:%02d" % (stamp[0], stamp[1])
            a, b = prefs.get("from", "22:00"), prefs.get("until", "07:00")
            night = a <= hm < b if a < b else a != b and (hm >= a or hm < b)
    level = int(prefs.get("night", 2) if night else prefs.get("light", 8))
    limit = int(config["settings"].get(str(scene), {}).get("limit", 8))
    return max(1, min(8, level, limit))


class Player:
    """One task owns UART1 until a live client waits for pause() to finish."""
    def __init__(self, board, feeds=None, status=None, reserve=0):
        self.reserve = reserve
        self.board = board
        self.feeds = feeds
        self.status = status
        self.boot = True
        self.item = {9: 0, 10: 0}
        self.paused = self.active = False
        self.error = ""
        self.upload = self.check = None
        self.abort()  # Discard any unfinished transaction left by a power cut.
        self.checked = False

    def size(self, strict=False):
        try:
            size = os.stat(FILE)[6] - 4  # Local CRC trailer is private.
            if strict and size <= 0:
                raise ValueError("truncated show")
            return max(0, size)
        except OSError as exc:
            if strict and exc.args[0] != 2:
                raise
            return 0

    def capacity(self):
        fs = os.statvfs(".")
        # Leave 16 erase blocks for metadata, CTZ pointers and other writes.
        # Never count the active file as reusable before a successful commit.
        return max(0, (fs[4] - 16) * fs[1] - self.reserve - 4)

    def header(self):
        if not self.size():
            return None
        with open(FILE, "rb") as f:
            return _header(f)

    def config(self):
        raw = self.header()
        return _metadata(raw) if raw else None

    def begin(self, size, crc32):
        if self.active or not self.paused:
            raise ValueError("pause playback before saving")
        self.abort()
        if type(size) is not int or not 14 <= size <= self.capacity():
            raise ValueError("invalid size or insufficient storage")
        if type(crc32) is not int or not 0 <= crc32 <= 0xffffffff:
            raise ValueError("invalid checksum")
        self.count = self.crc = 0
        self.expected, self.target = crc32, size
        self.check = _Check()
        self.upload = open(PART, "wb")

    def append(self, data):
        if not self.upload:
            raise ValueError("no upload in progress")
        try:
            if not data or self.count + len(data) > self.target:
                raise ValueError("invalid upload length")
            self.check.feed(data)
            self.crc = binascii.crc32(data, self.crc)
            if self.upload.write(data) != len(data):
                raise OSError("short flash write")
            self.count += len(data)
            return self.count
        except Exception:
            self.abort()
            raise

    def finish(self):
        if not self.upload:
            raise ValueError("no upload in progress")
        try:
            if self.count != self.target or self.crc != self.expected:
                raise ValueError("playlist size or CRC mismatch")
            self.check.finish()
            if self.upload.write(struct.pack("<I", self.crc)) != 4:
                raise OSError("checksum write failed")
            self.upload.close()
            markers = self.check.markers
            self.upload = self.check = None
            gc.collect()
            with open(PART, "rb") as f:
                _metadata(_header(f), markers)
            # LittleFS rename atomically replaces a regular file. An interrupted
            # upload never unlinks the last known good show.
            os.rename(PART, FILE)
            self.checked = True
            self.boot = False
            self.item = {9: 0, 10: 0}
            self.error = ""
            return self.count
        except Exception:
            self.abort()
            raise

    def abort(self):
        if self.upload is not None:
            try:
                self.upload.close()
            except OSError:
                pass
        self.upload = self.check = None
        _remove(PART)

    def clear(self):
        self.abort()
        _remove(FILE)
        if self.feeds:
            self.feeds.configure(None)
        if self.status:
            self.status.enabled = self.status.pending = False
        self.error = ""
        self.checked = False

    async def pause(self):
        self.paused = True
        while self.active:
            await sleep_ms(5)

    def resume(self):
        self.paused = False

    async def _verify(self, f, size):
        crc = 0
        while size:
            chunk = _exact(f, min(2048, size))
            crc = binascii.crc32(chunk, crc)
            size -= len(chunk)
            await sleep_ms(0)
            if self.paused:
                return
        if crc != struct.unpack("<I", _exact(f, 4))[0]:
            raise ValueError("saved playlist CRC mismatch")
        f.seek(0)
        self.checked = True

    def _interrupted(self):
        return self.paused or (self.status and self.status.pending)

    async def _wait(self, deadline):
        while not self._interrupted():
            remaining = ticks_diff(deadline, ticks_ms())
            if remaining <= 0:
                await sleep_ms(0)
                break
            await sleep_ms(min(40, remaining))

    async def _light(self, config, scene):
        if config["output"].get("family") == "iee":
            level = _brightness(config, scene)
            if level != self.level:
                await self.board.write(bytes((25, 48, 255, 8 - level)))
                self.level = level

    async def _clock(self, config, scene, delay, display):
        end = ticks_add(ticks_ms(), delay)
        while not self._interrupted():
            start = ticks_ms()
            remaining = ticks_diff(end, start)
            if remaining <= 0:
                break
            await self._light(config, scene)
            data = display.frame()
            if data:
                await self.board.write(data)
            await self._wait(ticks_add(start, min(remaining, display.interval)))

    async def _ticker(self, config, scene, duration):
        try:
            from .ticker import Ticker
        except ImportError:
            from ticker import Ticker
        end = ticks_add(ticks_ms(), duration)
        cols, rows = map(int, config['output']['geometry'].split('x'))
        # Draw a whole item, even if the scheduled slot ends mid-headline.
        # Pick up a new feed only between items, never during a crawl.
        while not self._interrupted():
            data = self.feeds.get(scene) if self.feeds else None
            if data and data.get('items'):
                items = data['items']
                i = self.item[scene] % len(items)
                text = items[i]
                label = data['title']
                if data.get('stale'):
                    label = 'CACHE ' + label
                if data.get('badge'):
                    label = label[:max(1, cols-1-len(data['badge']))] + ' ' + data['badge']
            else:
                label = 'WEATHER' if scene == 9 else 'NEWS'
                text = self.feeds.info()['weather' if scene == 9 else 'news'] if self.feeds else 'OFFLINE'
            if rows == 1:
                text = label + '  ' + text
            ticker = Ticker(config, scene, label, text)
            while not self._interrupted():
                start = ticks_ms()
                # If the first download finishes while the placeholder is
                # visible, start the real item without waiting another loop.
                if not data and self.feeds and self.feeds.get(scene):
                    break
                step = ticker.frame()
                if step is None:
                    if data:
                        self.item[scene] = i + 1
                    if ticks_diff(end, ticks_ms()) <= 0 or not data:
                        return
                    break
                packet, delay = step
                await self._light(config, scene)
                if packet:
                    await self.board.write(packet)
                await self._wait(ticks_add(start, max(1, delay)))

    async def _play(self, size):
        gc.collect()
        with open(FILE, "rb") as f:
            if not self.checked:
                await self._verify(f, size)
                if self.paused:
                    return
            config = _metadata(_header(f))
            if self.feeds:
                self.feeds.configure(config if config.get('deviceFeeds') else None)
            if self.status:
                self.status.enabled = config['prefs'].get('wifiButton', True)
                if self.boot and config['prefs'].get('wifiBoot'):
                    self.status.trigger()
            self.boot = False
            start = restart = f.tell()
            self.board.open_uart(config["baud"], config["format"])
            self.level = None
            scene = config["queue"][0]
            display = None
            while not self.paused:
                if self.status and self.status.pending:
                    await self._light(config, scene)
                    await self.status.show(config, lambda: self.paused)
                    if self.paused:
                        return
                    # VFD RAM belongs to the status screen now. Re-enter a
                    # self-contained clip, never a differential packet.
                    f.seek(restart)
                    display = self.level = None
                    continue
                if f.tell() == size:
                    f.seek(start)
                    restart = start
                    await sleep_ms(0)
                    continue
                now = ticks_ms()
                delay, count = struct.unpack("<HH", _exact(f, 4))
                if count == MARK:
                    if config.get('independentClips'):
                        restart = f.tell() - 4
                    scene = _exact(f, 1)[0]
                    if scene >= 128 and scene not in config["queue"]:
                        raise ValueError("unqueued pack scene marker")
                    continue
                if count == FEED:
                    display = None
                    scene = _exact(f, 1)[0]
                    await self._ticker(config, scene, delay)
                    continue
                if count == CLOCK:
                    scene = _exact(f, 1)[0]
                    # Preserve glyph assignments across a clock-only loop.
                    if display is None or display.scene != scene:
                        display = clockface.Clock(scene, config)
                    await self._clock(config, scene, delay, display)
                    continue
                if count > 512:
                    raise ValueError("corrupt frame")
                await self._light(config, scene)
                if count:
                    display = None
                    await self.board.write(_exact(f, count))
                # The UART drain is part of the frame time, not an added delay.
                await self._wait(ticks_add(now, delay))

    async def run(self):
        await sleep_ms(STARTUP_MS)
        while True:
            size = 0 if self.paused or self.error else self.size()
            if not size:
                await sleep_ms(100)
                continue
            self.active = True
            try:
                await self._play(size)
            except Exception as exc:
                self.error = str(exc)[:80] or "playback failed"
            finally:
                try:
                    self.board.close_uart()
                except Exception:
                    self.error = "UART close failed"
                self.active = False
