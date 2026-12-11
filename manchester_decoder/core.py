"""
Core Manchester decoding logic.

Phases:
  1. validate_bits / parse_text_bits  — raw input  -> list[int]
  2. detect_format                    — auto-detect input format
  3. decode_manchester                — raw bits   -> DecodeResult
  4. bits_to_dec                      — bit list   -> integer (helper)
"""

from __future__ import annotations

from dataclasses import dataclass, field


# ---------------------------------------------------------------------------
# Data container
# ---------------------------------------------------------------------------

@dataclass
class DecodeResult:
    """All data produced by a single decode run."""
    raw_bits: list[int] = field(default_factory=list)
    packets: list[list[int]] = field(default_factory=list)          # raw encoded packets
    decoded_packets: list[list[int]] = field(default_factory=list)  # decoded bit packets
    packet_bytes: list[list[int]] = field(default_factory=list)     # decoded byte packets
    manchester_errors: int = 0
    incomplete_bytes: int = 0
    num_packets: int = 0
    trailing_bits: int = 0


# ---------------------------------------------------------------------------
# Phase 1 — Input parsing
# ---------------------------------------------------------------------------

def validate_bits(raw_data: bytes) -> list[int]:
    """
    Parse a binary file where every byte is 0x00 or 0x01.

    Raises ValueError for any byte that is not 0 or 1.
    """
    for i, byte in enumerate(raw_data):
        if byte not in (0, 1):
            raise ValueError(
                f"Non-binary value 0x{byte:02X} at byte offset {i}. "
                "Input must contain only 0x00 and 0x01 bytes."
            )
    return list(raw_data)


def parse_text_bits(text: str) -> list[int]:
    """
    Parse a plain-text file whose content is ASCII '0' and '1' characters.

    Whitespace (spaces, tabs, newlines) is silently skipped so that
    formatted bit strings are accepted.

    Raises ValueError for any character that is not '0', '1', or whitespace.
    """
    bits: list[int] = []
    for i, ch in enumerate(text):
        if ch == '0':
            bits.append(0)
        elif ch == '1':
            bits.append(1)
        elif ch in (' ', '\t', '\n', '\r'):
            continue
        else:
            raise ValueError(
                f"Unexpected character '{ch}' at position {i}. "
                "Text input must contain only '0', '1', and whitespace."
            )
    return bits


# ---------------------------------------------------------------------------
# Phase 2 — Format detection
# ---------------------------------------------------------------------------

def detect_format(raw_data: bytes) -> str:
    """
    Auto-detect whether input is binary (bytes 0x00/0x01) or text ('0'/'1').

    Inspects up to the first 64 bytes. Returns 'text' if every sampled byte
    is an ASCII digit or whitespace; otherwise returns 'binary'.
    """
    if not raw_data:
        return 'binary'
    sample = raw_data[:64]
    text_bytes = {0x30, 0x31, 0x20, 0x09, 0x0A, 0x0D}  # '0','1',SP,TAB,LF,CR
    if all(b in text_bytes for b in sample):
        return 'text'
    return 'binary'


# ---------------------------------------------------------------------------
# Phase 3 — Manchester decode
# ---------------------------------------------------------------------------

def decode_manchester(
    bits: list[int],
    num_data_bytes: int,
    convention: str = 'ieee',
    invert: bool = False,
) -> DecodeResult:
    """
    Decode Manchester-encoded bits into structured packets.

    Packet sizing (preserved exactly from the original):
        packet_size = num_data_bytes * 2 * 8

    Each decoded data byte requires 8 bits; Manchester encoding doubles each
    bit into a transition pair, so one decoded byte occupies 16 raw bits.

    Bit-pair rule:
        For every consecutive pair (bit_a, bit_b):
          - If bit_a == bit_b  -> Manchester violation, increment error count.
          - If bit_a != bit_b  -> valid transition:
              ieee convention  : data bit = bit_b  (second symbol)
              thomas convention: data bit = bit_a  (first symbol)

    Args:
        bits:           Flat list of raw encoded bits (0 or 1).
        num_data_bytes: Number of data bytes per packet.
        convention:     'ieee' (default) or 'thomas'.
        invert:         Flip every decoded data bit before byte conversion.

    Returns:
        Decoded packets and counters. trailing_bits counts unused raw symbols
        after the last complete packet. incomplete_bytes counts complete packets
        whose valid transitions leave a partial decoded byte.

    Raises:
        ValueError: For an invalid packet size or convention.
    """
    if isinstance(num_data_bytes, bool) or not isinstance(num_data_bytes, int) or num_data_bytes < 1:
        raise ValueError("num_data_bytes must be a positive integer")
    if convention not in ('ieee', 'thomas'):
        raise ValueError("convention must be 'ieee' or 'thomas'")

    result = DecodeResult(raw_bits=bits)
    packet_size = num_data_bytes * 16
    result.num_packets, result.trailing_bits = divmod(len(bits), packet_size)
    for start in range(0, result.num_packets * packet_size, packet_size):
        packet = bits[start:start + packet_size]
        result.packets.append(packet)
        decoded = []
        for index in range(0, packet_size, 2):
            first, second = packet[index], packet[index + 1]
            if first == second:
                result.manchester_errors += 1
                continue
            bit = second if convention == 'ieee' else first
            decoded.append(1 - bit if invert else bit)

        result.decoded_packets.append(decoded)
        whole_bytes, remainder = divmod(len(decoded), 8)
        if remainder:
            result.incomplete_bytes += 1
        result.packet_bytes.append([
            bits_to_dec(decoded[offset:offset + 8])
            for offset in range(0, whole_bytes * 8, 8)
        ])

    return result


# ---------------------------------------------------------------------------
# Phase 4 — Bit-to-integer conversion
# ---------------------------------------------------------------------------

def bits_to_dec(
    bit_list: list[int],
    invert: bool = False,
    reverse: bool = False,
) -> int:
    """
    Convert a list of bits to a decimal integer (MSB first).

    Args:
        bit_list: List of 0/1 integers.
        invert:   Flip every bit before conversion (0<->1).
        reverse:  Reverse bit order before conversion.

    Returns:
        Integer value, or -1 if any element is not an integer.
    """
    bits = reversed(bit_list) if reverse else iter(bit_list)
    value = 0
    for bit in bits:
        if not isinstance(bit, int):
            return -1
        value = (value << 1) | (1 - bit if invert else bit)
    return value
