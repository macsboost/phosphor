#!/usr/bin/env python3
"""Build the portable distribution from the controller and verified catalog."""
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "Phosphor-4-Offline.zip"
LAUNCHERS = ("START-HERE.txt", "Start-Windows.cmd", "Start-macOS.command", "Start-Linux.sh", "serve.py")


def assets():
    files = {"Phosphor.html": (ROOT / "Phosphor.html").read_bytes()}
    for name in LAUNCHERS:
        data = (ROOT / "portable" / name).read_bytes()
        data = data.replace(b"\r\n", b"\n")
        if name.endswith(".cmd"):
            data = data.replace(b"\n", b"\r\n")
        files[name] = data
    if (ROOT / "SCRIPTING.md").is_file():
        files["SCRIPTING.md"] = (ROOT / "SCRIPTING.md").read_bytes()
    catalog = (ROOT / "packs/catalog.json").read_bytes()
    files["packs/catalog.json"] = catalog
    entries = json.loads(catalog)["packs"]
    if not entries:
        raise ValueError("Empty motion catalog")
    for entry in entries:
        name = entry["file"]
        key = "packs/" + name
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*\.vfdpack", name) or key in files:
            raise ValueError(f"Invalid or duplicate pack filename {name}")
        data = (ROOT / key).read_bytes()
        if sha256(data).hexdigest() != entry["sha256"] or json.loads(data)["id"] != entry["id"]:
            raise ValueError(f"Catalog mismatch for {name}")
        files[key] = data
    return files


def main(destination=DEST):
    files = assets()
    with ZipFile(destination, "w") as archive:
        for name, data in files.items():
            info = ZipInfo(name, (2026, 12, 21, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (0o100755 if name.endswith((".command", ".sh")) else 0o100644) << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    print(f"{destination.name} ({destination.stat().st_size:,} bytes)  {sha256(destination.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
