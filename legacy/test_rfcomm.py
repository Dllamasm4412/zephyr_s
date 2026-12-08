
import os
import time
import IOBluetooth

from Foundation import NSObject, NSRunLoop, NSDate

ADDRESS = os.environ["ZEPHYR_ADDRESS"]  # v0.7: device address no longer hard-coded


def status_string(status):
    return f"{status} (0x{status & 0xFFFFFFFF:08X})"


def wait_for(condition, timeout=15):
    deadline = time.monotonic() + timeout

    while not condition():
        if time.monotonic() >= deadline:
            return False

        NSRunLoop.currentRunLoop().runUntilDate_(
            NSDate.dateWithTimeIntervalSinceNow_(0.05)
        )

    return True


class BluetoothDelegate(NSObject):

    def sdpQueryComplete_status_(self, device, status):
        self.sdp_status = status
        print("SDP query:", status_string(status))

    def rfcommChannelOpenComplete_status_(self, channel, status):
        self.rfcomm_status = status
        print("RFCOMM status:", status_string(status))

    def rfcommChannelData_data_length_(self, channel, data, length):
        print(f"Received {length} bytes")

    def rfcommChannelClosed_(self, channel):
        print("RFCOMM channel closed")


delegate = BluetoothDelegate.alloc().init()
delegate.sdp_status = None
delegate.rfcomm_status = None

device = IOBluetooth.IOBluetoothDevice.deviceWithAddressString_(
    ADDRESS
)

if device is None:
    raise RuntimeError("Device not found")

channel = None

try:
    print("Device:", device.getName())
    print("Paired:", bool(device.isPaired()))

    print("\nOpening Bluetooth connection...")
    status = device.openConnection()
    print("Connection:", status_string(status))

    if status != 0:
        raise RuntimeError("Bluetooth connection failed")

    print("\nDiscovering Bluetooth services...")

    status = device.performSDPQuery_(delegate)

    if status != 0:
        raise RuntimeError("Could not start SDP query")

    if not wait_for(lambda: delegate.sdp_status is not None):
        raise TimeoutError("SDP query timed out")

    if delegate.sdp_status != 0:
        raise RuntimeError("SDP query failed")

    services = device.services() or []
    serial_port = None

    print("\nAvailable services:")

    for service in services:
        name = service.getServiceName()
        status, port = service.getRFCOMMChannelID_(None)

        print(f"Service: {name}")

        if status == 0:
            print(f"  RFCOMM channel: {port}")

            if service.matchesUUID16_(0x1101):
                serial_port = port

    if serial_port is None:
        raise RuntimeError("Serial Port service not found")

    print(f"\nOpening RFCOMM channel {serial_port}...")

    status, channel = (
        device.openRFCOMMChannelAsync_withChannelID_delegate_(
            None,
            serial_port,
            delegate
        )
    )

    print("Open request:", status_string(status))

    if status != 0:
        raise RuntimeError("RFCOMM open request failed")

    if not wait_for(lambda: delegate.rfcomm_status is not None):
        raise TimeoutError("RFCOMM connection timed out")

    if delegate.rfcomm_status != 0:
        raise RuntimeError("RFCOMM connection failed")

    print("\nSUCCESS: RFCOMM channel established!")
    print("Channel open:", bool(channel.isOpen()))

    print("\nListening for incoming data for 10 seconds...")
    wait_for(lambda: False, timeout=10)

finally:
    if channel is not None and channel.isOpen():
        channel.closeChannel()

    if device.isConnected():
        device.closeConnection()

    print("\nBluetooth test finished.")
