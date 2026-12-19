# Preserving a playlist during the first USB upgrade

The [installer](../install.html) uses [preserve.js](preserve.js) during migration from original 1.0.0, 1.1.0 and 1.2.0 boards. Later releases use the Wi-Fi updater. The USB installer owns all serial I/O, backup and readback. This helper receives two 2 MiB LittleFS partitions in memory. Wi-Fi credentials, TX assignment and pairing remain in a separate NVS partition.

The helper verifies its WebAssembly checksum, mounts a private copy of the old filesystem read-only, and checks legacy module names and CRCs against the original releases. CRCs detect unexpected changes and are not a signature. Unrecognized files, directory changes, incomplete saves and invalid shows stop migration. Original 1.0.0 boards have no standalone player.

The helper copies the original `show.pfp` into a new, empty installation after checking its header, saved settings, record boundaries and CRC. It remounts the result to compare every saved byte. The release directory and application files come from the new image. No formatting function is exposed. A short write, full filesystem or failed verification aborts preparation before the installer writes flash.

## Test the checked-in helper

Use Node.js 22.18 or newer and Python with [bridge requirements](../bridge/requirements.txt) installed. From the repository root run the following command. It reads the 1.2.0 images from Git history by default.

```sh
python upgrade/test_preserve.py
```

For a shallow clone, supply an existing directory containing both original `esp32c3.bin` and `esp32s3.bin` with `--old /path/to/legacy`. Use `--no-player` for a 1.0.0 source. Override the destination release directory with `--new /path/to/release`. The tests use temporary partitions and compare contents with an independent Python LittleFS reader. No boards are programmed.

## Reproduce the WebAssembly binary

The checked-in binary uses [LittleFS v2.11.2](https://github.com/littlefs-project/littlefs/releases/tag/v2.11.2) under the [BSD 3-Clause license](LITTLEFS-LICENSE.md). The build checks the archive digest and bundled license. In a Python virtual environment, run the following from the repository root.

```sh
python -m pip install ziglang==0.14.1
python upgrade/build_wasm.py
```

The command verifies a byte-identical build. Pass `--archive /path/to/littlefs.tar.gz` to use a local copy of the release archive, or `--update` when intentionally rebuilding after a source change. The latter also updates the browser checksum. Run the test suite again after rebuilding.
