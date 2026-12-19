"""Small verified HTTPS client for fixed providers and firmware releases. No HTTP fallback."""
import asyncio
import gc
import os
import socket
import ssl
import struct
import sys

try:
    from . import slots
except ImportError:
    import slots

_MICRO = sys.implementation.name == 'micropython'
_GROUPS = {
    'macsboost.github.io': '0123',
    'api.open-meteo.com': '0123',
    'feeds.bbci.co.uk': '1023',
    'hn.algolia.com': '0213',
}
_BODY_LIMIT = 98304


def _name_end(packet, pos):
    while pos < len(packet):
        length = packet[pos]
        if length & 192 == 192:
            return pos + 2
        if length > 63:
            break
        pos += length + 1
        if not length:
            return pos
    raise ValueError('bad DNS response')


def _address(data, query):
    # Only inspect A records in the answer section. The original hostname is
    # always used for TLS verification even when the name is an alias.
    if (len(data) < len(query) or data[:2] != query[:2] or data[2] & 0xfa != 128 or
            data[3] & 15 or data[4:6] != b'\0\1' or data[12:len(query)] != query[12:]):
        return None
    pos = len(query)
    for _ in range(min(32, data[6] * 256 + data[7])):
        pos = _name_end(data, pos)
        if pos + 10 > len(data):
            break
        size = data[pos+8] * 256 + data[pos+9]
        if data[pos:pos+4] == b'\0\1\0\1' and size == 4 and pos + 14 <= len(data):
            return '.'.join(str(n) for n in data[pos+10:pos+14])
        pos += 10 + size
    return None


async def resolve(host, server):
    # MicroPython getaddrinfo blocks the whole event loop on a DNS timeout.
    # Query the DHCP-provided IPv4 resolver with a nonblocking UDP socket.
    if not server or server == '0.0.0.0':
        raise OSError('no DNS resolver')
    q = os.urandom(2) + b'\1\0\0\1\0\0\0\0\0\0'
    for part in host.split('.'):
        q += bytes((len(part),)) + part.encode()
    q += b'\0\0\1\0\1'
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.setblocking(False)
        for _ in range(2):
            s.sendto(q, (server, 53))
            for _ in range(50):
                await asyncio.sleep(.04)
                try:
                    data, src = s.recvfrom(1024)
                except OSError:
                    continue
                if src == (server, 53):
                    ip = _address(data, q)
                    if ip:
                        return ip
        raise OSError('DNS failed')
    finally:
        s.close()


def context(group):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.verify_mode = ssl.CERT_REQUIRED
    if not _MICRO:
        ctx.check_hostname = True
    # mbedTLS appends one DER root per call. Load small groups in turn to
    # leave heap for handshake buffers and the VFD player on non-PSRAM boards.
    with open(slots.asset('ca' + group + '.bin'), 'rb') as f:
        while True:
            size = f.read(2)
            if not size:
                break
            der = f.read(struct.unpack('<H', size)[0])
            ctx.load_verify_locations(cadata=der)
    return ctx


class Response:
    def __init__(self, reader, limit=_BODY_LIMIT):
        self.limit = limit
        self.reader = reader
        self.buf = b''
        self.total = 0

    async def line(self):
        while True:
            i = self.buf.find(b'\r\n')
            if i >= 0:
                data, self.buf = self.buf[:i], self.buf[i+2:]
                return data
            if len(self.buf) > 2048:
                raise ValueError('large HTTP line')
            data = await self.reader.read(512)
            if not data:
                raise ValueError('truncated HTTP response')
            self.buf += data

    async def body(self, length, consume):
        while length is None or length > 0:
            size = 1024 if length is None else min(length, 1024)
            if self.buf:
                data, self.buf = self.buf[:size], self.buf[size:]
            else:
                data = await self.reader.read(size)
            if not data:
                if length is not None:
                    raise ValueError('short HTTP body')
                return False
            self.total += len(data)
            if self.total > self.limit:
                raise ValueError('large HTTP body')
            if consume(data):
                return True
            if length is not None:
                length -= len(data)
            await asyncio.sleep(0)
        return False

    async def stream(self, consume):
        status = (await self.line()).split()
        if len(status) < 2 or status[1] != b'200':
            raise ValueError('feed HTTP error')
        length = None
        chunked = False
        size = 0
        while True:
            line = await self.line()
            if not line:
                break
            size += len(line) + 2
            if size > 16384:
                raise ValueError('large headers')
            k, val = line.split(b':', 1)
            val = val.strip().lower()
            k = k.lower()
            if k == b'content-encoding' and val != b'identity':
                raise ValueError('unsupported encoding')
            if k == b'transfer-encoding':
                if val != b'chunked':
                    raise ValueError('unknown transfer')
                chunked = True
            if k == b'content-length':
                length = int(val)
                if length < 0:
                    raise ValueError('negative length')
        if not chunked:
            await self.body(length, consume)
            return
        while True:
            length = int((await self.line()).split(b';', 1)[0], 16)
            if length < 0:
                raise ValueError('negative chunk')
            if length == 0 or await self.body(length, consume):
                return
            if await self.line():
                raise ValueError('bad chunk')


async def _read(ip, host, path, consume, ctx):
    reader, writer = await asyncio.open_connection(ip, 443, ssl=ctx, server_hostname=host)
    try:
        request = ('GET ' + path + ' HTTP/1.1\r\nHost: ' + host +
                   '\r\nUser-Agent: Phosphor-VFD/3.5\r\nAccept-Encoding: identity\r\nConnection: close\r\n\r\n')
        writer.write(request.encode())
        await writer.drain()
        limit = 192 * 1024 if host == "macsboost.github.io" else _BODY_LIMIT
        await Response(reader, limit).stream(consume)
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except OSError:
            pass


class Client:
    def __init__(self, board):
        self.board = board
        self.order = _GROUPS.copy()
        self.lock = asyncio.Lock()

    async def fetch(self, host, path, consume):
        # A single TLS context at a time on boards without PSRAM.
        async with self.lock:
            await self._fetch(host, path, consume)

    async def _fetch(self, host, path, consume):
        if (host not in self.order or not path.startswith('/') or len(path) > 1024
                or any(ord(c) < 33 or ord(c) > 126 for c in path)):
            raise ValueError('unknown feed')
        ip = await resolve(host, self.board.wlan.ifconfig()[3])
        try:
            for group in self.order[host]:
                gc.collect()
                try:
                    await asyncio.wait_for(_read(ip, host, path, consume, context(group)),
                                           50 if host == "macsboost.github.io" else 18)
                except ValueError as exc:
                    if 'not correctly signed by the trusted CA' in str(exc):
                        continue
                    raise
                except OSError as exc:
                    # Only try another root group for certificate validation
                    # failures. Never retry after delivering response data.
                    if exc.args and exc.args[0] in (-0x2700, 1) and (
                            exc.args[0] == -0x2700 or 'CERTIFICATE_VERIFY_FAILED' in str(exc)):
                        continue
                    raise
                self.order[host] = group + self.order[host].replace(group, '')
                return
            raise OSError('no trusted certificate path')
        finally:
            gc.collect()
