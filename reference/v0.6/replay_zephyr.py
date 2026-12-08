"""Verify a stopped session and recompute metrics offline without Bluetooth or LSL."""
import argparse
import csv
import json
import math
from collections import deque
from pathlib import Path

import numpy as np
from stream_zephyr_metrics import Parser, SPECS, decode_samples
from zephyr_metrics import Metrics, METRIC_FIELDS


def replay(path, output=None):
    path = Path(path)
    manifest = json.loads((path / 'manifest.json').read_text())
    if manifest['format_version'] != 1 or manifest['status'] not in ('stopped', 'stopped_with_warnings'):
        raise ValueError('Replay verification requires a finalized recording. Preserve incomplete archives for recovery.')
    schemas = manifest['schemas']
    active = set(manifest['active_packet_ids'])
    parser = Parser()
    metrics = Metrics()
    pending = deque()
    last = {}
    count = dict.fromkeys(schemas, 0)
    errors = []
    raw_offset = 0
    previous_id = 0
    recomputed = []
    handles = {}
    try:
        for name in schemas:
            handles[name] = (path / (name + '.csv')).open(newline='', encoding='utf-8')
        readers = {k: csv.DictReader(f) for k, f in handles.items()}
        with (path / 'rx.bin').open('rb') as raw, (path / 'events.jsonl').open(encoding='utf-8') as events:
            for line in events:
                event = json.loads(line)
                eid = event['event_id']
                if eid != previous_id + 1:
                    raise ValueError('Event ID discontinuity')
                previous_id = eid
                if event['kind'] == 'rx':
                    if event['offset'] != raw_offset:
                        raise ValueError('Raw offset discontinuity')
                    data = raw.read(event['length'])
                    if len(data) != event['length']:
                        raise ValueError('Raw archive truncated')
                    raw_offset += len(data)
                    for mid, payload, end in parser.feed(data):
                        if end != 3 or mid not in active:
                            continue
                        seq = payload[0]
                        if last.get(mid) == seq:
                            continue
                        last[mid] = seq
                        try:
                            values = decode_samples(mid, payload)
                        except ValueError:
                            continue
                        pending.append((mid, payload, values))
                elif event['kind'] == 'publish':
                    name = event['stream']
                    if name == 'ZephyrDerived':
                        values = [metrics.calculate(event['ecg_fresh'], event['resp_fresh'])]
                        recomputed.append([eid, event['host_lsl_s'], *values[0]])
                    else:
                        if not pending:
                            raise ValueError(f'No raw packet for published event {eid}')
                        mid, payload, values = pending.popleft()
                        if (SPECS[mid][0] != name or payload[0] != event['packet_sequence']
                                or payload[1:9].hex() != event['device_time_hex']):
                            raise ValueError(f'Raw/publish mismatch at event {eid}')
                        metrics.feed(mid, values, gap=event['gap'])
                    if len(values) != event['rows']:
                        raise ValueError(f'Row count mismatch at event {eid}')
                    for i, values_row in enumerate(values):
                        row = next(readers[name], None)
                        if row is None or int(row['event_id']) != eid or int(row['sample_in_packet']) != i:
                            raise ValueError(f'Missing/reordered CSV row at event {eid}')
                        expected_time = event['host_lsl_s'] - (len(values)-1-i)/schemas[name]['rate'] if schemas[name]['rate'] else event['host_lsl_s']
                        if not math.isclose(float(row['host_lsl_s']), expected_time, rel_tol=0, abs_tol=1e-7):
                            raise ValueError(f'Timestamp mismatch at event {eid}')
                        if row['device_time_hex'] != event['device_time_hex'] or row['packet_sequence'] != ('' if event['packet_sequence'] is None else str(event['packet_sequence'])) or int(row['gap_before_packet']) != int(event['gap'] and i==0):
                            raise ValueError(f'Packet metadata mismatch at event {eid}')
                        saved = [float(row[k]) for k in schemas[name]['fields']]
                        # Allow minor numeric differences between SciPy/platform versions.
                        if not np.allclose(saved, values_row, rtol=1e-6, atol=1e-6, equal_nan=True):
                            if name != 'ZephyrDerived':
                                raise ValueError(f'Decoded value mismatch at event {eid}')
                            errors.append(eid)
                        count[name] += 1
            if raw.read(1):
                raise ValueError('Unindexed raw bytes at end')
        if pending or any(next(r, None) is not None for r in readers.values()):
            raise ValueError('Unmatched packets or CSV rows at end')
        if raw_offset != manifest['raw_bytes'] or count != manifest['csv_rows']:
            raise ValueError('Manifest totals differ')
        if parser.errors != manifest['framing_crc_errors']:
            raise ValueError('Framing/CRC count differs')
    finally:
        for f in handles.values():
            f.close()
    if output:
        with Path(output).open('x', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(['event_id','host_lsl_s', *[x[0] for x in METRIC_FIELDS]])
            w.writerows(recomputed)
    return dict(raw_bytes=raw_offset, csv_rows=count, framing_crc_errors=parser.errors,
                residual_parser_bytes=len(parser.buffer), derived_differing_events=errors,
                respiration_coverage=metrics.resp_coverage, recording_status=manifest['status'])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('session', type=Path)
    p.add_argument('--output', type=Path, help='Optional new CSV of recomputed metrics (will not overwrite)')
    args = p.parse_args()
    result = replay(args.session, args.output)
    print(json.dumps(result, indent=2))
    print('Raw/decoded archive verified. Derived differences:', len(result['derived_differing_events']))

if __name__ == '__main__':
    main()
