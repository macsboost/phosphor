"""Stable boot selector. The downloadable application never replaces this module."""
import os
import sys

running = ""
trial = False


def asset(name):
    return running + "/" + name if running else name


def version():
    with open(asset("version"), "r") as release:
        return release.read(32).strip()


def _marker(name, default):
    try:
        with open(name, "r") as f:
            value = f.read(8)
        if value not in ("a", "b"):
            raise ValueError("bad firmware slot")
        return value
    except OSError as e:
        if e.args[0] != 2:
            raise
        return default


def _put(name, slot):
    # Rename on LittleFS is atomic. A power cut leaves either the old or new
    # active marker intact. Unreferenced .tmp files are never booted.
    with open(name + ".tmp", "w") as f:
        if f.write(slot) != 1:
            raise OSError("firmware marker write failed")
    os.rename(name + ".tmp", name)


def select():
    global running, trial
    running, trial = _marker("active", "a"), False
    candidate = _marker("pending", None)
    if candidate:
        # Consume the trial before its first instruction. Any reset before
        # confirm() returns to the last known working release.
        os.remove("pending")
        if candidate != running:
            running, trial = candidate, True
    sys.path.insert(0, "/" + running)


def arm(slot):
    if trial or running not in ("a", "b") or slot not in ("a", "b") or slot == running:
        raise ValueError("cannot select this firmware slot")
    _put("pending", slot)


def confirm():
    global trial
    if trial:
        _put("active", running)
        trial = False
