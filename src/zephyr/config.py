"""Device configuration without hard-coded hardware identifiers.

Precedence (highest first): command-line flag, environment variable
(ZEPHYR_ADDRESS, ZEPHYR_SERIAL), config file. The config file is the path given
with --config, otherwise ./config.local.toml if it exists. config.local.* is
git-ignored; see config.example.toml.
"""
import os
import re
import tomllib
from pathlib import Path

DEFAULT_CONFIG = Path('config.local.toml')
_ADDRESS = re.compile(r'^[0-9A-Fa-f]{2}([:-][0-9A-Fa-f]{2}){5}$')


def load_file(path=None):
    explicit = path is not None
    path = Path(path).expanduser() if explicit else DEFAULT_CONFIG
    if not path.exists():
        if explicit:
            raise FileNotFoundError(f'Config file not found: {path}')
        return {}
    with path.open('rb') as f:
        data = tomllib.load(f)
    return data.get('device', {})


def resolve(address=None, serial=None, config=None, environ=None):
    """Return (address, serial). serial may be None: the CLI then asks the device name."""
    environ = os.environ if environ is None else environ
    file = load_file(config)
    address = address or environ.get('ZEPHYR_ADDRESS') or file.get('address')
    serial = serial or environ.get('ZEPHYR_SERIAL') or file.get('serial')
    if not address:
        raise SystemExit('No device address. Use --address, ZEPHYR_ADDRESS, or config.local.toml '
                         '(see config.example.toml). `zephyr discover` lists paired devices.')
    if not _ADDRESS.match(address):
        raise SystemExit(f'Invalid Bluetooth address: {address!r} (expected XX:XX:XX:XX:XX:XX)')
    return address.upper().replace('-', ':'), serial
