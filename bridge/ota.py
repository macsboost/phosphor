"""Pull only official Phosphor application releases over verified HTTPS."""
import asyncio
import binascii
import gc
import hashlib
import json
import os
import struct
try:
    from . import slots
except ImportError:
    import slots

HOST = "macsboost.github.io"
BASE = "/phosphor/firmware/"
PRODUCT = "phosphor-esp32-mpy1261"
LIMIT = 192 * 1024
MAGIC = b"PWF1"
# The wire order also limits all writes to files in an inactive directory.
FILES = ("version", "phosphor.mpy", "ota.mpy", "player.mpy", "clockface.mpy",
         "feeds.mpy", "httpsfeed.mpy", "status.mpy", "ticker.mpy", "index.html.gz",
         "ca0.bin", "ca1.bin", "ca2.bin", "ca3.bin")


def _version(value):
    if not isinstance(value, str) or len(value) > 17:
        raise ValueError("invalid update version")
    parts = value.split(".")
    if len(parts) != 3 or any(not s.isdigit() or len(s) > 5 or str(int(s)) != s for s in parts):
        raise ValueError("invalid update version")
    return tuple(int(s) for s in parts)


def validate(meta, chip):
    if (not isinstance(meta, dict) or meta.get("product") != PRODUCT or
            meta.get("format") != 1 or meta.get("playlist") != "PFP1" or
            not isinstance(meta.get("chips"), list) or chip not in meta["chips"]):
        raise ValueError("incompatible firmware release")
    _version(meta.get("version"))
    digest, size = meta.get("sha256"), meta.get("bytes")
    if (type(size) is not int or not 256 <= size <= LIMIT or not isinstance(digest, str) or
            len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest)):
        raise ValueError("invalid release size or digest")
    return meta


def _inactive():
    if slots.trial or slots.running not in ("a", "b"):
        raise ValueError("wait for firmware startup")
    return "b" if slots.running == "a" else "a"


def _dir(path):
    try:
        return os.listdir(path)
    except OSError as exc:
        if exc.args[0] == 2:
            return None
        raise


def discard():
    """Only the inactive slot can be removed, never persistent user files."""
    path = _inactive()
    files = _dir(path)
    if files is not None:
        if any(f not in FILES for f in files):
            raise ValueError("unexpected files in firmware slot")
        for name in files:
            os.remove(path + "/" + name)
        os.rmdir(path)


def _digest(h):
    return binascii.hexlify(h.digest()).decode()


def _prefix(name, data):
    if name.endswith(".mpy"):
        return data[:2] == b"M\x06"
    if name.endswith(".gz"):
        return data[:2] == b"\x1f\x8b"
    return True


class Receiver:
    def __init__(self, meta):
        self.path = _inactive()
        self.meta = meta
        self.count = self.index = self.remaining = 0
        self.fp = None
        self.head = b""
        self.magic = True
        self.hash = hashlib.sha256()

    def start(self):
        discard()
        stat = os.statvfs(".")
        if (stat[4] - len(FILES) - 8) * stat[1] < self.meta["bytes"]:
            raise ValueError("insufficient flash, existing show kept")
        os.mkdir(self.path)

    def feed(self, data):
        self.count += len(data)
        if self.count > self.meta["bytes"]:
            raise ValueError("extra firmware data")
        self.hash.update(data)
        pos = 0
        while pos < len(data):
            if self.fp is None:
                n = min(4-len(self.head), len(data)-pos)
                self.head += data[pos:pos+n]
                pos += n
                if len(self.head) < 4:
                    break
                if self.magic:
                    if self.head != MAGIC:
                        raise ValueError("wrong update format")
                    self.magic = False
                    self.head = b""
                    continue
                self.remaining = struct.unpack("<I", self.head)[0]
                self.head = b""
                if self.index >= len(FILES) or not 2 <= self.remaining <= LIMIT:
                    raise ValueError("bad firmware file")
                self.fp = open(self.path + "/" + FILES[self.index], "wb")
            n = min(len(data)-pos, self.remaining)
            if n and self.fp.write(data[pos:pos+n]) != n:
                raise OSError("short firmware write")
            self.remaining -= n
            pos += n
            if not self.remaining:
                self.fp.close()
                self.fp = None
                self.index += 1

    async def verify(self):
        if (self.count != self.meta["bytes"] or self.head or self.index != len(FILES) or
                self.fp or _digest(self.hash) != self.meta["sha256"]):
            raise ValueError("firmware incomplete or checksum mismatch")
        # Hash the actual files again after closing them, including boundaries.
        check = hashlib.sha256()
        check.update(MAGIC)
        for name in FILES:
            path = self.path + "/" + name
            check.update(struct.pack("<I", os.stat(path)[6]))
            with open(path, "rb") as f:
                chunk = f.read(1024)
                if not _prefix(name, chunk):
                    raise ValueError("invalid firmware file")
                if name == "version" and chunk != self.meta["version"].encode():
                    raise ValueError("firmware version mismatch")
                while chunk:
                    check.update(chunk)
                    await asyncio.sleep(0)
                    chunk = f.read(1024)
        if _digest(check) != self.meta["sha256"]:
            raise ValueError("firmware readback failed")

    def close(self):
        if self.fp:
            self.fp.close()
            self.fp = None


class Update:
    def __init__(self, board, fetch):
        self.chip = board.chip
        self.fetch = fetch
        self.release = None
        self.receiver = None

    async def check(self):
        self.release = None
        data = bytearray()

        def collect(chunk):
            if len(data) + len(chunk) > 1024:
                raise ValueError("oversize release manifest")
            data.extend(chunk)

        await self.fetch(HOST, BASE + "update.json", collect)
        meta = validate(json.loads(data), self.chip)
        current = slots.version()
        if _version(meta["version"]) > _version(current):
            self.release = meta
        return dict(current=current, latest=meta["version"], bytes=meta["bytes"],
                    available=self.release is not None)

    async def stage(self, version):
        if not self.release or version != self.release["version"]:
            raise ValueError("check for a newer release first")
        meta, self.release = self.release, None
        rx = self.receiver = Receiver(meta)
        try:
            rx.start()
            await self.fetch(HOST, BASE + "phosphor.pfw?v=" + version, rx.feed)
            await rx.verify()
            return rx.path
        except BaseException:
            rx.close()
            discard()
            raise
        finally:
            self.receiver = None
            gc.collect()
