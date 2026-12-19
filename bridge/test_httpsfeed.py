"""Run the device's streaming HTTP and IPv4 DNS logic without public networks."""
import asyncio
import unittest
from unittest.mock import patch
import httpsfeed


class Tests(unittest.IsolatedAsyncioTestCase):
    async def decode(self, data, early=False):
        reader = asyncio.StreamReader()
        reader.feed_data(data)
        reader.feed_eof()
        out = bytearray()

        def consume(chunk):
            self.assertGreater(len(chunk), 0)
            self.assertLessEqual(len(chunk), 1024)
            out.extend(chunk)
            return early

        await httpsfeed.Response(reader).stream(consume)
        return out

    async def test_response(self):
        head = b'HTTP/1.1 200 OK\r\n'
        body = b'ABC' * 1800
        self.assertEqual(await self.decode(head+b'Content-Length: 5400\r\n\r\n'+body), body)
        self.assertEqual(await self.decode(head+b'Connection: close\r\n\r\n'+body), body)
        chunks = b'3;test=1\r\nabc\r\n1518\r\n'+body+b'\r\n0\r\n\r\n'
        self.assertEqual(await self.decode(head+b'Transfer-Encoding: chunked\r\n\r\n'+chunks), b'abc'+body)
        self.assertLessEqual(len(await self.decode(head+b'\r\n'+body, True)), 1024)
        for bad in (b'HTTP/1.0 301 Redirect\r\n\r\n', head+b'Content-Length: 4\r\n\r\na',
                    head+b'Content-Encoding: gzip\r\n\r\n', head+b'Transfer-Encoding: chunked\r\n\r\n1\r\n',
                    head+b'x'*5000, head+b'\r\n'+bytes(98305)):
            with self.assertRaises(ValueError):
                await self.decode(bad)

    def test_address(self):
        q = b'ab\x01\0\0\1\0\0\0\0\0\0\x04test\x03com\0\0\1\0\1'
        reply = b'ab\x81\x80\0\1\0\2' + q[8:]
        reply += b'\xc0\x0c\0\5\0\1\0\0\0\1\0\2\xc0\x0c'
        reply += b'\xc0\x0c\0\1\0\1\0\0\0\1\0\4\xc0\0\2\x20'
        self.assertEqual(httpsfeed._address(reply, q), '192.0.2.32')
        for packet in (reply[:-1], b'xy'+reply[2:], q, reply.replace(b'test', b'fake')):
            self.assertIsNone(httpsfeed._address(packet, q))

    async def test_retry_trust_groups(self):
        class Board:
            def ifconfig(self):
                return ('', '', '', '192.0.2.1')

        board = Board()
        board.wlan = board
        client = httpsfeed.Client(board)
        host = 'api.open-meteo.com'
        seen = []

        async def read(ip, name, path, consume, group):
            seen.append(group)
            if group == '0':
                raise OSError(-0x2700)
            if group == '1':
                raise ValueError('The certificate is not correctly signed by the trusted CA')
            return consume(b'done')

        chunks = []
        with patch.object(httpsfeed, 'resolve', return_value='192.0.2.51'), \
             patch.object(httpsfeed, 'context', lambda g: g), patch.object(httpsfeed, '_read', read):
            await client.fetch(host, '/test', chunks.append)
            await client.fetch(host, '/test', chunks.append)
            for name, path in (('unlisted.example', '/'), (host, '/bad\r\nHost: x'), (host, 'not-a-path')):
                with self.assertRaises(ValueError):
                    await client.fetch(name, path, chunks.append)
        self.assertEqual(chunks, [b'done', b'done'])
        self.assertEqual(seen, ['0', '1', '2', '2'])


if __name__ == '__main__':
    unittest.main()
