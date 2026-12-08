
import os
import IOBluetooth

ADDRESS = os.environ["ZEPHYR_ADDRESS"]  # v0.7: device address no longer hard-coded

def show_status(label, status):
    print(f"{label}: {status} (0x{status & 0xFFFFFFFF:08X})",
          flush=True)

device = IOBluetooth.IOBluetoothDevice.deviceWithAddressString_(
    ADDRESS
)

if device is None:
    raise RuntimeError("Could not identify Bluetooth device")

print(f"Device: {device.getName()}", flush=True)
print(f"Address: {ADDRESS}", flush=True)
print(f"Paired: {bool(device.isPaired())}", flush=True)
print(f"Connected: {bool(device.isConnected())}", flush=True)

try:
    if not device.isConnected():
        print("\nAttempting direct Bluetooth connection...",
              flush=True)

        result = device.openConnection()
        show_status("Connection result", result)

    if device.isConnected():
        print("Bluetooth connection established!", flush=True)

        if not device.isPaired():
            print("Attempting authentication...", flush=True)
            result = device.requestAuthentication()
            show_status("Authentication result", result)

        print(f"Paired: {bool(device.isPaired())}", flush=True)
    else:
        print("Could not establish connection.", flush=True)

finally:
    if device.isConnected():
        device.closeConnection()
        print("Connection closed.", flush=True)
