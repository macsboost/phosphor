"""Wi-Fi pages for an already configured VFD. BOOT is read only after startup."""
try:
    from time import ticks_ms, ticks_diff
    from asyncio import sleep_ms
except ImportError:
    import asyncio
    import time
    ticks_ms = lambda: int(time.monotonic() * 1000)
    ticks_diff = lambda a, b: a - b
    sleep_ms = lambda ms: asyncio.sleep(ms / 1000)

try:
    import network
except ImportError:
    network = None  # host tests

_BOOT = {"ESP32-C3": 9, "ESP32-S3": 0}
_DURATION = 8000


def _sample(board):
    """Read the associated AP only. A scan here would disrupt live traffic."""
    ip, strength, channel = "", None, None
    try:
        ip = board.ip()
    except (OSError, ValueError, AttributeError):
        pass
    if ip and ip != "0.0.0.0":
        try:
            strength = board.wlan.status("rssi")
            channel = board.wlan.config("channel")
        except (OSError, ValueError, AttributeError):
            pass
        if type(strength) is not int or not -127 <= strength < 0:
            strength = None
        if type(channel) is not int or not 1 <= channel <= 14:
            channel = None
        return "WIFI CONNECTED", ip, strength, channel

    state = "WIFI OFFLINE"
    if not getattr(board, "ssid", ""):
        state = "WIFI NOT SET UP"
    elif network:
        try:
            code = board.wlan.status()
            if code == network.STAT_CONNECTING:
                state = "WIFI CONNECTING"
            elif code == network.STAT_WRONG_PASSWORD:
                state = "WIFI AUTH FAILED"
            elif code == network.STAT_NO_AP_FOUND:
                state = "AP NOT FOUND"
        except (OSError, ValueError, AttributeError):
            pass
    return state, "", None, None


def _signal(rssi, custom):
    if rssi is None:
        return b"RSSI UNAVAILABLE"
    n = 4 if rssi >= -55 else 3 if rssi >= -67 else 2 if rssi >= -75 else 1
    if custom:
        # Two 5x7 cells with 2-column bars and a 1-dot baseline.
        a, b, c, d = (v if i < n else 64 for i, v in enumerate((96, 112, 124, 127)))
        return [bytes((a, a, 0, b, b)), bytes((c, c, 0, d, d))] + list((" RSSI %d dBm" % rssi).encode())
    return ("[%s%s] %d dBm" % ("#" * n, "-" * (4 - n), rssi)).encode()


def _cells(panel, sample, name, chip, elapsed):
    width, height = panel.cols, panel.rows
    state, ip, rssi, channel = sample
    # Pan long SSIDs once, holding the first and last characters briefly.
    age = elapsed - (1400 if height == 1 else 0)
    offset = max(0, min(len(name) - width, (age - 280) // 115))
    ssid = name[offset:offset + width]
    if ip:
        signal = _signal(rssi, panel.capacity >= 2)
        band = ("2.4 GHz   CH %d" % channel if channel else "2.4 GHz").encode()
        info = (chip + " LAN IP").encode()
        address = ip.encode()
    else:
        signal = info = state.encode()
        band = address = b"NO IP ADDRESS" if name else b"USE USB SETUP"
    if height == 1:
        lines = (state.encode() if elapsed < 1400 else ssid if elapsed < 3900
                 else signal if elapsed < 5600 else address,)
    elif height == 2:
        lines = ((state.encode(), ssid) if elapsed < 2800 else (signal, band)
                 if elapsed < 5100 else (info, address))
    else:
        if channel:
            state += " CH%d" % channel
        lines = (state.encode(), ssid, signal, address)
    cells = [32] * (width * height)
    for i, line in enumerate(lines):
        start = width * i + max(0, (width - len(line)) // 2)
        for k, value in enumerate(line[:width]):
            cells[start + k] = value
    return cells


class Status:
    def __init__(self, board):
        self.board = board
        self.enabled = self.pending = self.showing = False
        self._reset()

    def _reset(self):
        self.raw = self.stable = self.pressed = None
        self.changed = 0

    def trigger(self):
        if not self.showing:
            self.pending = True

    def _button(self, down, now):
        # Debounce both edges. Ignore a switch already down at startup.
        if self.raw != down:
            self.raw = down
            self.changed = now
        elif self.stable != down and ticks_diff(now, self.changed) >= 25:
            if down and self.stable is False:
                self.pressed = self.changed
            elif not down and self.pressed is not None:
                if 50 <= ticks_diff(self.changed, self.pressed) <= 1000:
                    self.trigger()
                self.pressed = None
            self.stable = down

    async def monitor(self):
        gpio = _BOOT.get(getattr(self.board, "chip", ""))
        if gpio is None or gpio == getattr(self.board, "tx", None):
            return
        try:
            from machine import Pin
            pin = None
            while True:
                if not self.enabled:
                    self._reset()
                    await sleep_ms(150)
                    continue
                if pin is None:
                    pin = Pin(gpio, Pin.IN, Pin.PULL_UP)
                self._button(pin.value() == 0, ticks_ms())
                await sleep_ms(12)
        except (ImportError, OSError, ValueError, AttributeError):
            return  # A missing BOOT button must not disable playback.

    async def show(self, config, stop=None):
        try:
            from .ticker import Panel
        except ImportError:
            from ticker import Panel
        self.pending = False
        self.showing = True
        try:
            # On 2-row Epson displays keep the bar glyphs on a separate page
            # from mixed-case SSIDs, since custom codes overlap lowercase.
            panel = Panel(config)
            board = self.board
            chip = getattr(board, "chip", "ESP32")
            # Never pass control characters from SSIDs to the serial driver.
            name = bytes(ord(c) if 32 <= ord(c) <= 126 else 63
                         for c in getattr(board, "ssid", "")[:32])
            if name and len(name) + 5 <= panel.cols:
                name = b"SSID " + name
            start, duration, address = ticks_ms(), _DURATION, ""
            refresh = render = 0
            while stop is None or not stop():
                elapsed = ticks_diff(ticks_ms(), start)
                if elapsed >= duration:
                    break
                if elapsed >= refresh:
                    sample = _sample(board)
                    if sample[1] and sample[1] != address:
                        # Give a late DHCP address time to be read.
                        duration = min(_DURATION + 1500, max(duration, elapsed + 1750))
                    address = sample[1]
                    refresh = elapsed + 400
                if elapsed >= render:
                    data = panel.paint(_cells(panel, sample, name, chip, elapsed))
                    if data:
                        await board.write(data)
                    render = elapsed + 100
                await sleep_ms(25)
        finally:
            self.showing = False
