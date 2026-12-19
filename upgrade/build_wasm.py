"""Rebuild preserve.wasm with pinned LittleFS sources and Zig 0.14.1."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

HERE = Path(__file__).resolve().parent
VERSION = "2.11.2"
URL = f"https://codeload.github.com/littlefs-project/littlefs/tar.gz/refs/tags/v{VERSION}"
SHA256 = "47048bf9b90fda041467ea581ae2f8bfc90aa233082d2ddedcfec5a5073cad47"


def build(directory, archive):
    zig = [sys.executable, "-m", "ziglang"]
    if subprocess.check_output(zig + ["version"]).strip() != b"0.14.1":
        raise ValueError("Install ziglang==0.14.1 in a virtual environment")
    if not archive:
        archive = directory / "littlefs.tar.gz"
        with urllib.request.urlopen(URL, timeout=60) as response:
            archive.write_bytes(response.read(2**20))
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256:
        raise ValueError("LittleFS source archive hash mismatch")
    with tarfile.open(archive, "r:gz") as tar:
        for name in ("lfs.c", "lfs.h", "lfs_util.c", "lfs_util.h", "LICENSE.md"):
            with tar.extractfile(f"littlefs-{VERSION}/{name}") as f:
                (directory / name).write_bytes(f.read())
    lines = (directory / "LICENSE.md").read_text().splitlines()
    if [s.rstrip() for s in lines] != (HERE / "LITTLEFS-LICENSE.md").read_text().splitlines():
        raise ValueError("LittleFS license changed")
    out = directory / "preserve.wasm"
    subprocess.run(zig + [
        "cc", "-target", "wasm32-wasi", "-mexec-model=reactor", "-Oz", "-flto",
        "-Wl,--strip-all", "-DLFS_NO_MALLOC", "-DLFS_NO_DEBUG", "-DLFS_NO_WARN",
        "-DLFS_NO_ERROR", "-DLFS_NO_ASSERT", "-DLFS_MULTIVERSION",
        f"-I{directory}", HERE / "preserve.c", directory / "lfs.c",
        directory / "lfs_util.c", "-o", out,
    ], check=True)
    return out.read_bytes()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Local copy of the pinned upstream archive")
    parser.add_argument("--update", action="store_true", help="Write newly built WASM and update JS checksum")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        binary = build(Path(tmp), args.archive)
    digest = hashlib.sha256(binary).hexdigest()
    print("SHA-256", digest)
    js = HERE / "preserve.js"
    wasm = HERE / "preserve.wasm"
    if args.update:
        source = re.sub("const WASM_SHA256 = '[a-f0-9]{64}';", f"const WASM_SHA256 = '{digest}';", js.read_text())
        wasm.write_bytes(binary)
        js.write_text(source)
    if binary != wasm.read_bytes() or f"const WASM_SHA256 = '{digest}';" not in js.read_text():
        raise ValueError("Rebuilt module does not match the checked-in migration helper")
