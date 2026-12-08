"""Zephyr ECG, respiration, R-R and summary -> LSL, using macOS IOBluetooth (no PyBluez)."""
import os
import math
import time
import argparse
from zephyr_metrics import Metrics, METRIC_FIELDS

# packet ID: (name, type, rate, sample count, payload length, scale, unit)
SPECS = {
    0x22: ('ZephyrECG', 'ECG', 250.0, 63, 88, 0.025, 'millivolts'),
    0x21: ('ZephyrResp', 'Respiration', 1000.0 / 56, 18, 32, 1.0, 'unnormalized'),
    0x24: ('ZephyrRtoR', 'Misc', 1000.0 / 56, 18, 45, 1.0, 'milliseconds'),
    0x2B: ('ZephyrSummary', 'Misc', 1.0, 1, 71, 1.0, ''),
}


SUMMARY_FIELDS = [('heart_rate','bpm'), ('respiration_rate','breaths/min'),
    ('device_hrv','ms'), ('heart_rate_confidence','percent'),
    ('breathing_rate_confidence','percent'), ('heart_rate_unreliable','binary'),
    ('respiration_rate_unreliable','binary'), ('hrv_unreliable','binary'),
    ('summary_version','version'), ('status_word','bitmask')]


def decode_summary(payload):
    if len(payload) != 71 or payload[9] not in (2, 3):
        raise ValueError('Unsupported summary packet version or size')
    version = payload[9]
    def u16(i):
        v = int.from_bytes(payload[i:i+2], 'little')
        return math.nan if v == 65535 else v
    def confidence(i):
        return payload[i] if payload[i] <= 100 else math.nan
    status_offset = 56 if version == 2 else 32
    status = int.from_bytes(payload[status_offset:status_offset+2], 'little')
    # Preserve the status word; 0 is ambiguous in the upstream decoder.
    flags = [float(bool(status & (1 << bit))) if status else math.nan
             for bit in (4, 5, 9)]
    return [[u16(10), u16(12)*.1, u16(35 if version == 2 else 28),
             confidence(34 if version == 2 else 27),
             confidence(29) if version == 2 else math.nan,
             *flags, version, status]]


def decode_samples(msgid, payload):
    if msgid == 0x24:
        if len(payload) != 45:
            raise ValueError('Unexpected R-R payload length')
        # Keep the native alternating sign and repeated held values unchanged.
        return [[int.from_bytes(payload[i:i+2], 'little', signed=True)]
                for i in range(9, 45, 2)]
    if msgid == 0x2B:
        return decode_summary(payload)
    return decode_waveform(msgid, payload)


def crc8(payload):
    crc = 0
    for byte in payload:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0x8C if crc & 1 else 0)
    return crc


def command(msgid, payload=b''):
    return bytes([2, msgid, len(payload)]) + payload + bytes([crc8(payload), 3])


class Parser:
    def __init__(self):
        self.buffer = bytearray()
        self.errors = 0

    def feed(self, data):
        self.buffer.extend(data)
        while len(self.buffer) >= 5:
            if self.buffer[0] != 2:
                del self.buffer[0]
                continue
            msgid, size = self.buffer[1:3]
            if size > 128 or (msgid in SPECS and size != SPECS[msgid][4]):
                self.errors += 1
                del self.buffer[0]
                continue
            if len(self.buffer) < size + 5:
                break
            packet = bytes(self.buffer[:size + 5])
            payload = packet[3:-2]
            if packet[-1] not in (3, 6, 0x15) or crc8(payload) != packet[-2]:
                self.errors += 1
                del self.buffer[0]
                continue
            del self.buffer[:size + 5]
            yield msgid, payload, packet[-1]


def decode_waveform(msgid, payload):
    spec = SPECS[msgid]
    if len(payload) != spec[4]:
        raise ValueError('Unexpected waveform length')
    packed = int.from_bytes(payload[9:], 'little')
    raw = [(packed >> (10*i)) & 1023 for i in range(spec[3])]
    return [[(v - 512) * spec[5] if v else math.nan] for v in raw]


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--address', default=os.environ.get('ZEPHYR_ADDRESS'), required='ZEPHYR_ADDRESS' not in os.environ)
    parser.add_argument('--serial', default=os.environ.get('ZEPHYR_SERIAL', 'ZEPHYR'))
    parser.add_argument('--no-rr', action='store_true')
    parser.add_argument('--no-summary', action='store_true')
    parser.add_argument("--record", action="store_true", help="Save local raw and decoded data")
    parser.add_argument("--record-dir", default="recordings")
    parser.add_argument("--label", default="bench")
    args = parser.parse_args()
    recorder = None
    if args.record:
        from zephyr_recording import SessionRecorder
        active = [0x22, 0x21] + ([] if args.no_rr else [0x24]) + ([] if args.no_summary else [0x2B])
        schemas = {}
        for k in active:
            name, kind, rate, count, size, scale, unit = SPECS[k]
            fields = SUMMARY_FIELDS if k == 0x2B else [( {0x22:"ECG1", 0x21:"Respiration", 0x24:"RtoR"}[k], unit)]
            schemas[name] = dict(rate=rate, fields=[f[0] for f in fields], units=[f[1] for f in fields])
        schemas["ZephyrDerived"] = dict(rate=0, fields=[f[0] for f in METRIC_FIELDS], units=[f[1] for f in METRIC_FIELDS])
        recorder = SessionRecorder(args.record_dir, args.label, args.serial, args.address, active, schemas)
        print(f"Recording directory: {recorder.path.resolve()}", flush=True)
    try:
        result = run(args, recorder)
    except BaseException as exc:
        if recorder:
            recorder.close("interrupted" if isinstance(exc, KeyboardInterrupt) else "error", error=repr(exc))
        raise
    else:
        if recorder:
            recorder.close("stopped" if not result["cleanup_warnings"] else "stopped_with_warnings", **result)
            print(f"Saved recording: {recorder.path.resolve()}", flush=True)


def run(args, recorder=None):
    import IOBluetooth
    from Foundation import NSObject, NSRunLoop, NSDate

    def pump(seconds=0.05):
        NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(seconds))

    def wait_for(condition, timeout=15):
        end = time.monotonic() + timeout
        while not condition():
            if time.monotonic() >= end:
                return False
            pump()
        return True

    def check(status, label):
        if status != 0:
            raise RuntimeError(f'{label}: 0x{status & 0xffffffff:08X}')

    active = [0x22, 0x21]
    commands = [0x16, 0x15]
    if not args.no_rr:
        active.append(0x24)
        commands.append(0x19)
    if not args.no_summary:
        active.append(0x2B)
        commands.append(0xBD)
    publisher = Publisher(args.serial, active, recorder)

    class ZephyrDelegate(NSObject):
        def sdpQueryComplete_status_(self, device, status):
            self.sdp_status = status

        def rfcommChannelOpenComplete_status_(self, channel, status):
            self.rfcomm_status = status

        def rfcommChannelData_data_length_(self, channel, data, length):
            try:
                publisher.feed(bytes(data[:length]))
            except Exception as exc:
                self.error = exc

        def rfcommChannelClosed_(self, channel):
            self.closed = True

    delegate = ZephyrDelegate.alloc().init()
    delegate.sdp_status = None
    delegate.rfcomm_status = None
    delegate.error = None
    delegate.closed = False
    device = IOBluetooth.IOBluetoothDevice.deviceWithAddressString_(args.address)
    if device is None:
        raise RuntimeError('Zephyr device not found')
    channel = None
    attempted = []
    cleanup_warnings = []

    def send(msgid, payload=b''):
        data = command(msgid, payload)
        if recorder:
            recorder.event("tx_attempt", hex=data.hex())
        status = channel.writeSync_length_(data, len(data))
        if recorder:
            recorder.event("tx_result", status=status)
        check(status, f'Write 0x{msgid:02x}')

    def toggle(msgid, enabled):
        publisher.replies.pop(msgid, None)
        send(msgid, bytes([int(enabled), 0]) if msgid == 0xBD else bytes([int(enabled)]))
        if not wait_for(lambda: msgid in publisher.replies or delegate.closed or delegate.error is not None, 5):
            raise TimeoutError(f'No acknowledgment for command 0x{msgid:02x}')
        if publisher.replies.get(msgid) != 6:
            raise RuntimeError(f'Command 0x{msgid:02x} not acknowledged')
        print(f'ACK 0x{msgid:02x}: {"enabled" if enabled else "disabled"}', flush=True)

    try:
        print(f'Device: {device.getName()} | Paired: {bool(device.isPaired())}', flush=True)
        if not device.isConnected():
            check(device.openConnection(), 'Bluetooth connection')
        check(device.performSDPQuery_(delegate), 'SDP request')
        if not wait_for(lambda: delegate.sdp_status is not None):
            raise TimeoutError('SDP query timed out')
        check(delegate.sdp_status, 'SDP query')
        port = None
        for service in device.services() or []:
            status, candidate = service.getRFCOMMChannelID_(None)
            if status == 0 and service.matchesUUID16_(0x1101):
                port = candidate
                break
        if port is None:
            raise RuntimeError('Serial Port service not found')
        status, channel = device.openRFCOMMChannelAsync_withChannelID_delegate_(None, port, delegate)
        check(status, 'RFCOMM open request')
        if not wait_for(lambda: delegate.rfcomm_status is not None):
            raise TimeoutError('RFCOMM open timed out')
        check(delegate.rfcomm_status, 'RFCOMM open')
        print(f'RFCOMM channel {port} established', flush=True)
        send(0x23)
        for msgid in commands:
            attempted.append(msgid)
            toggle(msgid, True)
        print('Streaming selected waveforms and metrics. Ctrl+C to stop.', flush=True)
        next_alive = time.monotonic() + 2
        next_report = time.monotonic() + 2
        next_metrics = time.monotonic() + 1
        while channel.isOpen() and not delegate.closed:
            if delegate.error is not None:
                raise delegate.error
            now = time.monotonic()
            if now >= next_alive:
                send(0x23)
                next_alive = now + 2
            if now >= next_metrics:
                publisher.publish_metrics()
                next_metrics = now + 1
            if now >= next_report:
                publisher.report()
                if recorder:
                    recorder.flush()
                next_report = now + 2
            pump()
        raise RuntimeError('RFCOMM disconnected')
    except KeyboardInterrupt:
        print('\nStopping...', flush=True)
    finally:
        if channel is not None and channel.isOpen():
            for msgid in reversed(attempted):
                try:
                    toggle(msgid, False)
                except Exception as exc:
                    cleanup_warnings.append(str(exc))
                    print(f'Stop command warning: {exc}', flush=True)
            channel.closeChannel()
        if device.isConnected():
            device.closeConnection()
        publisher.report()
        print('Bluetooth closed.', flush=True)
    if delegate.error is not None:
        raise delegate.error
    return dict(packet_stats=publisher.stats, framing_crc_errors=publisher.parser.errors,
                unsupported_summary=publisher.unsupported_summary, cleanup_warnings=cleanup_warnings,
                respiration_coverage=publisher.metrics.resp_coverage)


if __name__ == '__main__':
    main()
