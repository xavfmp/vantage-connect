# SPDX-License-Identifier: 0BSD
def crc16_ccitt(data: bytes) -> int:
    """CRC-CCITT (poly 0x1021, init 0) as used by the Davis serial protocol.

    A frame followed by its own CRC (big-endian) yields 0.
    """
    crc = 0
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc
