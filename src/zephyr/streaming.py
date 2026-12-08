"""LSL publication of decoded Zephyr packets and derived metrics.

Moved verbatim from v0.6 stream_zephyr_metrics.py (Publisher). pylsl is imported
lazily so tests can substitute a fake module.
"""
import math
import time

from .protocol import SPECS, SUMMARY_FIELDS, Parser, decode_samples
from .processing.metrics import Metrics, METRIC_FIELDS


class Publisher:
    def __init__(self, serial, active=None, recorder=None):
        from pylsl import StreamInfo, StreamOutlet
        self.recorder = recorder
        self.parser = Parser()
        self.outlets = {}
        self.metrics = Metrics()
        self.unsupported_summary = 0
        active = set(SPECS) if active is None else set(active)
        self.stats = {k: dict(packets=0, samples=0, missing=0, duplicates=0, last=None) for k in active}
        self.replies = {}
        self.last_data = {}
        def outlet(name, kind, rate, fields, suffix):
            info = StreamInfo(name, kind, len(fields), rate, 'float32', serial + '-' + suffix)
            desc = info.desc()
            channels = desc.append_child('channels')
            for label, unit in fields:
                ch = channels.append_child('channel')
                ch.append_child_value('label', label)
                ch.append_child_value('type', kind)
                ch.append_child_value('unit', unit)
            desc.append_child_value('timestamp_method', 'host_packet_arrival_approximate' if rate else 'host_estimate_publish_time')
            print(f'LSL outlet: {name} | {rate:.3f} Hz', flush=True)
            return StreamOutlet(info)
        for key, (name, kind, rate, count, size, scale, unit) in SPECS.items():
            if key not in active:
                continue
            fields = SUMMARY_FIELDS if key == 0x2B else [(dict({0x22:'ECG1',0x21:'Respiration',0x24:'RtoR'})[key],unit)]
            self.outlets[key] = outlet(name, kind, rate, fields, name.removeprefix('Zephyr'))
        self.metric_outlet = outlet('ZephyrDerived', 'Metrics', 0, METRIC_FIELDS, 'Derived')

    def feed(self, data):
        from pylsl import local_clock
        if self.recorder:
            self.recorder.rx(data, local_clock())
        for msgid, payload, fin in self.parser.feed(data):
            if fin in (6, 0x15):
                self.replies[msgid] = fin
                continue
            if msgid not in self.outlets or fin != 3:
                continue
            stats = self.stats[msgid]
            seq = payload[0]
            gap = False
            if stats['last'] is not None:
                delta = (seq - stats['last']) % 256
                if delta == 0:
                    stats['duplicates'] += 1
                    continue
                stats['missing'] += delta - 1
                gap = delta != 1
            stats['last'] = seq
            try:
                values = decode_samples(msgid, payload)
            except ValueError:
                self.unsupported_summary += 1
                continue
            # Reset derived windows after a stall or a sequence discontinuity.
            gap |= time.monotonic() - self.last_data.get(msgid, -1e9) > 3
            self.metrics.feed(msgid, values, gap=gap)
            stamp = local_clock()
            self.outlets[msgid].push_chunk(values, timestamp=stamp)
            if self.recorder:
                self.recorder.samples(SPECS[msgid][0], values, stamp, SPECS[msgid][2],
                    seq=seq, device_time_hex=payload[1:9].hex(), gap=gap)
            stats['packets'] += 1
            stats['samples'] += len(values)
            self.last_data[msgid] = time.monotonic()

    def publish_metrics(self):
        now = time.monotonic()
        values = self.metrics.calculate(now-self.last_data.get(0x22,-1e9)<3,
                                        now-self.last_data.get(0x21,-1e9)<3)
        if self.recorder:
            from pylsl import local_clock
            stamp = local_clock()
            self.metric_outlet.push_sample(values, timestamp=stamp)
            self.recorder.samples("ZephyrDerived", [values], stamp, 0,
                ecg_fresh=now-self.last_data.get(0x22,-1e9)<3,
                resp_fresh=now-self.last_data.get(0x21,-1e9)<3,
                qrs=self.metrics.qrs_diagnostics, respiration=self.metrics.resp_diagnostics,
                coverage=self.metrics.resp_coverage)
        else:
            self.metric_outlet.push_sample(values)

    def report(self):
        parts = []
        for k, s in self.stats.items():
            age = time.monotonic() - self.last_data.get(k, -1e9)
            state = 'LIVE' if age < 3 else 'WAITING'
            parts.append(f"{SPECS[k][0]} {state}: {s['samples']} samples, {s['missing']} missing packets, {s['duplicates']} duplicates")
        d = self.metrics.qrs_diagnostics
        agreement = d.get('agreement', math.nan)
        quality = d.get('reason', 'warming up')
        print(' | '.join(parts) + f' | framing/CRC errors: {self.parser.errors} | unsupported summary: {self.unsupported_summary} | QRS agreement: {agreement:.1%} | HR quality: {quality}', flush=True)
        r = self.metrics.resp_diagnostics
        periods = ', '.join(f'{v:.2f}' for v in r.get('periods', [])) or '--'
        print(f"BR quality: {r.get('reason', 'waiting')} | continuous respiration: {r.get('seconds', 0):.1f} s | peaks: {r.get('peaks', 0)} | periods (s): {periods}", flush=True)
        print(f"BR method: {r.get('method', 'none')} | legacy: {r.get('legacy_rate', math.nan):.2f} ({r.get('legacy_reason', '--')}) | peak: {r.get('peak_rate', math.nan):.2f} | trough: {r.get('trough_rate', math.nan):.2f} | ACF: {r.get('acf_rate', math.nan):.2f} (r={r.get('acf_strength', 0):.2f}) | spectrum: {r.get('spectral_rate', math.nan):.2f} (concentration={r.get('spectral_concentration', 0):.2f})", flush=True)
        c = self.metrics.resp_coverage
        print(f"BR availability (post-warmup contiguous windows): legacy {c['legacy']}/{c['eligible']} | v0.5 {c['current']}/{c['eligible']} | recovered {c['recovered']} | lost {c['lost']} | all update calls {c['updates']}", flush=True)


def stream_schemas(active):
    """Per-stream field/unit schema written to the recording manifest (v0.6 main())."""
    schemas = {}
    for k in active:
        name, kind, rate, count, size, scale, unit = SPECS[k]
        fields = SUMMARY_FIELDS if k == 0x2B else [( {0x22:"ECG1", 0x21:"Respiration", 0x24:"RtoR"}[k], unit)]
        schemas[name] = dict(rate=rate, fields=[f[0] for f in fields], units=[f[1] for f in fields])
    schemas["ZephyrDerived"] = dict(rate=0, fields=[f[0] for f in METRIC_FIELDS], units=[f[1] for f in METRIC_FIELDS])
    return schemas
