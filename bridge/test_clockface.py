"""Check standalone UART clocks, UTC offsets and NTP packet handling off-board."""
import json
from pathlib import Path
import shutil
import struct
import subprocess
import unittest
from unittest.mock import patch

if __package__:
    from . import clockface as c
else:
    import clockface as c


class Display:
    """Decode the wire bytes, including every intermediate programming operation."""
    def __init__(self, mapping):
        self.cells = [32]*40
        self.ram = {}
        self.mapping = mapping

    def send(self, data):
        it = iter(data)
        pos = 0
        for cmd in it:
            if cmd in (14, 15):
                continue
            if cmd == 22:
                pos = 0
            elif cmd == 27:
                pos = next(it)
            elif cmd == 24:
                code = next(it)
                assert code >= 246 and code not in self.cells, "overwrote a visible glyph"
                wire = bytes(next(it) for _ in range(5))
                rows = bytearray(7)
                for i, bit in enumerate(self.mapping):
                    if bit and wire[i//8] & (128 >> (i%8)):
                        rows[(bit-1)//5] |= 1 << ((bit-1)%5)
                self.ram[code] = list(rows)
            else:
                assert 32 <= cmd < 127 or cmd in self.ram
                self.cells[pos] = cmd
                pos += 1
        return [self.ram.get(v, v) for v in self.cells]


def config(profile='A', family='iee', layout='20x2', order='normal', cascade=True, tempo=100):
    return dict(output=dict(profile=profile, family=family, geometry=layout, rowOrder=order),
                prefs={'rate':'30'}, settings={'56':dict(tempo=tempo, cascade=cascade),
                                                 '5':dict(tempo=tempo)})


class Tests(unittest.TestCase):
    def test_offset_and_unsynced(self):
        with patch.object(c, '_millis', return_value=1704067200123):
            self.assertEqual(c.local_time({'timezone':-300}), (19,0,0,123))
            self.assertEqual(c.local_time({'timezone':345}), (5,45,0,123))
            self.assertEqual(c.now(), 1704067200)
        with patch.object(c, '_millis', return_value=0):
            self.assertIsNone(c.local_time({}))
            self.assertIsNone(c.now())
            for family in ('iee','matrix'):
                face = c.Clock(56, config(family=family))
                self.assertIn(b'TIME SYNC NEEDED', face.frame())
                self.assertFalse(face.frame())

    def test_ntp(self):
        nonce = b'01234567'
        with patch.object(c, 'set_time', return_value=True) as set_time:
            for epoch in [1797609600, 2208988800]:
                packet = bytearray(48)
                packet[0:2] = bytes((36,1))
                packet[24:32] = nonce
                packet[40:] = struct.pack('>II',(epoch + 2208988800) % (1 << 32), 1 << 31)
                self.assertFalse(c._ntp_reply(packet[:47],nonce))
                self.assertFalse(c._ntp_reply(packet,b'not-this'))
                self.assertTrue(c._ntp_reply(packet,nonce))
                set_time.assert_called_with(epoch,500)
                packet[1] = 0
                self.assertFalse(c._ntp_reply(packet,nonce))

    def test_all_modes(self):
        for profile in ('A', 'B'):
            for scene in (5,56):
                for cascade in (True,False):
                    face = c.Clock(scene,config(profile=profile, cascade=cascade))
                    disp = Display(face.mapping)
                    with patch.object(c, 'local_time') as sample:
                        for hour in range(24):
                            for sec in (59,0,1):
                                for ms in range(0,1000,40):
                                    sample.return_value = (hour,59 if sec == 59 else 0,sec,ms)
                                    packet = face.frame()
                                    self.assertLess(len(packet),512)
                                    disp.send(packet)

    def test_text(self):
        for name, layout, prefix in [('matrix','20x4',b'\xfeR\xfeK\xfeT'),
                                     ('noritake','40x2',b'\x11\x16\x18'),
                                     ('ansi','16x1',b'\x1b[?7l'),
                                     ('epson110','20x2',b'\x1f\x01\x1fC\0\x1b%\0'),
                                     ('epson210','20x2',b'\x1f\x01\x1b%\0\x1f$')]:
            face = c.Clock(5,config(family=name,layout=layout,order='reverse'))
            with patch.object(c, 'local_time') as sample:
                sample.return_value = (14,23,59,5)
                data = face.frame()
                self.assertTrue(data.startswith(prefix))
                self.assertIn(b'14:23:59',data)
                self.assertFalse(face.frame())
                sample.return_value = (14,24,0,9)
                self.assertTrue(face.frame().endswith(b'4:00'))

    @unittest.skipUnless(shutil.which('node'), 'browser parity needs Node.js')
    def test_browser_parity(self):
        # Get reference rasters from the actual Phosphor browser implementations.
        script = r"""
        const html=require('fs').readFileSync('Phosphor.html','utf8');
        const code=html.slice(html.indexOf('const clockSegments='), html.indexOf('let stream,ac,fft,data;'));
        const render=new Function('settings','option','clamp','min','max','cos','round','abs',code+';return [clock,flipClock]');
        const references=[];
        for(const cascade of [true,false])for(const tempo of [100,175]){
          const clocks=render({56:{cascade}},()=>tempo,x=>Math.min(1,Math.max(0,x)),Math.min,Math.max,Math.cos,Math.round,Math.abs);
          for(const [n,fn] of clocks.entries()){
            const samples=[];
            for(const [hour,minute,sec] of [[0,0,0],[10,0,0],[11,9,19],[12,34,56],[23,59,0],[12,10,0]]){
              for(let ms=0;ms<1000;ms+=23){
                const cells=Array(40).fill(32);
                const dot=(x,y)=>{
                  const i=(y/7|0)*20+(x/5|0);
                  if(cells[i]===32)cells[i]=Array(7).fill(0);
                  cells[i][y%7]|=1<<(x%5);
                };
                const print=(i,s)=>{for(const ch of s)cells[i++]=ch.charCodeAt(0)};
                const stamp=new Date(2026,0,1,hour,minute,sec,ms);if(n)fn(dot,stamp);else fn(dot,print,stamp);
                samples.push([[hour,minute,sec,ms],cells]);
              }
            }
            references.push([cascade,tempo,n?56:5,samples]);
          }
        }
        console.log(JSON.stringify(references))
        """
        refs = json.loads(subprocess.check_output(['node', '-e', script],
                          cwd=Path(__file__).resolve().parents[1]))
        for cascade, tempo, scene, samples in refs:
            for profile, order in [('A','normal'),('B','reverse')]:
                face = c.Clock(scene,config(profile, order=order, cascade=cascade, tempo=tempo))
                disp = Display(face.mapping)
                with patch.object(c,'local_time') as sample:
                    for when, cells in samples:
                        sample.return_value = when
                        if order == 'reverse':
                            cells = cells[20:] + cells[:20]
                        self.assertEqual(disp.send(face.frame()), cells, (scene, when, profile))


if __name__ == '__main__':
    unittest.main()
