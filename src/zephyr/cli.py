"""Command-line interface: zephyr {discover,stream,dashboard,replay,validate}.

Hardware and LSL modules are imported inside each command, so `zephyr replay`
and `zephyr validate` work without Bluetooth or a running LSL network.
"""
import argparse
import json
from pathlib import Path

from . import __version__


def cmd_discover(args):
    from .bluetooth_macos import paired_devices, serial_from_name
    devices = paired_devices()
    if not devices:
        print('No paired Bluetooth devices. Pair the BioHarness in macOS Bluetooth settings first.')
        return 1
    for name, address in devices:
        tag = '  <- Zephyr BioHarness' if serial_from_name(name) else ''
        print(f'{address}  {name}{tag}')
    return 0


def cmd_stream(args):
    """Same flow as v0.6 stream_zephyr_metrics.main(), with configurable device identity."""
    from .config import resolve
    from .bluetooth_macos import run, device_serial
    args.address, args.serial = resolve(args.address, args.serial, args.config)
    if not args.serial:
        args.serial = device_serial(args.address) or 'ZEPHYR-' + args.address.replace(':', '')
    recorder = None
    if args.record:
        from .recording import SessionRecorder
        from .streaming import stream_schemas
        active = [0x22, 0x21] + ([] if args.no_rr else [0x24]) + ([] if args.no_summary else [0x2B])
        recorder = SessionRecorder(args.record_dir, args.label, args.serial, args.address, active,
                                   stream_schemas(active))
        print(f'Recording directory: {recorder.path.resolve()}', flush=True)
    try:
        result = run(args, recorder)
    except BaseException as exc:
        if recorder:
            recorder.close('interrupted' if isinstance(exc, KeyboardInterrupt) else 'error', error=repr(exc))
        raise
    else:
        if recorder:
            recorder.close('stopped' if not result['cleanup_warnings'] else 'stopped_with_warnings', **result)
            print(f'Saved recording: {recorder.path.resolve()}', flush=True)
    return 0


def cmd_dashboard(args):
    from .dashboard import main as dashboard
    dashboard()
    return 0


def cmd_replay(args):
    from .replay import replay
    result = replay(args.session, getattr(args, 'output', None))
    print(json.dumps(result, indent=2))
    print('Raw/decoded archive verified. Derived differences:', len(result['derived_differing_events']))
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog='zephyr', description=__doc__.splitlines()[0])
    p.add_argument('--version', action='version', version=f'%(prog)s {__version__}')
    sub = p.add_subparsers(dest='command', required=True)

    d = sub.add_parser('discover', help='List paired Bluetooth devices (macOS; no connection opened)')
    d.set_defaults(func=cmd_discover)

    s = sub.add_parser('stream', help='Acquire from the BioHarness and publish LSL streams (macOS)')
    s.add_argument('--address', help='Bluetooth address XX:XX:XX:XX:XX:XX (or ZEPHYR_ADDRESS / config file)')
    s.add_argument('--serial', help='Serial for LSL source IDs (default: from the paired device name)')
    s.add_argument('--config', type=Path, help='TOML config file (default: ./config.local.toml if present)')
    s.add_argument('--no-rr', action='store_true', help='Do not enable native R-R stream')
    s.add_argument('--no-summary', action='store_true', help='Do not enable 1 Hz summary stream')
    s.add_argument('--record', action='store_true', help='Save local raw and decoded data')
    s.add_argument('--record-dir', default='recordings')
    s.add_argument('--label', default='bench')
    s.set_defaults(func=cmd_stream)

    b = sub.add_parser('dashboard', help='Live viewer for the LSL streams published by `zephyr stream`')
    b.set_defaults(func=cmd_dashboard)

    r = sub.add_parser('replay', help='Verify a stopped recording and recompute metrics offline')
    r.add_argument('session', type=Path)
    r.add_argument('--output', type=Path, help='Optional new CSV of recomputed metrics (will not overwrite)')
    r.set_defaults(func=cmd_replay)

    v = sub.add_parser('validate', help='Verify recording integrity only (same checks as replay, no output file)')
    v.add_argument('session', type=Path)
    v.set_defaults(func=cmd_replay)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)
