"""Local session archive. Raw callbacks precede parsing; CSV mirrors LSL calls."""
import csv
import json
import math
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from importlib.metadata import version, PackageNotFoundError

from . import __version__


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def json_safe(obj):
    if isinstance(obj, dict):
        return {k: json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (tuple, list)):
        return [json_safe(v) for v in obj]
    if hasattr(obj, 'item'):
        return json_safe(obj.item())
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


class SessionRecorder:
    def __init__(self, root, label, serial, address, active, schemas):
        if not label or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in label):
            raise ValueError('Session label must contain only letters, digits, _ or -')
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
        self.path = Path(root).expanduser() / f'{stamp}_{label}'
        self.path.mkdir(parents=True, exist_ok=False)
        self.handles = []
        self.start = time.monotonic()
        self.offset = 0
        self.event_id = 0
        self.rows = {}
        self.closed = False
        packages = {}
        for name in ('numpy', 'scipy', 'pylsl', 'pyobjc-framework-IOBluetooth'):
            try:
                packages[name] = version(name)
            except PackageNotFoundError:
                packages[name] = None
        self.manifest = dict(format_version=1, software_version=__version__, label=label,
            serial=serial, address=address, started_utc=utc_now(), status='in_progress',
            python=sys.version, platform=platform.platform(), packages=packages,
            active_packet_ids=list(active), schemas=schemas,
            timestamp_method='Host LSL arrival approximation; device timestamp bytes retained; no clock mapping',
            raw_format='rx.bin concatenates exact RFCOMM callback bytes; events.jsonl records byte offsets and lengths',
            privacy='Local physiological data; do not commit or share without permission')
        self._manifest()
        try:
            self.raw = self._open('rx.bin', 'wb')
            self.events = self._open('events.jsonl', 'w')
            self.writers = {}
            for name, schema in schemas.items():
                f = self._open(name + '.csv', 'w')
                writer = csv.writer(f)
                writer.writerow(['event_id', 'host_lsl_s', 'host_elapsed_s', 'packet_sequence', 'device_time_hex', 'sample_in_packet', 'gap_before_packet', *schema['fields']])
                self.writers[name] = writer
                self.rows[name] = 0
            self.flush()
        except BaseException:
            for f in self.handles:
                f.close()
            raise

    def _open(self, name, mode):
        f = (self.path / name).open(mode, **({} if 'b' in mode else {'encoding':'utf-8', 'newline':''}))
        self.handles.append(f)
        return f

    def _manifest(self):
        tmp = self.path / 'manifest.tmp'
        tmp.write_text(json.dumps(json_safe(self.manifest), indent=2, allow_nan=False) + '\n', encoding='utf-8')
        tmp.replace(self.path / 'manifest.json')

    def elapsed(self):
        return time.monotonic() - self.start

    def event(self, kind, **fields):
        self.event_id += 1
        event = dict(event_id=self.event_id, kind=kind, elapsed_s=self.elapsed(), **fields)
        self.events.write(json.dumps(json_safe(event), allow_nan=False, separators=(',', ':')) + '\n')
        return self.event_id

    def rx(self, data, host_lsl_s):
        offset = self.offset
        self.raw.write(data)
        self.offset += len(data)
        return self.event('rx', offset=offset, length=len(data), host_lsl_s=host_lsl_s)

    def samples(self, name, values, timestamp, rate, seq=None, device_time_hex='', gap=False, **fields):
        eid = self.event('publish', stream=name, host_lsl_s=timestamp, rows=len(values),
                         packet_sequence=seq, device_time_hex=device_time_hex, gap=bool(gap), **fields)
        elapsed = self.elapsed()
        for i, row in enumerate(values):
            ts = timestamp - (len(values)-1-i)/rate if rate else timestamp
            self.writers[name].writerow([eid, f'{ts:.9f}', f'{elapsed:.9f}', '' if seq is None else seq,
                 device_time_hex, i, int(bool(gap) and i == 0), *row])
        self.rows[name] += len(values)

    def flush(self):
        for f in self.handles:
            f.flush()

    def close(self, status, **details):
        if self.closed:
            return
        self.closed = True
        try:
            self.event('session_end', status=status, **details)
            self.flush()
        finally:
            for f in self.handles:
                f.close()
        self.manifest.update(status=status, ended_utc=utc_now(), elapsed_s=self.elapsed(),
                             raw_bytes=self.offset, csv_rows=self.rows, **details)
        self._manifest()
