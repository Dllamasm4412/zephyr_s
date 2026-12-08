"""Hardware-free archive and replay tests; fake LSL is not a transport test."""
import csv
import json
import math
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from zephyr.streaming import Publisher
from zephyr.protocol import SPECS, SUMMARY_FIELDS, command
from zephyr.processing.metrics import METRIC_FIELDS
from zephyr.recording import SessionRecorder
from zephyr.replay import replay


class Node:
    def __init__(self,*args): pass
    def desc(self): return self
    def append_child(self,*args): return self
    def append_child_value(self,*args): return self
    def push_chunk(self,*args,**kwargs): pass
    def push_sample(self,*args,**kwargs): pass


def schema():
    out = {}
    for mid,(name,_,rate,n,size,scale,unit) in SPECS.items():
        fields = SUMMARY_FIELDS if mid == 0x2B else [({0x22:'ECG1',0x21:'Respiration',0x24:'RtoR'}[mid],unit)]
        out[name] = dict(rate=rate, fields=[v[0] for v in fields],units=[v[1] for v in fields])
    out['ZephyrDerived'] = dict(rate=0,fields=[v[0] for v in METRIC_FIELDS],units=[v[1] for v in METRIC_FIELDS])
    return out


def packet(mid,seq):
    payload = bytearray(SPECS[mid][4]); payload[0]=seq; payload[1:9]=bytes.fromhex('ea070c0401020304')
    if mid in (0x22,0x21):
        n=SPECS[mid][3]; packed=sum((512+i%7) << (10*i) for i in range(n)); payload[9:]=packed.to_bytes(len(payload)-9,'little')
    elif mid == 0x24:
        payload[9:]=b''.join(v.to_bytes(2,'little',signed=True) for v in [800]*9+[-800]*9)
    else:
        payload[9]=3; payload[10:12]=(75).to_bytes(2,'little'); payload[12:14]=(120).to_bytes(2,'little'); payload[27]=100
    return command(mid,payload)


class TestArchive(unittest.TestCase):
    def build(self, root):
        r=SessionRecorder(root,'test','fake','fake',list(SPECS),schema())
        fake=types.SimpleNamespace(StreamInfo=Node,StreamOutlet=Node,local_clock=lambda:1000.0)
        with patch.dict(sys.modules,{'pylsl':fake}):
            p=Publisher('fake', recorder=r)
            first=packet(0x22,0)
            p.feed(first[:11]); p.feed(first[11:]+packet(0x21,0)+packet(0x24,0)+packet(0x2B,0))
            p.publish_metrics()
            p.feed(first+packet(0x22,2))  # duplicate and gap
            bad=bytearray(packet(0x22,3)); bad[-2]^=1
            p.feed(bytes(bad)+packet(0x22,4))
            p.publish_metrics()
        r.close('stopped',framing_crc_errors=p.parser.errors)
        return r.path, p

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as root:
            path,p=self.build(root)
            result=replay(path,path/'recomputed.csv')
            self.assertEqual(result['csv_rows']['ZephyrECG'],189)
            self.assertEqual(result['csv_rows']['ZephyrResp'],18)
            self.assertEqual(result['csv_rows']['ZephyrDerived'],2)
            self.assertEqual(result['derived_differing_events'],[])
            self.assertGreater(result['framing_crc_errors'],0)
            self.assertEqual(p.stats[0x22]['missing'],2)
            with (path/'ZephyrRtoR.csv').open() as f:
                self.assertEqual([float(r['RtoR']) for r in csv.DictReader(f)],[800]*9+[-800]*9)
            self.assertTrue((path/'recomputed.csv').exists())

    def test_finite_metrics_replayed(self):
        with tempfile.TemporaryDirectory() as root:
            r=SessionRecorder(root,'long','fake','fake',list(SPECS),schema())
            fake=types.SimpleNamespace(StreamInfo=Node,StreamOutlet=Node,local_clock=lambda:1000.0)
            # Simulate interleaved packets and metric updates over 66 seconds.
            timeline=[]
            for mid,period,n,rate in [(0x22,.252,63,250),(0x21,1.008,18,1000/56)]:
                for seq in range(int(66/period)):
                    payload=bytearray(SPECS[mid][4]); payload[0]=seq%256
                    packed=0
                    for i in range(n):
                        t=(seq*n+i)/rate
                        if mid==0x22:
                            phase=(t-.4+.4)%.8-.4
                            v=round(512+40*math.exp(-.5*(phase/.014)**2))
                        else:
                            v=round(512+30*math.sin(2*math.pi*.2*t))
                        packed |= v << (10*i)
                    payload[9:]=packed.to_bytes(len(payload)-9,'little')
                    timeline.append(((seq+1)*period,command(mid,payload)))
            timeline.extend((i+.1,None) for i in range(1,66))
            with patch.dict(sys.modules,{'pylsl':fake}):
                p=Publisher('fake',recorder=r)
                for _,data in sorted(timeline,key=lambda x:x[0]):
                    if data is None: p.publish_metrics()
                    else: p.feed(data)
            r.close('stopped',framing_crc_errors=p.parser.errors)
            result=replay(r.path)
            self.assertEqual(result['derived_differing_events'],[])
            with (r.path/'ZephyrDerived.csv').open() as f:
                row=list(csv.DictReader(f))[-1]
            self.assertAlmostEqual(float(row['ecg_hr']),75,delta=.5)
            self.assertAlmostEqual(float(row['waveform_resp_rate']),12,delta=.3)
            self.assertTrue(math.isfinite(float(row['ecg_rmssd_60s'])))

    def test_truncated_raw_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            path,_=self.build(root)
            raw=path/'rx.bin'; raw.write_bytes(raw.read_bytes()[:-1])
            with self.assertRaisesRegex(ValueError,'truncated'): replay(path)

    def test_changed_csv_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            path,_=self.build(root)
            f=path/'ZephyrECG.csv'; lines=f.read_text().splitlines(); fields=lines[1].split(','); fields[-1]='999'; lines[1]=','.join(fields); f.write_text('\n'.join(lines)+'\n')
            with self.assertRaisesRegex(ValueError,'Decoded value mismatch'): replay(path)

    def test_incomplete_and_unique(self):
        with tempfile.TemporaryDirectory() as root:
            a=SessionRecorder(root,'same','x','x',list(SPECS),schema())
            b=SessionRecorder(root,'same','x','x',list(SPECS),schema())
            self.assertNotEqual(a.path,b.path)
            with self.assertRaisesRegex(ValueError,'finalized'): replay(a.path)
            a.close('error'); b.close('error')
            self.assertEqual(json.loads((a.path/'manifest.json').read_text())['status'],'error')
            with self.assertRaises(ValueError): SessionRecorder(root,'../escape','x','x',[],{})

if __name__=='__main__': unittest.main()
