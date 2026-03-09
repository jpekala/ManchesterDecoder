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
from typing import List, Tuple


# ---------------------------------------------------------------------------
# Data container
# ---------------------------------------------------------------------------

@dataclass
class DecodeResult:
    """All data produced by a single decode run."""
    raw_bits: List[int] = field(default_factory=list)
    packets: List[List[int]] = field(default_factory=list)          # raw encoded packets
    decoded_packets: List[List[int]] = field(default_factory=list)  # decoded bit packets
    packet_bytes: List[List[int]] = field(default_factory=list)     # decoded byte packets
    manchester_errors: int = 0
    incomplete_bytes: int = 0
    num_packets: int = 0


# ---------------------------------------------------------------------------
# Phase 1 — Input parsing
# ---------------------------------------------------------------------------

def validate_bits(raw_data: bytes) -> List[int]:
    """
    Parse a binary file where every byte is 0x00 or 0x01.

    In Python 3, iterating over a bytes object yields plain int values,
    so we compare directly to 0 and 1 (unlike the original Python 2 code
    which compared single-byte strings to b'\\x00' / b'\\x01').

    Raises ValueError for any byte that is not 0 or 1.
    """
    bits: List[int] = []
    for i, byte in enumerate(raw_data):
        if byte == 0:
            bits.append(0)
        elif byte == 1:
            bits.append(1)
        else:
            raise ValueError(
                f"Non-binary value 0x{byte:02X} at byte offset {i}. "
                "Input must contain only 0x00 and 0x01 bytes."
            )
    return bits


def parse_text_bits(text: str) -> List[int]:
    """
    Parse a plain-text file whose content is ASCII '0' and '1' characters.

    Whitespace (spaces, tabs, newlines) is silently skipped so that
    formatted bit strings are accepted.

    Raises ValueError for any character that is not '0', '1', or whitespace.
    """
    bits: List[int] = []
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
    bits: List[int],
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
        A fully populated DecodeResult.
    """
    result = DecodeResult(raw_bits=bits)
    packet_size = num_data_bytes * 2 * 8                    # raw bits per packet
    result.num_packets = len(bits) // packet_size           # integer division (Python 3)

    # --- Split into raw encoded packets ---
    for i in range(result.num_packets):
        packet = bits[i * packet_size:(i + 1) * packet_size]
        result.packets.append(packet)

    # --- Decode each packet (bit-pair rule) ---
    for packet in result.packets:
        decoded_packet: List[int] = []
        for i in range(0, packet_size, 2):
            bit_a = packet[i]
            bit_b = packet[i + 1]
            if bit_a == bit_b:
                result.manchester_errors += 1
            else:
                data_bit = bit_b if convention == 'ieee' else bit_a
                if invert:
                    data_bit = 1 - data_bit
                decoded_packet.append(data_bit)
        result.decoded_packets.append(decoded_packet)

    # --- Convert decoded bits -> bytes ---
    for packet in result.decoded_packets:
        if len(packet) % 8 != 0:
            result.incomplete_bytes += 1
        byte_list: List[int] = []
        for i in range(0, len(packet), 8):
            chunk = packet[i:i + 8]
            if len(chunk) == 8:
                byte_list.append(bits_to_dec(chunk))
        result.packet_bytes.append(byte_list)

    return result


# ---------------------------------------------------------------------------
# Phase 4 — Bit-to-integer conversion
# ---------------------------------------------------------------------------

def bits_to_dec(
    bit_list: List[int],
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

    Note: The original code used reversed() which returns an iterator.
    This version normalises both branches to a plain list to avoid the
    inconsistency and make the behaviour explicit.
    """
    bits = [1 - b if invert else b for b in bit_list]

    if reverse:
        bits = list(reversed(bits))

    value = 0
    for bit in bits:
        if not isinstance(bit, int):
            return -1
        value = (value << 1) | bit
    return value
