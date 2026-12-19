"""Live weather and headlines for the standalone player. Keep data in RAM."""
import asyncio
import json
from math import floor, isfinite
try:
    from . import clockface
except ImportError:
    import clockface

try:
    from time import ticks_ms, ticks_add, ticks_diff
except ImportError:  # Host tests.
    from time import monotonic
    ticks_ms = lambda: int(monotonic() * 1000)
    ticks_add = lambda t, dt: t + dt
    ticks_diff = lambda t, old: t - old

_INTERVAL = {9: 600000, 10: 300000}
_RETRY = 60000
_EXPIRE = 1800000
_BBC = {
    'us': ('BBC US', 'world/us_and_canada'),
    'world': ('BBC WORLD', 'world'),
    'tech': ('BBC TECH', 'technology'),
    'science': ('BBC SCI', 'science_and_environment'),
}
_ENTITIES = {'amp': '&', 'lt': '<', 'gt': '>', 'apos': "'", 'quot': '"',
             'nbsp': ' ', 'ndash': '-', 'mdash': '-', 'hellip': '...'}
_FOLD = {'‘': "'", '’': "'", '“': '"', '”': '"', '–': '-', '—': '-',
         '…': '...', 'ß': 'SS', '£': 'GBP', '€': 'EUR', '\xa0': ' '}
# Fold Latin-1 uppercase and lowercase pairs (0xC0-FF) to their ASCII base.
_ASCII = 'AAAAAAACEEEEIIIIDNOOOOOXOUUUUYTS'


def _entity(name):
    if name.startswith('#'):
        try:
            n = int(name[2:], 16) if name[1:2] == 'x' else int(name[1:])
            if 0 <= n <= 0x10ffff and not 0xd800 <= n <= 0xdfff:
                return chr(n)
        except ValueError:
            pass
    return _ENTITIES.get(name, '?')


def _clean(text):
    """Decode common XML/HTML entities. No feed byte can become a UART command."""
    out = bytearray()
    start = 0
    while start < len(text) and len(out) < 220:
        ch = text[start]
        start += 1
        if ch == '&':
            end = text.find(';', start, start + 11)
            if end > start:
                ch = _entity(text[start:end].lower())
                start = end + 1
        ch = _FOLD.get(ch, ch)
        for letter in ch:
            n = ord(letter)
            if n < 33 or 127 <= n <= 159:
                if out and out[-1] != 32:
                    out.append(32)
            elif 0x300 <= n <= 0x36f:
                continue
            elif 192 <= n <= 255 and n not in (247, 255):
                out.append(ord(_ASCII[n & 31]))
            elif 97 <= n <= 122:
                out.append(n - 32)
            else:
                out.append(n if n < 127 else 63)
    return out[:220].decode().strip()


def _source(scene, prefs):
    """Only locally defined hosts, paths and fields may reach the transport."""
    if scene == 9:
        lat, lon = float(prefs['wxlat']), float(prefs['wxlon'])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError('invalid coordinates')
        metric = prefs.get('units') == 'c'
        path = ('/v1/forecast?latitude=%.2f&longitude=%.2f&timezone=auto&forecast_days=1'
                '&current=temperature_2m,weather_code,relative_humidity_2m,wind_speed_10m'
                '&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max'
                '&temperature_unit=%s&wind_speed_unit=%s' %
                (lat, lon, 'celsius' if metric else 'fahrenheit', 'kmh' if metric else 'mph'))
        place = prefs.get('place')
        label = _clean(place[:64])[:13] if isinstance(place, str) else ''
        return 'api.open-meteo.com', path, label or 'LOCAL', metric
    key = prefs.get('source', 'us')
    if key == 'hn':
        return ('hn.algolia.com', '/api/v1/search?tags=front_page&hitsPerPage=12'
                '&attributesToRetrieve=title&attributesToHighlight=none', 'HACKER NEWS', False)
    title, category = _BBC[key]
    return 'feeds.bbci.co.uk', '/news/' + category + '/rss.xml', title, False


def _number(value):
    if type(value) not in (int, float) or not isfinite(value) or abs(value) > 1000:
        raise ValueError('missing weather reading')
    return floor(value + .5)


def _weather(data, metric):
    current, daily = data['current'], data['daily']
    code = _number(current['weather_code'])
    for limit, condition in ((0, 'CLEAR'), (1, 'MAINLY CLEAR'), (2, 'PARTLY CLOUDY'),
                             (3, 'OVERCAST'), (48, 'FOG'), (55, 'DRIZZLE'),
                             (57, 'FREEZING DRIZZLE'), (65, 'RAIN'), (67, 'FREEZING RAIN'),
                             (77, 'SNOW'), (82, 'SHOWERS'), (86, 'SNOW SHOWERS'),
                             (99, 'THUNDERSTORMS')):
        if 0 <= code <= limit:
            break
    else:
        raise ValueError('invalid weather code')
    temp = str(_number(current['temperature_2m'])) + ('C' if metric else 'F')
    forecast = '%s  HIGH %d  LOW %d' % (condition, _number(daily['temperature_2m_max'][0]),
                                       _number(daily['temperature_2m_min'][0]))
    rain = daily.get('precipitation_probability_max')
    if rain and rain[0] is not None:
        forecast += '  PRECIP %d%%' % _number(rain[0])
    details = 'WIND %d %s  HUMIDITY %d%%  %s' % (
        _number(current['wind_speed_10m']), 'KM/H' if metric else 'MPH',
        _number(current['relative_humidity_2m']), condition)
    return temp, [forecast, details]


def _add(items, raw):
    if isinstance(raw, str):
        title = _clean(raw)
        if title and title not in items:
            items.append(title)


class _RSS:
    """Read just BBC item titles, even when tags and UTF-8 cross TLS reads."""
    _tags = (b'<item>', b'<title>', b'</title>')

    def __init__(self):
        self.tail = b''
        self.stage = 0
        self.items = []

    def consume(self, chunk):
        buf = self.tail + bytes(chunk)
        pos = 0
        while len(self.items) < 12:
            tag = self._tags[self.stage]
            end = buf.find(tag, pos)
            if end == -1:
                # Retain either a split tag or the unfinished title only.
                if self.stage != 2:
                    pos = max(pos, len(buf) - len(tag) + 1)
                if len(buf) - pos > 1024:
                    raise ValueError('oversize RSS title')
                self.tail = buf[pos:]
                return False
            if self.stage == 2:
                title = buf[pos:end].strip()
                if title.startswith(b'<![CDATA[') and title.endswith(b']]>'):
                    title = title[9:-3]
                _add(self.items, title.decode())
            pos = end + len(tag)
            self.stage = (self.stage + 1) % 3
        return True


async def _download(fetch, source):
    host, path, title, metric = source
    badge = ''
    if host == 'feeds.bbci.co.uk':
        parser = _RSS()
        await fetch(host, path, parser.consume)
        items = parser.items
    else:
        # One forecast day or twelve title-only hits. Parse only after the
        # transport has released the TLS connection and its working buffers.
        raw = bytearray()
        limit = 2048 if host == 'api.open-meteo.com' else 4096

        def consume(chunk):
            if len(raw) + len(chunk) > limit:
                raise ValueError('oversize feed response')
            raw.extend(chunk)
            return False

        await fetch(host, path, consume)
        data = json.loads(raw)
        if host == 'api.open-meteo.com':
            badge, items = _weather(data, metric)
        else:
            items = []
            for hit in data['hits']:
                _add(items, hit.get('title'))
                if len(items) == 12:
                    break
    if not items:
        raise ValueError('empty feed')
    return {'title': title, 'badge': badge, 'items': items, 'stale': False}


class Feeds:
    """One bounded request at a time, independent of playlist and UART timing."""
    def __init__(self, board, fetch):
        self.board = board
        self.fetch = fetch
        self.targets = {}
        self.invalid = {}
        self.cache = {}
        self.due = {}
        self.busy = None

    def configure(self, config):
        # Never keep the whole playlist in the feed task. Preserve an unchanged
        # feed across a live takeover, discard old results on a location change.
        targets, invalid = {}, {}
        if config and config['prefs'].get('online') is True:
            for scene in _INTERVAL:
                if scene in config['queue']:
                    try:
                        targets[scene] = _source(scene, config['prefs'])
                    except (ValueError, KeyError, TypeError, OverflowError):
                        invalid[scene] = 'Check location' if scene == 9 else 'Check source'
        for scene in _INTERVAL:
            if targets.get(scene) != self.targets.get(scene):
                self.cache.pop(scene, None)
                self.due.pop(scene, None)
            elif scene in targets:
                targets[scene] = self.targets[scene]
        self.targets, self.invalid = targets, invalid

    def get(self, scene):
        saved = self.cache.get(scene)
        if saved:
            stamp, result = saved
            age = ticks_diff(ticks_ms(), stamp)
            if age < 0 or age >= _EXPIRE:
                del self.cache[scene]
                return None
            if not self.board.ip() or age >= _INTERVAL[scene]:
                result['stale'] = True
            return result
        return None

    def _state(self, scene):
        if scene not in self.targets:
            return self.invalid.get(scene, 'Off')
        result = self.get(scene)
        if self.busy == scene:
            return 'Updating'
        if result:
            return 'Cached' if result['stale'] else 'Live'
        if not self.board.ip():
            return 'No Wi-Fi'
        if not clockface.now():
            return 'Waiting for clock'
        return 'Retrying' if scene in self.due else 'Waiting'

    def info(self):
        return {'weather': self._state(9), 'news': self._state(10)}

    async def _poll(self):
        for scene in _INTERVAL:
            target = self.targets.get(scene)
            if not target:
                continue
            self.get(scene)  # Expire old headlines even through long outages.
            if not self.board.ip() or not clockface.now():
                self.due.pop(scene, None)
                continue
            if scene in self.due and ticks_diff(ticks_ms(), self.due[scene]) < 0:
                continue
            self.busy = scene
            try:
                result = await _download(self.fetch, target)
                if target is self.targets.get(scene):
                    now = ticks_ms()
                    self.cache[scene] = now, result
                    self.due[scene] = ticks_add(now, _INTERVAL[scene])
            except Exception:
                if target is self.targets.get(scene):
                    self.due[scene] = ticks_add(ticks_ms(), _RETRY)
                    if scene in self.cache:
                        self.cache[scene][1]['stale'] = True
            finally:
                self.busy = None
            await asyncio.sleep(0)

    async def run(self):
        while True:
            await self._poll()
            await asyncio.sleep(1)
