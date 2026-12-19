"""Build a live one-pixel crawl one word ahead, with no visible glyph rewrites."""
try:
    from .clockface import _MAP_A, _MAP_B
except ImportError:
    from clockface import _MAP_A, _MAP_B

# The same 5x7 IEE European ROM shapes and narrow capitals as the browser.
# Columns run left to right with bit 0 at the top.
_FONT = (
    b'\x00\x00\x00\x00\x00\x00\x00_\x00\x00\x00\x07\x00\x07\x00\x14\x7f\x14\x7f\x14$*\x7f*\x12#\x13\x08db'
    b'6IV P\x00\x00\x07\x00\x00\x1c"A\x00\x00\x00\x00A"\x1c"\x14\x7f\x14"\x08\x08>\x08\x08'
    b'\x00@0\x00\x00\x08\x08\x08\x08\x08\x00\x00@\x00\x00`\x10\x08\x04\x03>QIE>\x00B\x7f@\x00'
    b'rIIIF"AII6\x18\x14\x12\x7f\x10\'EEE9<JII0\x01q\t\x05\x03'
    b'6III6\x06II)\x1e\x00\x00\x14\x00\x00\x00@4\x00\x00\x08\x14"A\x00\x14\x14\x14\x14\x14'
    b'\x00A"\x14\x08\x02\x01Y\x05\x02>A]U\x1e|\x12\x11\x12|A\x7fII6>AAA"'
    b'A\x7fAA>\x7fIIIA\x7f\t\t\t\x01>AAQr\x7f\x08\x08\x08\x7f\x00A\x7fA\x00'
    b' @@@?\x7f\x08\x14"A\x7f@@@@\x7f\x02\x04\x02\x7f\x7f\x04\x08\x10\x7f>AAA>'
    b'\x7f\t\t\t\x06>AQ!^\x7f\t\x19)F&III2\x01\x01\x7f\x01\x01?@@@?'
    b'\x07\x18`\x18\x07\x7f \x18 \x7fc\x14\x08\x14c\x03\x04x\x04\x03aQIEC\x7f\x7fAAA'
    b'\x03\x04\x08\x10`AAA\x7f\x7f\x04\x02\x01\x02\x04@@@@@\x02\x04\x08\x00\x00 TTTx'
    b'\x7fHHH08DDDD0HHH\x7f8TTT\x08\x00\x08~\t\x02\x08TTT8'
    b'\x7f\x08\x08\x08p\x00\x00z\x00\x00\x00 @@=\x00\x7f\x10(D\x00A\x7f@\x00|\x048\x04|'
    b'|\x08\x04\x04x8DDD8|\x14\x14\x14\x08\x08\x14\x14\x14||\x08\x04\x04\x08HTTT$'
    b'\x04\x04\x7f\x04\x04<@@@<\x1c @ \x1c<@0@<D(\x10(D\x04H0\x08\x04'
    b'DdTLD\x086AA\x00\x00\x006\x00\x00\x00AA6\x08\x04\x02\x02\x02\x01'
)
_SMALL = (
    b'>A>B\x7f@yIOAI6\x0f\x08\x7fOI1>I1\x01y\x076I6FI>'
    b'~\t~\x7fI6>AA\x7fA>\x7fIA\x7f\t\x01>Ay\x7f\x08\x7f\x00\x7f\x00 @?'
    b'\x7f\x08w\x7f@@\x7f\x06\x7f\x7f\x0e\x7f>A>\x7f\t\x06>a^\x7f\tvFI1\x01\x7f\x01'
    b'?@?\x1f`\x1f\x7f0\x7fw\x08w\x07x\x07qIG'
)
_EMPTY = b'\0\0\0\0\0'
_ROM = {_FONT[i:i+5]: 32+i//5 for i in range(0, len(_FONT), 5)}
_ROM[b'\x7f\0\0\0\0'] = 235
_ROM[b'\0\0\0\0\x7f'] = 239
_BANKS = {'iee': (246, 10), 'matrix': (0, 8), 'noritake': (176, 16),
          'epson110': (97, 30), 'epson210': (97, 30), 'ansi': (0, 0)}


def _define(out, family, code, tile, mapping, continuation=False):
    if family == 'iee':
        out.extend((24, code))
        buf = bytearray(5)
        for i, n in enumerate(mapping):
            if n and tile[(n-1) % 5] & (1 << ((n-1) // 5)):
                buf[i//8] |= 128 >> (i%8)
        out.extend(buf)
    elif family == 'matrix':
        out.extend((254, 78, code))
        for y in range(7):
            row = 0
            for c in tile:
                row = (row << 1) | ((c >> y) & 1)
            out.append(row)
        out.append(0)
    elif family == 'noritake':
        out.extend((27, 67, code))
        buf = bytearray(5)
        for i in range(35):
            if tile[i%5] & (1 << (i//5)):
                buf[i//8] |= 1 << (i%8)
        out.extend(buf)
    else:
        if not continuation:
            out.extend((27, 38, 1, code, code))
        out.append(5)
        for c in tile:
            value = 0
            for _ in range(7):
                value = (value << 1) | (c & 1)
                c >>= 1
            out.append(value)


class Panel:
    """Paint mixed ASCII and 5-column tiles. Start fresh after other UART users."""
    def __init__(self, config):
        output = config.get('output', {})
        prefs = config.get('prefs', {})
        self.family = family = output.get('family', 'iee')
        self.cols, self.rows = map(int, output.get('geometry', '20x2').split('x'))
        if not (16 <= self.cols <= 40 and self.rows in (1, 2, 4)):
            raise ValueError('unsupported geometry')
        self.reverse = output.get('rowOrder') == 'reverse'
        self.base, self.capacity = _BANKS[family]
        self.mapping = _MAP_B if output.get('profile') == 'B' else _MAP_A
        if family != 'iee' and not prefs.get('customGlyphs', True):
            self.capacity = 0
        self.slots = [None] * self.capacity
        self.current = None
        self.cursor = 15 if prefs.get('cursor') else 14
        self.download = False

    def _write(self, out, target, first=False):
        cols = self.cols
        if first:
            if self.family == 'iee':
                out.extend((self.cursor, 22))
                out.extend(target)
                self.current = target
                return
            if self.family == 'matrix':
                if self.capacity:
                    out.extend((254, 147, 0))  # Keep writes volatile.
                out.extend(b'\xfeR\xfeK\xfeT')
            elif self.family == 'noritake':
                out.extend(b'\x11\x16\x18')
            elif self.family.startswith('epson'):
                out.extend(b'\x1b%\0\x1f\x01')
                if self.family == 'epson110':
                    out.extend(b'\x1fC\0')
            else:
                out.extend(b'\x1b[?7l\x1b[?25l')
        for row in range(self.rows):
            i = row*cols
            end = i+cols
            while i < end:
                last = end
                if not first:
                    while i < end and target[i] == self.current[i]:
                        i += 1
                    if i == end:
                        break
                    # Bridge short gaps only when cheaper than a cursor move.
                    last = i+1
                    for j in range(last, end):
                        if target[j] != self.current[j]:
                            last = j+1
                        elif j-last >= 2:
                            break
                col = i % cols
                if self.family == 'iee':
                    out.extend((27, i))
                elif self.family == 'matrix':
                    out.extend((254, 71, col+1, row+1))
                elif self.family == 'noritake':
                    out.extend((27, 72, i))
                elif self.family.startswith('epson'):
                    out.extend((31, 36, col+1, row+1))
                else:
                    out.extend(('\x1b[%d;%dH' % (row+1, col+1)).encode())
                out.extend(target[i:last])
                i = last
        self.current = target

    def paint(self, cells):
        cols = self.cols
        size = self.rows * cols
        if len(cells) != size:
            raise ValueError('wrong cell count')
        out = bytearray()
        target = bytearray(size)
        tiles = []
        wanted = []
        for i, c in enumerate(cells):
            j = (self.rows-1-i//cols)*cols+i%cols if self.reverse else i
            if type(c) is not int:
                c = bytes(c)
                if self.family == 'iee':
                    c = _ROM.get(c, c)
                elif c == _EMPTY:
                    c = 32
                if type(c) is bytes:
                    if self.capacity and len(c) == 5:
                        tiles.append((j, c))
                        if c not in wanted:
                            wanted.append(c)
                        c = 32
                    else:
                        c = 63
            else:
                c = c if 32 <= c <= 126 else 63
            target[j] = c
        epson = self.family.startswith('epson')
        if epson and tiles:
            # Reserve a..~ for downloaded glyphs only while ESC % is enabled.
            for j, code in enumerate(target):
                if code >= 97:
                    target[j] = code-32 if code <= 122 else 63
        if self.current is None:
            self._write(out, target[:], True)
        if not tiles:
            if self.download:
                out.extend((27, 37, 0))
                self.download = False
            self._write(out, target)
            return out
        if epson and not self.download:
            self._write(out, target[:])
            out.extend((27, 37, 1))
            self.download = True
        # Only reuse slots after their last reference has left the panel.
        # The strip planner always reserves at least one spare slot.
        pending = [t for t in wanted if t not in self.slots]
        while True:
            prev = -2
            for k, old in enumerate(self.slots):
                if not pending:
                    break
                if self.current.find(bytes((self.base+k,))) < 0 and old not in wanted:
                    tile = pending.pop()
                    self.slots[k] = tile
                    # ESC & accepts a contiguous range in one header.
                    more = epson and k == prev+1
                    if more:
                        out[end_byte] = self.base+k
                    elif epson:
                        end_byte = len(out)+4
                    _define(out, self.family, self.base+k, tile, self.mapping, more)
                    prev = k
            for i, tile in tiles:
                if tile in self.slots:
                    target[i] = self.base+self.slots.index(tile)
                else:
                    target[i] = self.current[i]
            if pending and target == self.current:
                raise ValueError('ticker slot budget exceeded')
            self._write(out, target)
            if not pending:
                return out
            target = target[:]


def _letter(code, small):
    if small and (48 <= code <= 57 or 65 <= code <= 90):
        i = (code - (48 if code <= 57 else 55)) * 3
        glyph = _SMALL[i:i+3]
    else:
        i = (code-32)*5
        glyph = _FONT[i:i+5]
    return glyph.strip(b'\0')


def _word(chars, small):
    return b'\0'.join(_letter(c, small) for c in chars)


class _Strip:
    """Space words for all five pixel phases with bounded, incremental work."""
    def __init__(self, text, panel):
        self.width = 5*panel.cols
        self.budget = panel.capacity-1
        self.rom = panel.family == 'iee'
        self.text = text.strip()
        self.origin = 0
        self.bits = bytearray(self.width-1)
        self.history = [[], [], [], [], []]
        self.done = False

    def _layout(self, glyphs, edge):
        # For each possible shift retain only windows requiring user RAM.
        data = b'\0\0\0\0' + glyphs + b'\0\0\0\0'
        rows = [[], [], [], [], []]
        hits = 0
        for i in range(len(glyphs)+4):
            if self.rom and data[i:i+5] in _ROM:
                hits += 1
            else:
                rows[(i+1)%5].append(i-4)
        best = None
        for phase in range(5):
            at = edge + phase
            for i, new in enumerate(rows):
                old = self.history[(at+i)%5]
                skip = self.budget-len(old)
                # Maintain at least one whole screen between a non-ROM
                # window and the one 'budget' windows before it.
                for j in range(skip, len(new)):
                    need = old[j-skip]+self.width-new[j]-at
                    if need > 0:
                        at += ((need+4)//5)*5
            if best is None or at < best:
                best = at
        return best, rows, len(glyphs) + (best-edge)*2 - hits

    def _next(self):
        if not self.text:
            self.done = True
            self.bits.extend(bytes(self.width))
            return
        boundary = self.text.find(b' ')
        word = self.text if boundary < 0 else self.text[:boundary]
        first = self.origin == 0 and len(self.bits) == self.width-1
        edge = len(self.bits) + (0 if first else 4)
        if self.budget*5 >= self.width:
            # All positions can be programmed simultaneously.
            self.bits.extend(bytes(edge-len(self.bits)))
            self.bits.extend(_word(word[:20], False))
            self.text = self.text[min(20, len(word)):].lstrip()
            return
        # Split an unusually long word at a visible hyphen. Never change
        # a glyph's shape after its first column enters the display.
        limit = 5*self.budget-4
        n = min(len(word), (limit+1)//2)
        while True:
            chars = word if n == len(word) else word[:n]+b'-'
            small = _word(chars, True)
            if len(small) <= limit:
                break
            n -= 1
        self.text = self.text[n:].lstrip()
        glyphs = small
        at, rows, score = self._layout(small, edge)
        native = _word(chars, False)
        if len(native) <= limit and native != small:
            x, footprints, cost = self._layout(native, edge)
            if cost <= score+2:
                glyphs, at, rows = native, x, footprints
        self.bits.extend(bytes(at-len(self.bits)))
        self.bits.extend(glyphs)
        for i, offsets in enumerate(rows):
            j = (at+i)%5
            row = self.history[j]
            row.extend([at+d for d in offsets])
            self.history[j] = row[-self.budget:]

    def window(self, pos):
        pos -= self.origin
        if pos+self.width > len(self.bits):
            if self.done:
                return None
            # Discard passed columns in whole cells to preserve all phases.
            trim = pos//5*5
            if trim:
                self.origin += trim
                pos -= trim
                self.bits = self.bits[trim:]
                for row in self.history:
                    for i in range(len(row)):
                        row[i] -= trim
            self._next()
        return bytes(self.bits[pos:pos+self.width])


def _safe(text):
    return bytes(ord(c) if 32 <= ord(c) <= 126 else 63 for c in text.upper())


class Ticker:
    """A single weather item or headline. The caller handles UART drain time."""
    def __init__(self, config, scene, title, text):
        self.panel = panel = Panel(config)
        prefs = config.get('prefs', {})
        settings = config.get('settings', {}).get(str(scene), {})
        speed = max(1, min(20, int(prefs.get('speed', 16))))
        tempo = max(25, min(250, int(settings.get('tempo', 100))))
        rate = max(1, min(60, int(prefs.get('rate', 30))))
        self.cells = [32]*(panel.cols*panel.rows)
        self.start = panel.cols*(panel.rows-1)
        if panel.rows > 1:
            heading = _safe(title[:panel.cols])
            self.cells[:len(heading)] = list(heading)
        text = _safe(text[:220])
        self.pos = self.carry = 0
        if panel.capacity:
            self.strip = _Strip(text, panel)
            self.step = max(100000000//(speed*tempo), 1000000//rate)
        else:
            self.strip = b' '*(panel.cols-1) + text + b' '*panel.cols
            self.step = max(500000000//(speed*tempo), 1000000//rate)

    def frame(self):
        """Return (packet, ms to next frame) through the last blank column."""
        if self.panel.capacity:
            row = self.strip.window(self.pos)
            if row is None:
                return None
            for i in range(self.panel.cols):
                self.cells[self.start+i] = row[5*i:5*i+5]
        else:
            if self.pos+self.panel.cols > len(self.strip):
                return None
            self.cells[self.start:] = list(self.strip[self.pos:self.pos+self.panel.cols])
        self.pos += 1
        self.carry += self.step
        delay = self.carry//1000
        self.carry %= 1000
        return self.panel.paint(self.cells), delay
