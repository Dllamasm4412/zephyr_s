"""Zephyr ECG + respiration -> LSL, using macOS IOBluetooth (no PyBluez)."""
import os
import math
import time
import argparse

# packet ID: (name, type, rate, sample count, payload length, scale, unit)
SPECS = {
    0x22: ('ZephyrECG', 'ECG', 250.0, 63, 88, 0.025, 'millivolts'),
    0x21: ('ZephyrResp', 'Respiration', 1000.0 / 56, 18, 32, 1.0, 'unnormalized'),
}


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
    def __init__(self, serial):
        from pylsl import StreamInfo, StreamOutlet
        self.parser = Parser()
        self.outlets = {}
        self.stats = {k: dict(packets=0, samples=0, missing=0, duplicates=0, last=None) for k in SPECS}
        self.replies = {}
        self.last_data = {}
        for key, (name, kind, rate, count, size, scale, unit) in SPECS.items():
            info = StreamInfo(name, kind, 1, rate, 'float32', serial + ('-ECG' if key == 0x22 else '-Resp'))
            desc = info.desc()
            ch = desc.append_child('channels').append_child('channel')
            ch.append_child_value('label', 'ECG1' if key == 0x22 else 'Respiration')
            ch.append_child_value('type', kind)
            ch.append_child_value('unit', unit)
            desc.append_child_value('timestamp_method', 'host_packet_arrival_approximate')
            self.outlets[key] = StreamOutlet(info)
            print(f'LSL outlet: {name} | {rate:.3f} Hz', flush=True)

    def feed(self, data):
        from pylsl import local_clock
        for msgid, payload, fin in self.parser.feed(data):
            if fin in (6, 0x15):
                self.replies[msgid] = fin
                continue
            if msgid not in SPECS or fin != 3:
                continue
            stats = self.stats[msgid]
            seq = payload[0]
            if stats['last'] is not None:
                delta = (seq - stats['last']) % 256
                if delta == 0:
                    stats['duplicates'] += 1
                    continue
                stats['missing'] += delta - 1
            stats['last'] = seq
            values = decode_waveform(msgid, payload)
            self.outlets[msgid].push_chunk(values, timestamp=local_clock())
            stats['packets'] += 1
            stats['samples'] += len(values)
            self.last_data[msgid] = time.monotonic()

    def report(self):
        parts = []
        for k, s in self.stats.items():
            age = time.monotonic() - self.last_data.get(k, -1e9)
            state = 'LIVE' if age < 3 else 'WAITING'
            parts.append(f"{SPECS[k][0]} {state}: {s['samples']} samples, {s['missing']} missing packets, {s['duplicates']} duplicates")
        print(' | '.join(parts) + f' | framing/CRC errors: {self.parser.errors}', flush=True)


def main():
    import IOBluetooth
    from Foundation import NSObject, NSRunLoop, NSDate
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--address', default=os.environ.get('ZEPHYR_ADDRESS'), required='ZEPHYR_ADDRESS' not in os.environ)
    parser.add_argument('--serial', default=os.environ.get('ZEPHYR_SERIAL', 'ZEPHYR'))
    args = parser.parse_args()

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

    publisher = Publisher(args.serial)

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

    def send(msgid, payload=b''):
        data = command(msgid, payload)
        check(channel.writeSync_length_(data, len(data)), f'Write 0x{msgid:02x}')

    def toggle(msgid, enabled):
        publisher.replies.pop(msgid, None)
        send(msgid, bytes([int(enabled)]))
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
        for msgid in (0x16, 0x15):
            attempted.append(msgid)
            toggle(msgid, True)
        print('Streaming ECG + respiration. Ctrl+C to stop.', flush=True)
        next_alive = time.monotonic() + 2
        next_report = time.monotonic() + 2
        while channel.isOpen() and not delegate.closed:
            if delegate.error is not None:
                raise delegate.error
            now = time.monotonic()
            if now >= next_alive:
                send(0x23)
                next_alive = now + 2
            if now >= next_report:
                publisher.report()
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
                    print(f'Stop command warning: {exc}', flush=True)
            channel.closeChannel()
        if device.isConnected():
            device.closeConnection()
        publisher.report()
        print('Bluetooth closed.', flush=True)


if __name__ == '__main__':
    main()
