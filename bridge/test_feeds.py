"""Reproducible provider, cache and Wi-Fi tests without public network requests."""
import asyncio
import json
import unittest
from unittest.mock import patch

if __package__:
    from . import feeds
else:
    import feeds


WX = json.dumps({
    'current': {'temperature_2m': -2.5, 'weather_code': 65,
                'relative_humidity_2m': 74, 'wind_speed_10m': 12.5},
    'daily': {'temperature_2m_max': [11], 'temperature_2m_min': [-6],
              'precipitation_probability_max': [84]}
}).encode()
RSS = ('<rss><channel><title>Channel name</title><image><title>Logo</title></image>'
       '<item><title><![CDATA[Café — A &amp; B “Deal”]]></title></item>'
       '<item><title>News&#x1b;&#10;update &apos;today&apos;</title></item>'
       '<item><title>News update &apos;today&apos;</title></item>'
       '</channel></rss>').encode()
HN = json.dumps({'hits': [{'title': 'New story'}, {'title': 'New story'},
                          {'title': None}, {'title': 'x' * 256}]}).encode()


def config(queue=(9, 10), **kwargs):
    prefs = dict(online=True, wxlat='34.9335', wxlon='-81.0299', place='Rock Hill SC',
                 units='f', source='us')
    prefs.update(kwargs)
    return dict(queue=queue, prefs=prefs)


class Board:
    online = True

    def ip(self):
        return '192.168.0.42' if self.online else ''


class Tests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 0
        self.board = Board()
        self.calls = []
        self.failing = False
        self.engine = feeds.Feeds(self.board, self.fetch)
        self.engine.configure(config())
        ticks = patch.object(feeds, 'ticks_ms', lambda: self.now)
        clock = patch.object(feeds.clockface, 'now', return_value=1800000000)
        ticks.start()
        self.addCleanup(ticks.stop)
        self.clock = clock.start()
        self.addCleanup(clock.stop)

    async def fetch(self, host, path, consume):
        self.calls.append((host, path))
        if self.failing:
            raise OSError('network error')
        raw = {'api.open-meteo.com': WX, 'feeds.bbci.co.uk': RSS, 'hn.algolia.com': HN}[host]
        for i in range(0, len(raw), 7):
            if consume(raw[i:i + 7]):
                break
        await asyncio.sleep(0)

    async def test_providers(self):
        await self.engine._poll()
        self.assertIn('/v1/forecast?latitude=34.93&longitude=-81.03', self.calls[0][1])
        self.assertIn('temperature_unit=fahrenheit&wind_speed_unit=mph', self.calls[0][1])
        self.assertEqual(self.engine.get(9), dict(title='ROCK HILL SC', badge='-2F', stale=False,
                         items=['RAIN  HIGH 11  LOW -6  PRECIP 84%', 'WIND 13 MPH  HUMIDITY 74%  RAIN']))
        self.assertEqual(self.engine.get(10)['items'], ['CAFE - A & B "DEAL"', "NEWS UPDATE 'TODAY'"])
        self.assertEqual(self.engine.info(), {'weather': 'Live', 'news': 'Live'})
        self.engine.configure(config(units='c', source='hn'))
        self.assertIsNone(self.engine.get(9))
        self.assertIsNone(self.engine.get(10))
        await self.engine._poll()
        self.assertIn('temperature_unit=celsius&wind_speed_unit=kmh', self.calls[2][1])
        self.assertIn('13 KM/H', self.engine.get(9)['items'][1])
        self.assertEqual(self.engine.get(9)['badge'], '-2C')
        self.assertEqual(self.calls[3][0], 'hn.algolia.com')
        self.assertEqual(self.engine.get(10)['items'], ['NEW STORY', 'X' * 220])

    async def test_refresh_retry_and_age(self):
        await self.engine._poll()
        self.engine.configure(config())  # replay a show without polling again
        self.now = 299999
        await self.engine._poll()
        self.assertEqual(len(self.calls), 2)
        self.now += 1
        await self.engine._poll()
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(self.calls[-1], self.calls[1])
        self.now = 600000
        self.failing = True
        await self.engine._poll()
        self.assertEqual(len(self.calls), 5)
        self.assertTrue(self.engine.get(9)['stale'])
        self.assertTrue(self.engine.get(10)['stale'])
        self.assertEqual(self.engine.info()['weather'], 'Cached')
        self.now += 59999
        await self.engine._poll()
        self.assertEqual(len(self.calls), 5)
        self.now += 1
        await self.engine._poll()
        self.assertEqual(len(self.calls), 7)
        self.now = 1800000
        self.assertIsNone(self.engine.get(9))
        self.assertTrue(self.engine.get(10)['stale'])
        self.now = 2100000
        self.assertIsNone(self.engine.get(10))
        self.failing = False
        await self.engine._poll()
        self.assertEqual(self.engine.info(), {'weather': 'Live', 'news': 'Live'})

    async def test_no_wifi_or_clock(self):
        self.board.online = False
        await self.engine._poll()
        self.assertFalse(self.calls)
        self.assertEqual(self.engine.info()['weather'], 'No Wi-Fi')
        self.board.online = True
        self.clock.return_value = None
        await self.engine._poll()
        self.assertFalse(self.calls)
        self.assertEqual(self.engine.info()['weather'], 'Waiting for clock')
        self.clock.return_value = 1800000000
        await self.engine._poll()
        self.board.online = False
        await self.engine._poll()
        self.assertTrue(self.engine.get(10)['stale'])
        self.board.online = True
        await self.engine._poll()
        self.assertFalse(self.engine.get(10)['stale'])
        self.assertEqual(len(self.calls), 4)

    async def test_filter_and_disable(self):
        for cfg in (None, config(queue=(1, 2)), config(online=False),
                    config(wxlat='nan', source='https://example.com'), config(wxlon='204', source='')):
            self.engine.configure(cfg)
            await self.engine._poll()
            self.assertFalse(self.calls)
        for key, category in [('us', 'world/us_and_canada'), ('world', 'world'),
                              ('tech', 'technology'), ('science', 'science_and_environment')]:
            self.engine.configure(config(queue=[10], source=key))
            await self.engine._poll()
            self.assertEqual(self.calls[-1], ('feeds.bbci.co.uk', '/news/' + category + '/rss.xml'))
        self.assertEqual(len(self.calls), 4)
        self.engine.configure(None)
        self.assertIsNone(self.engine.get(10))
        self.assertEqual(self.engine.info(), {'weather': 'Off', 'news': 'Off'})

    async def test_cancel_superseded_results(self):
        async def switch(host, path, consume):
            self.engine.configure(None)
            consume(WX)

        self.engine.fetch = switch
        await self.engine._poll()
        self.assertIsNone(self.engine.get(9))
        self.assertFalse(self.engine.due)
        self.assertEqual(self.engine.info()['weather'], 'Off')

    async def test_oversize_errors(self):
        async def oversize(host, path, consume):
            for _ in range(6):
                consume(b'x' * 1024)

        for scene in (9, 10):
            with self.assertRaises(ValueError):
                await feeds._download(oversize, feeds._source(scene, config(source='hn')['prefs']))
        reader = feeds._RSS()
        reader.consume(b'<item><title>')
        reader.consume(b'x' * 1024)
        with self.assertRaises(ValueError):
            reader.consume(b'x')

    def test_fragmented_rss_and_early_stop(self):
        for step in (1, 2, 5, 11, 20, 33, 77, 1024):
            reader = feeds._RSS()
            for i in range(0, len(RSS), step):
                self.assertFalse(reader.consume(RSS[i:i+step]))
            self.assertEqual(reader.items, ['CAFE - A & B "DEAL"', "NEWS UPDATE 'TODAY'"])
        reader = feeds._RSS()
        self.assertTrue(reader.consume(b''.join(
            b'<item><title>Story %d</title></item>' % i for i in range(16))))
        self.assertEqual(len(reader.items), 12)
        self.assertEqual(reader.items[-1], 'STORY 11')
        for raw in ('ÖB&#27;R', '\x00\x7f\x1b\xff', '&#x9B;9', 'Ꙕ  🐾', '&#x10ffff;', '&#8472;'):
            self.assertTrue(all(32 <= ord(c) <= 126 for c in feeds._clean(raw)))


if __name__ == '__main__':
    unittest.main()
