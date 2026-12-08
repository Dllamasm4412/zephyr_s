"""Run without a physical sensor: python -m pytest tests/test_zephyr_metrics_offline.py."""
import math
import re
import unittest
from pathlib import Path
import numpy as np
from zephyr.protocol import Parser, command, decode_samples, crc8
from zephyr.processing.metrics import Metrics, ecg_metrics, resp_metrics, valid_rr, ECG_RATE, RESP_RATE


class TestZephyr(unittest.TestCase):
    def test_commands(self):
        self.assertEqual(command(0x16, b'\x01').hex(), '021601015e03')
        self.assertEqual(command(0x23).hex(), '0223000003')
        self.assertEqual(command(0xBD, b'\x01\x00')[2:5], b'\x02\x01\x00')
        self.assertEqual(command(0xBD, b'\x00\x00')[2:5], b'\x02\x00\x00')

    def test_rr(self):
        intervals = [800]*6 + [-800]*6 + [810]*6
        payload = bytes(9) + b''.join(v.to_bytes(2, 'little', signed=True) for v in intervals)
        self.assertEqual([x[0] for x in decode_samples(0x24, payload)], intervals)
        packet = command(0x24, payload)
        parser = Parser()
        self.assertEqual(list(parser.feed(packet[:11])), [])
        self.assertEqual(list(parser.feed(packet[11:] + packet)), [(0x24,payload,3)]*2)

    def test_crc(self):
        frame = bytearray(command(0x24, bytes(45)))
        frame[-2] ^= 1
        p = Parser()
        self.assertEqual(list(p.feed(frame)), [])
        self.assertGreater(p.errors, 0)

    def test_summary(self):
        for version, conf, hrv, status in [(2,34,35,56),(3,27,28,32)]:
            b = bytearray(71)
            b[9] = version
            b[10:12] = (75).to_bytes(2,'little')
            b[12:14] = (123).to_bytes(2,'little')
            b[conf] = 98
            b[hrv:hrv+2] = (42).to_bytes(2,'little')
            b[status:status+2] = (1<<5).to_bytes(2,'little')
            if version == 2:
                b[29] = 90
            row = decode_samples(0x2B,b)[0]
            self.assertAlmostEqual(row[1],12.3)
            self.assertEqual(row[0],75)
            self.assertEqual(row[2:4],[42,98])
            self.assertEqual(row[5:9],[0,1,0,version])
            if version == 3:
                self.assertTrue(math.isnan(row[4]))
            else:
                self.assertEqual(row[4],90)
            b[10:12] = b'\xff\xff'
            self.assertTrue(math.isnan(decode_samples(0x2B,b)[0][0]))
        with self.assertRaises(ValueError):
            decode_samples(0x2B,bytes(71))

    def test_waveform_metrics(self):
        t = np.arange(60*250)/250
        x = np.zeros_like(t)
        for beat in np.arange(.6,60,.8):
            x += np.exp(-.5*((t-beat)/.014)**2)
        x += .1*np.sin(2*np.pi*.2*t)
        hr, rmssd, sdnn, count = ecg_metrics(x)
        self.assertAlmostEqual(hr,75,places=1)
        self.assertLess(rmssd,1)
        self.assertLess(sdnn,1)
        self.assertGreater(count,60)
        self.assertTrue(math.isnan(ecg_metrics(x[:2500])[0]))
        self.assertTrue(math.isnan(ecg_metrics(x[:5000])[1]))
        t = np.arange(round(45*RESP_RATE))/RESP_RATE
        br = resp_metrics(30*np.sin(2*np.pi*.2*t))
        self.assertAlmostEqual(br,12,delta=.2)
        self.assertTrue(math.isnan(resp_metrics(np.zeros_like(t))))
        self.assertFalse(valid_rr([.8,.8,1.6,.8]))

    def test_gaps(self):
        m = Metrics()
        m.feed(0x22, [[1.0]]*3000)
        self.assertEqual(len(m.ecg),3000)
        m.feed(0x22, [[2.0]]*63,gap=True)
        self.assertEqual(len(m.ecg),63)
        m.feed(0x22,[[math.nan],[1.]])
        self.assertEqual(len(m.ecg),1)
        self.assertTrue(math.isnan(m.calculate(ecg_fresh=False)[0]))
        self.assertEqual(len(m.ecg),0)

    def test_existing_capture_if_available(self):
        p = Path(__file__).parent / 'fixtures' / 'private' / 'Pasted text(1).txt'
        if not p.exists():
            self.skipTest('Original user capture not bundled for privacy')
        frames = [bytes.fromhex(s) for s in re.findall(r'RX \[93 bytes\]: ([0-9a-f ]+)',p.read_text())]
        self.assertEqual(len(frames),79)
        parser = Parser()
        packets = list(parser.feed(b''.join(frames)))
        self.assertEqual(len(packets),79)
        self.assertEqual(parser.errors,0)
        self.assertEqual([p[1][0] for p in packets],list(range(79)))
        x = [v[0] for mid,payload,_ in packets for v in decode_samples(mid,payload)]
        self.assertEqual(len(x),4977)
        self.assertTrue(np.isfinite(x).all())
        print(f'Historical capture: {len(x)} samples; exploratory HR {ecg_metrics(x)[0]:.1f} bpm')

if __name__ == '__main__':
    unittest.main()
