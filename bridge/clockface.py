"""Live local clocks for Phosphor standalone playback. No display readback needed."""
import time
from math import cos, pi

_EPOCH = 946684800 if time.gmtime(0)[0] == 2000 else 0
_EMULATED_MS = 0
_SEG = ("abcdef", "bc", "abdeg", "abcdg", "bcfg", "acdfg", "acdefg", "abc", "abcdefg", "abcdfg")
_MAP_A = bytes((33,15,34,16,35,17,0,18,29,11,30,12,31,13,32,14,25,7,26,8,27,9,28,10,21,3,22,4,23,5,24,6,0,0,0,0,19,1,20,2))
_MAP_B = bytes((29,20,11,2,28,19,10,1,31,22,13,4,30,21,12,3,33,24,15,6,32,23,14,5,35,26,17,8,34,25,16,7,0,0,0,0,0,27,18,9))


def _millis():
    return time.time_ns() // 1000000 + _EPOCH * 1000 + _EMULATED_MS


def now():
    sec = _millis() // 1000
    return sec if sec >= 1704067200 else None


def local_time(config):
    value = _millis()
    if value < 1704067200000:
        return None
    second = (value // 1000 + int(config.get('timezone', 0)) * 60) % 86400
    return second // 3600, second // 60 % 60, second % 60, value % 1000


def set_time(epoch, ms=0):
    """Set the board's UTC clock only from a current browser or NTP sample."""
    global _EMULATED_MS
    if type(epoch) is not int or not 1704067200 <= epoch < 4102444800:
        return False
    try:
        from machine import RTC
    except ImportError:  # host tests leave the operating system's clock alone
        _EMULATED_MS = epoch * 1000 + ms - time.time_ns() // 1000000 - _EPOCH * 1000
    else:
        y, m, d, hh, mm, ss, wd, _ = time.gmtime(epoch - _EPOCH)
        RTC().datetime((y, m, d, wd, hh, mm, ss, ms * 1000))
    return True


def _ntp_reply(data, nonce):
    if (len(data) < 48 or data[0] & 7 != 4 or data[0] >> 6 == 3 or
            not 1 <= data[1] <= 15 or data[24:32] != nonce):
        return False
    seconds = int.from_bytes(data[40:44], 'big')
    if not seconds:
        return False
    unix = (seconds - 2208988800) % (1 << 32)  # also handles the 2036 rollover
    return set_time(unix, int.from_bytes(data[44:48], 'big') * 1000 >> 32)


async def sync_ntp(board):
    # Numeric Cloudflare Time Services addresses avoid a blocking DNS lookup.
    import asyncio
    import socket
    import os
    index = 0
    while True:
        if not board.ip():
            await asyncio.sleep(5)
            continue
        destination = (('162.159.200.1', '162.159.200.123')[index], 123)
        index = 1 - index
        sock = None
        ok = False
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setblocking(False)
            nonce = os.urandom(8)
            sock.sendto(b'\x23' + bytes(39) + nonce, destination)
            for _ in range(40):
                await asyncio.sleep_ms(50)
                try:
                    msg, sender = sock.recvfrom(128)
                except OSError:
                    continue
                if sender == destination and _ntp_reply(msg, nonce):
                    ok = True
                    break
        except (OSError, ValueError):
            pass
        finally:
            if sock:
                sock.close()
        await asyncio.sleep(21600 if ok else 60)


def _pack(tile, mapping):
    data = bytearray(5)
    for i, n in enumerate(mapping):
        if n and tile[(n-1)//5] & (1 << ((n-1)%5)):
            data[i//8] |= 128 >> (i%8)
    return data


def _paint(out, current, target):
    pos = -1
    for i in range(40):
        if target[i] == current[i]:
            continue
        if pos != i:
            out.extend((27, i))
        out.append(target[i])
        current[i] = target[i]
        pos = i + 1


def _tile(rows):
    return bytes(rows) if any(rows) else 32


def _roll(cells, digits, old, ms, tempo):
    delay = 0
    duration = 23000 / tempo
    for i in (3, 2, 1, 0):
        x = (0, 4, 9, 13)[i]
        offset = 14
        if digits[i] != old[i]:
            offset = min(14, max(0, int(14 * (ms-delay) / duration + .5)))
            delay += duration
        left, mid, right = bytearray(14), bytearray(14), bytearray(14)
        for y in range(14):
            src = y + offset
            seg = _SEG[old[i] if src < 14 else digits[i]]
            src %= 14
            if ('f' if src < 7 else 'e') in seg:
                left[y] = 14
            if ('b' if src < 7 else 'c') in seg:
                right[y] = 14
            if ((src < 2 and 'a' in seg) or (src >= 12 and 'd' in seg) or
                    (src == 6 and 'g' in seg)):
                mid[y] = 31
        for j, rail in enumerate((left, mid, right)):
            cells[x+j] = _tile(rail[:7])
            cells[x+j+20] = _tile(rail[7:])
    cells[7], cells[27] = 46, 39
    cells[17:20] = [83, 69, 67]
    cells[38], cells[39] = digits[4]+48, digits[5]+48


def _flip(cells, digits, old, ms, tempo, cascade):
    changes = [i for i in range(5, -1, -1) if digits[i] != old[i]]
    duration = min(48000 / tempo, 900 / (len(changes) if cascade else 1))
    for i, col in enumerate((0, 3, 7, 10, 14, 17)):
        rank = changes.index(i) if i in changes else -1
        u = 1 if rank < 0 else min(1, max(0, ms / duration - (rank if cascade else 0)))
        seg = _SEG[old[i] if u < .5 else digits[i]]
        height = int(7 * abs(cos(pi*u)) + .5)
        for bottom in (False, True):
            h = height if bottom == (u >= .5) else 7
            left, mid, right = bytearray(7), bytearray(7), bytearray(7)
            outer = ('d' if bottom else 'a') in seg
            for y in range(h):
                j = y if bottom else 7-h+y
                if ('e' if bottom else 'f') in seg:
                    left[j] = 24
                if ('c' if bottom else 'b') in seg:
                    right[j] = 3
                if ((outer and (y >= h-2 if bottom else y < 2)) or
                        ('g' in seg and not bottom and (h == 7 or not outer) and y >= h-2)):
                    mid[j] = 31
            x = col + (20 if bottom else 0)
            cells[x], cells[x+1], cells[x+2] = _tile(left), _tile(mid), _tile(right)
    for x in (6, 13, 26, 33):
        cells[x] = b'\0\0\0\x0e\x0e\0\0'
    return ms >= duration * (len(changes) if cascade else 1)


def _digits(second):
    return (second//36000, second//3600%10, second//600%6,
            second//60%10, second//10%6, second%10)


def _columns(tile):
    # The clock renderer uses 7 rows with bit zero at the left.
    cols = bytearray(5)
    for y, row in enumerate(tile):
        for x in range(5):
            if row & (1 << x):
                cols[x] |= 1 << y
    return bytes(cols)


def _matrix_segment(tile, lower):
    # Seven reusable masks and a spare slot. Quantize the moving edges
    # rather than allowing one animated digit to evict another's strokes.
    if tile == b'\0\0\0\x0e\x0e\0\0':
        return 39 if lower else 46
    if max(tile) != 31:
        height = 7-tile.count(b'\0')
        if height < 2:
            return 32
        mask = 127 if height >= 6 else 15 if tile[0] else 120
        return bytes((0, mask, mask, mask, 0))
    top = tile[0] or tile[1]
    bottom = tile[5] or tile[6]
    if top and bottom:
        mask = 67
    elif top:
        mask = 3
    elif bottom:
        mask = 96 if lower else 64
    else:
        mask = 64 if not lower else 3
    return bytes((mask,))*5


def _custom_cells(panel, cells, scene, digits):
    # Fit the 20x2 face around the centre of wider or taller displays.
    # The 16-column flip face keeps minutes and seconds at full height.
    cols = panel.cols
    result = [32]*(cols*panel.rows)
    left = max(0, (cols-20)//2)
    row = (panel.rows-2)//2
    mapped = {}
    for y in range(2):
        line = cells[20*y:20*y+20]
        if cols == 16:
            if scene == 56:
                hours = [digits[0]+48, digits[1]+48] if y else [72, 72]
                line = hours + line[6:]
            else:
                sec = line[18:] if y else [83, 83]
                line = line[:3]+line[4:8]+line[9:12]+line[13:17]+sec
        start = (row+y)*cols+left
        for x, value in enumerate(line):
            if type(value) is bytes:
                if panel.family == 'matrix':
                    value = _matrix_segment(value, y)
                else:
                    if value not in mapped:
                        mapped[value] = _columns(value)
                    value = mapped[value]
            result[start+x] = value
    return result


class Clock:
    def __init__(self, scene, config):
        self.config = config
        self.scene = scene
        output = config['output']
        self.family = output['family']
        self.mapping = _MAP_B if output.get('profile') == 'B' else _MAP_A
        self.cols, self.rows = map(int, output.get('geometry', '20x2').split('x'))
        if not (16 <= self.cols <= 40 and 1 <= self.rows <= 4):
            raise ValueError('unsupported clock geometry')
        self.reverse = output.get('rowOrder') == 'reverse'
        prefs = config.get('prefs', {})
        settings = config.get('settings', {}).get(str(scene), {})
        self.panel = None
        if (prefs.get('customGlyphs') is True and self.family in
                ('matrix', 'epson110', 'epson210', 'noritake')):
            try:
                from .ticker import Panel
            except ImportError:
                from ticker import Panel
            self.panel = Panel(config)
        self.cursor = 15 if prefs.get('cursor') else 14
        self.tempo = max(100 if scene == 5 else 60, min(250, int(settings.get('tempo', 100))))
        self.cascade = settings.get('cascade', True)
        self.interval = 1000 // max(1, min(60, int(prefs.get('rate', 30))))
        self.current = None
        self.slots = [None] * 10
        self.last = -1
        self.settled = False

    def _iee(self, cells):
        out = bytearray()
        if self.reverse:
            cells = cells[20:] + cells[:20]
        if self.current is None:
            self.current = [c if type(c) is int else 32 for c in cells]
            out.extend((self.cursor, 22))
            out.extend(self.current)
        desired = []
        for cell in cells:
            if type(cell) is bytes and cell not in desired:
                desired.append(cell)
        # Send only into slots that are no longer referenced, then paint
        # resolved cells to free slots for the remaining patterns.
        pending = [v for v in desired if v not in self.slots]
        while True:
            for i in range(10):
                if not pending:
                    break
                if 246+i not in self.current and self.slots[i] not in desired:
                    tile = pending.pop()
                    self.slots[i] = tile
                    out.extend((24, 246+i))
                    out.extend(_pack(tile, self.mapping))
            target = self.current[:]
            for i, cell in enumerate(cells):
                if type(cell) is int:
                    target[i] = cell
                elif cell in self.slots:
                    target[i] = 246 + self.slots.index(cell)
            if pending and target == self.current:
                # A full cyclic dependency can be resolved using a temporary
                # ROM space, never by rewriting a visible custom glyph.
                victim = next(i for i, tile in enumerate(self.slots) if tile not in desired)
                for i, c in enumerate(target):
                    if c == 246+victim:
                        target[i] = 32
            _paint(out, self.current, target)
            if not pending:
                return out

    def _text(self, msg):
        row = (self.rows-1)//2
        if self.reverse:
            row = self.rows-1-row
        col = (self.cols-len(msg))//2
        out = bytearray()
        if self.current is None:
            if self.family.startswith('epson'):
                out.extend(b'\x1f\x01\x1fC\0' if self.family=='epson110' else b'\x1f\x01')
                out.extend((27, 37, 0))  # Leave downloaded character mode.
            elif self.family == 'matrix':
                out.extend(b'\xfeR\xfeK\xfeT')
            elif self.family == 'noritake':
                out.extend(b'\x11\x16\x18')
            else:
                out.extend(b'\x1b[?7l\x1b[?25l')
            self.current = [None] * self.rows
        for r in range(self.rows):
            line = bytearray(b' ' * self.cols)
            if r == row:
                line[col:col+len(msg)] = msg
            prev = self.current[r]
            if line == prev:
                continue
            start, end = 0, self.cols
            if prev is not None:
                while prev[start] == line[start]:
                    start += 1
                while prev[end-1] == line[end-1]:
                    end -= 1
            if self.family.startswith('epson'):
                out.extend((31,36,start+1,r+1))
            elif self.family == 'matrix':
                out.extend((254,71,start+1,r+1))
            elif self.family == 'noritake':
                out.extend((27,72,r*self.cols+start))
            else:
                out.extend(('\x1b[%d;%dH' % (r+1,start+1)).encode())
            out.extend(line[start:end])
            self.current[r] = line
        return out

    def frame(self):
        current = local_time(self.config)
        if current is None:
            msg = b'TIME SYNC NEEDED'
            if self.family == 'iee':
                return self._iee(list(b'  ' + msg + b' ' * 22))
            if self.panel:
                cells = [32]*(self.cols*self.rows)
                start = ((self.rows-1)//2)*self.cols+(self.cols-len(msg))//2
                cells[start:start+len(msg)] = list(msg)
                self.last = -1
                return self.panel.paint(cells)
            return self._text(msg)
        hour, minute, sec, ms = current
        second = hour*3600 + minute*60 + sec
        if second == self.last and self.settled:
            return b''
        self.last = second
        self.settled = True
        if self.family != 'iee' and not self.panel:
            return self._text(('%02d:%02d:%02d' % (hour, minute, sec)).encode())
        cells = [32] * 40
        digits, old = _digits(second), _digits((second-1)%86400)
        if self.scene == 5:
            _roll(cells, digits, old, ms, self.tempo)
            self.settled = sec != 0 or ms >= 92000 / self.tempo
        else:
            self.settled = _flip(cells, digits, old, ms, self.tempo, self.cascade)
        if self.panel:
            return self.panel.paint(_custom_cells(self.panel, cells, self.scene, digits))
        return self._iee(cells)
