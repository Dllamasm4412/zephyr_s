"""Zephyr BioHarness framing, CRC and payload decoding (platform independent).

Moved verbatim from v0.6 stream_zephyr_metrics.py. Packet IDs, payload sizes and
summary byte offsets follow the protocol definitions in upstream App-Zephyr
(GPL-2.0); see ACKNOWLEDGMENTS.md.
"""
import math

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
