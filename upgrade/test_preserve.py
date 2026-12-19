"""Check the browser's migration code with real images and LittleFS readback."""
import argparse
import binascii
import json
from pathlib import Path
import struct
import subprocess
import tempfile

import littlefs

HERE = Path(__file__).resolve().parent
SIZE = 2 * 1024 * 1024
LEGACY = "593d168e436c3975cbe2de6b49f95eeabe9ffcb2"


def mount(raw):
    assert len(raw) == SIZE
    fs = littlefs.LittleFS(
        context=littlefs.UserContext(buffer=bytearray(raw)), mount=False,
        block_size=4096, block_count=512, read_size=32, prog_size=32,
        cache_size=128, lookahead_size=32, disk_version=0x00020001)
    fs.mount()
    return fs


def add(raw, path, data):
    fs = mount(raw)
    with fs.open(path, "wb") as f:
        f.write(data)
    fs.unmount()
    return bytes(fs.context.buffer)


def readall(raw):
    fs = mount(raw)
    files = {}
    for folder in ("", "a/"):
        for name in fs.listdir(folder or "/"):
            if name != "a":
                with fs.open(folder + name, "rb") as f:
                    files[folder + name] = f.read()
    fs.unmount()
    return files


def show(count):
    header = json.dumps(dict(
        v=1, baud=19200, format="8N1", queue=[24], timezone=-240,
        prefs=dict(wifiButton=True, msg="HELLO", dim=True, night=2),
        settings={"24": dict(word="MACSBOOST", second="GARAGE",
                             vertical=True, tempo=135)},
        output=dict(family="iee", profile="B", geometry="20x2")
    )).encode()
    raw = b"PFP1" + struct.pack("<I", len(header)) + header
    raw += struct.pack("<HHB", 0, 65534, 24)
    raw += (struct.pack("<HH", 300, 512) + bytes(range(256)) * 2) * count
    return raw + struct.pack("<I", binascii.crc32(raw))


def run(old, new, can_save):
    original = readall(new)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "new").write_bytes(new)
        (tmp / "old").write_bytes(old)
        if can_save:
            small = show(1)
            (tmp / "small").write_bytes(add(old, "show.pfp", small))
            (tmp / "large").write_bytes(add(old, "show.pfp", show(3500)))
            damaged = small[:-1] + bytes([small[-1] ^ 1])
            (tmp / "damaged").write_bytes(add(old, "show.pfp", damaged))
            (tmp / "full").write_bytes(add(new, "space", bytes(400000)))
        (tmp / "extra").write_bytes(add(old, "user.txt", b"do not delete"))
        (tmp / "pending").write_bytes(add(old, "show.part", b"partial"))
        (tmp / "modified").write_bytes(add(old, "main.py", b"print('custom')"))
        subprocess.run(["node", "test_preserve.mjs", tmp], cwd=HERE, check=True)
        if can_save:
            for name, n in (("small", 1), ("large", 3500)):
                migrated = readall((tmp / (name + ".migrated")).read_bytes())
                assert migrated == {**original, "show.pfp": show(n)}
                print(name, len(show(n)), "bytes, verified every file")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old", type=Path, help="Directory of original Phosphor merged .bin images")
    parser.add_argument("--new", type=Path, default=HERE.parent / "firmware")
    parser.add_argument("--no-player", action="store_true", help="Original release was 1.0.0")
    args = parser.parse_args()
    for target in ("esp32c3.bin", "esp32s3.bin"):
        old = ((args.old / target).read_bytes() if args.old else
               subprocess.check_output(["git", "show", f"{LEGACY}:firmware/{target}"], cwd=HERE))
        print("Testing", target, flush=True)
        run(old[SIZE:], (args.new / target).read_bytes()[SIZE:], not args.no_player)
    print("PASS in-memory LittleFS migration")
