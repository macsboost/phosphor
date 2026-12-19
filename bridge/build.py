"""Build, read back and hash two offset-zero Phosphor firmware images.

Use Python 3.10+ with bridge/requirements.txt installed. This script never flashes.
"""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlopen

import certifi
import ssl
import littlefs
try:
    from . import ota
except ImportError:
    import ota

ROOT = Path(__file__).resolve().parent
SIZE = 4 * 1024 * 1024
VFS = 0x200000
TABLE = 0x8000
APP = 0x10000
BOARDS = {
    "C3": (5, "349c9eee019eb6b026ca5b7c6069393a9b2a67098cc29fdbac5c82a286c8afa2"),
    "S3": (9, "d6c48687f684cc7c002a0a4acd258f881c4b391f3ef121726a3b7cd285dcdbbc"),
}
# Match the MicroPython v1.26.1 ESP32 Partition and VfsLfs2 defaults.
LFS = dict(block_size=4096, block_count=(SIZE - VFS) // 4096, read_size=32,
           prog_size=32, lookahead_size=32, cache_size=128, disk_version=0x00020001)


def runtime(target, cache):
    chip, digest = BOARDS[target]
    board = "ESP32_GENERIC_" + target
    url = f"https://micropython.org/resources/firmware/{board}-20250911-v1.26.1.bin"
    path = cache / (board + ".bin")
    if path.is_file():
        raw = path.read_bytes()
    else:
        print("Fetching", url)
        with urlopen(url, timeout=120) as response:
            raw = response.read(VFS + 1)
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"{board} runtime SHA-256 mismatch. Check {path} and {url}")
    if not APP + 24 < len(raw) <= VFS:
        raise ValueError("Unexpected size for " + board)
    for offset in (0, APP):
        if raw[offset] != 0xE9 or struct.unpack_from("<H", raw, offset + 12)[0] != chip:
            raise ValueError(f"Wrong {board} image header at {offset:#x}")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    return raw


def partition_table(raw):
    # Factory image ends at 2 MiB. Without a fixed vfs entry MicroPython would
    # extend the device to the physical flash size, breaking the LittleFS block
    # count on boards with more than 4 MiB. Retain all three stock partitions.
    table = raw[TABLE:TABLE + 96]
    if (struct.unpack_from("<HBBII", table, 64) != (0x50AA, 0, 0, APP, VFS - APP)
            or raw[TABLE + 96:TABLE + 98] != b"\xeb\xeb"):
        raise ValueError("Unexpected partition layout")
    table += struct.pack("<HBBII16sI", 0x50AA, 1, 0x83, VFS, SIZE - VFS, b"vfs", 0)
    # ESP-IDF's partition table checksum record.
    return table + b"\xeb\xeb" + b"\xff" * 14 + hashlib.md5(table, usedforsecurity=False).digest()


# Only include public Mozilla roots for the feed providers and common CDN
# chains. Each group fits a small mbedTLS trust store even on plain ESP32-C3.
CA_GROUPS = (
    ("ISRG Root X1", "ISRG Root X2", "GTS Root R1", "GTS Root R4"),
    ("DigiCert Global Root G2", "DigiCert Global Root G3", "DigiCert Trusted Root G4",
     "DigiCert TLS ECC P384 Root G5", "DigiCert TLS RSA4096 Root G5"),
    ("Amazon Root CA 1", "Amazon Root CA 3", "GlobalSign Root CA - R3", "GlobalSign Root CA - R6",
     "GlobalSign ECC Root CA - R5"),
    ("Sectigo Public Server Authentication Root E46", "Sectigo Public Server Authentication Root R46",
     "USERTrust RSA Certification Authority", "USERTrust ECC Certification Authority"),
)


def trust_roots():
    bundle = Path(certifi.where()).read_text(encoding="utf-8")
    files = {}
    for i, labels in enumerate(CA_GROUPS):
        data = bytearray()
        for label in labels:
            start = bundle.index('-----BEGIN CERTIFICATE-----', bundle.index('# Label: "' + label + '"'))
            end = bundle.index('-----END CERTIFICATE-----', start) + len('-----END CERTIFICATE-----')
            der = ssl.PEM_cert_to_DER_cert(bundle[start:end])
            data.extend(struct.pack("<H", len(der)) + der)
        files[f"ca{i}.bin"] = bytes(data)
    return files


def payload():
    html = (ROOT.parent / "Phosphor.html").read_bytes()
    marker = b"const onBridge=false;"
    if html.count(marker) != 1:
        raise ValueError("Expected exactly one onBridge switch in Phosphor.html")
    html = html.replace(marker, b"const onBridge=true;")
    compressed = io.BytesIO()
    with gzip.GzipFile(fileobj=compressed, mode="wb", mtime=0, compresslevel=9) as out:
        out.write(html)
    with TemporaryDirectory() as tmp:
        # Also check main.py against the target parser. The boot entry stays plain text.
        files = trust_roots()
        for module in ("main", "slots", "ota", "phosphor", "player", "clockface", "httpsfeed", "feeds", "status", "ticker"):
            subprocess.run([sys.executable, "-m", "mpy_cross", "-o", str(Path(tmp) / (module + ".mpy")),
                            module + ".py"], cwd=ROOT, check=True)
            if module != "main":
                code = (Path(tmp) / (module + ".mpy")).read_bytes()
                if code[:2] != b"M\x06":
                    raise ValueError("Expected portable MicroPython v6 bytecode")
                files[module + ".mpy"] = code
    files.update({"main.py": (ROOT / "main.py").read_bytes(), "index.html.gz": compressed.getvalue()})
    version = json.loads((ROOT.parent / "bridge-manifest.json").read_text())["version"]
    files["version"] = version.encode()
    return {name if name in ("main.py", "slots.mpy") else "a/" + name: data for name, data in files.items()}


def wireless(files, output):
    # Both chips use the same portable bytecode. The stable selector and the
    # MicroPython runtime stay in place and are never part of a wireless write.
    data = bytearray(ota.MAGIC)
    for name in ota.FILES:
        body = files["a/" + name]
        data.extend(struct.pack("<I", len(body)))
        data.extend(body)
    meta = dict(product=ota.PRODUCT, format=1, playlist="PFP1", version=files["a/version"].decode(),
                chips=["ESP32-C3", "ESP32-S3"], bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    for chip in meta["chips"]:
        ota.validate(meta, chip)
    (output / "phosphor.pfw").write_bytes(data)
    (output / "update.json").write_text(json.dumps(meta, indent=2) + "\n")
    print("Wireless firmware", meta["version"], len(data), "bytes")


def filesystem(files):
    fs = littlefs.LittleFS(mount=False, **LFS)
    fs.format()
    fs.mount()
    fs.mkdir("a")
    for name, data in files.items():
        with fs.open(name, "wb") as out:
            out.write(data)
    fs.unmount()
    return bytes(fs.context.buffer)


def verify(image, raw, files):
    table = partition_table(raw)
    end = TABLE + len(table)
    if (len(image) != SIZE or image[:TABLE] != raw[:TABLE] or image[TABLE:end] != table
            or image[end:VFS] != raw[end:].ljust(VFS - end, b"\xff")):
        raise ValueError("Bootloader, partition table or runtime mismatch")
    # Do not let LittleFS reformat on mount failure.
    fs = littlefs.LittleFS(context=littlefs.UserContext(buffer=bytearray(image[VFS:])),
                           mount=False, **LFS)
    fs.mount()
    for name, data in files.items():
        with fs.open(name, "rb") as f:
            if f.read() != data:
                raise ValueError("Readback failed for " + name)
    fs.unmount()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "phosphor" / "v1.26.1")
    parser.add_argument("--output", type=Path, default=ROOT.parent / "firmware")
    args = parser.parse_args()
    files = payload()
    vfs = filesystem(files)
    args.output.mkdir(parents=True, exist_ok=True)
    wireless(files, args.output)
    checksums = []
    for target in BOARDS:
        raw = runtime(target, args.cache)
        image = bytearray(raw.ljust(VFS, b"\xff"))
        table = partition_table(raw)
        image[TABLE:TABLE + len(table)] = table
        image += vfs
        dest = args.output / ("esp32" + target.lower() + ".bin")
        dest.write_bytes(image)
        readback = dest.read_bytes()
        verify(readback, raw, files)
        checksums.append(hashlib.sha256(readback).hexdigest() + "  " + dest.name + "\n")
        print("Verified", dest, len(readback), "bytes")
    (args.output / "SHA256SUMS").write_bytes("".join(checksums).encode("ascii"))
    print("".join(checksums), end="")


if __name__ == "__main__":
    main()
