import os
import math
from pylsl import StreamInfo, StreamOutlet, local_clock


def crc8(payload):
    crc = 0

    for byte in payload:
        crc ^= byte

        for _ in range(8):
            crc = (crc >> 1) ^ (
                0x8C if crc & 1 else 0
            )

    return crc


class ECGPublisher:

    def __init__(self):

        self.buffer = bytearray()
        self.packets = 0
        self.samples = 0
        self.crc_errors = 0
        self.missing_packets = 0
        self.last_seq = None

        info = StreamInfo(
            name="ZephyrECG",
            type="ECG",
            channel_count=1,
            nominal_srate=250,
            channel_format="float32",
            source_id=os.environ.get("ZEPHYR_SERIAL", "ZEPHYR") + "-ECG"
        )

        channel = (
            info.desc()
            .append_child("channels")
            .append_child("channel")
        )

        channel.append_child_value("label", "ECG1")
        channel.append_child_value("unit", "millivolts")
        channel.append_child_value("type", "ECG")

        self.outlet = StreamOutlet(info)

        print("LSL outlet created: ZephyrECG")

    def feed(self, data):

        self.buffer.extend(data)

        while len(self.buffer) >= 5:

            if self.buffer[0] != 0x02:
                del self.buffer[0]
                continue

            payload_length = self.buffer[2]

            if payload_length > 128:
                del self.buffer[0]
                continue

            packet_length = payload_length + 5

            if len(self.buffer) < packet_length:
                break

            packet = bytes(
                self.buffer[:packet_length]
            )

            payload = packet[3:-2]

            if (
                crc8(payload) != packet[-2]
                or packet[-1] not in (0x03, 0x06, 0x15)
            ):
                self.crc_errors += 1
                del self.buffer[0]
                continue

            del self.buffer[:packet_length]

            if (
                packet[1] == 0x22
                and payload_length == 88
                and packet[-1] == 0x03
            ):
                self.decode_ecg(payload)

    def decode_ecg(self, payload):

        seq = payload[0]

        if self.last_seq is not None:

            difference = (
                seq - self.last_seq
            ) % 256

            if difference == 0:
                return

            self.missing_packets += difference - 1

        self.last_seq = seq

        packed = int.from_bytes(
            payload[9:], "little"
        )

        waveform = []

        for i in range(63):

            raw = (packed >> (10 * i)) & 0x3FF

            mv = (
                (raw - 512) * 0.025
                if raw != 0 else math.nan
            )

            waveform.append([mv])

        self.outlet.push_chunk(
            waveform,
            timestamp=local_clock()
        )

        self.packets += 1
        self.samples += len(waveform)

        if self.packets % 10 == 0:
            print(
                f"ECG packets: {self.packets} | "
                f"Samples: {self.samples} | "
                f"Missing: {self.missing_packets} | "
                f"CRC errors: {self.crc_errors}",
                flush=True
            )
