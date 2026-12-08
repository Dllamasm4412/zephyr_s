"""macOS IOBluetooth RFCOMM session for the Zephyr BioHarness (PyObjC, no PyBluez).

run() is moved verbatim from v0.6 stream_zephyr_metrics.py. Importing this module
does not import IOBluetooth; that happens only when a function is called.
"""
import time

from .protocol import command
from .streaming import Publisher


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


def paired_devices():
    """Return (name, address) for paired Bluetooth devices. New in v0.7; no connection is opened."""
    import IOBluetooth
    out = []
    for device in IOBluetooth.IOBluetoothDevice.pairedDevices() or []:
        out.append((str(device.getName() or ''), str(device.addressString() or '').replace('-', ':').upper()))
    return out


def serial_from_name(name):
    """Zephyr advertises names like 'BH BHT000000'; the last token is the serial used in LSL source IDs."""
    parts = (name or '').split()
    return parts[-1] if len(parts) >= 2 and parts[0] == 'BH' else None


def device_serial(address):
    """Look up the paired device name for an address without connecting. New in v0.7."""
    import IOBluetooth
    device = IOBluetooth.IOBluetoothDevice.deviceWithAddressString_(address)
    return serial_from_name(str(device.getName() or '')) if device is not None else None
