"""
Core Manchester decoding logic.

Phases:
  1. validate_bits / parse_text_bits  — raw input  -> list[int]
  2. detect_format                    — auto-detect input format
  3. decode_manchester                — raw bits   -> DecodeResult
  4. bits_to_dec                      — bit list   -> integer (helper)
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field


# ---------------------------------------------------------------------------
# Data container
# ---------------------------------------------------------------------------

@dataclass
class DecodeResult:
    """All data produced by a single decode run."""
    raw_bits: list[int] = field(default_factory=list)
    packets: list[list[int]] = field(default_factory=list)          # raw encoded packets
    decoded_packets: list[list[int | None]] = field(default_factory=list)  # decoded bit packets
    packet_bytes: list[list[int | None]] = field(default_factory=list)     # decoded byte packets
    manchester_errors: int = 0
    incomplete_bytes: int = 0
    num_packets: int = 0
    trailing_bits: int = 0
    sync_offsets: list[int] = field(default_factory=list)  # markers of complete frames
    discarded_sync_offsets: list[int] = field(default_factory=list)
    error_offsets: list[int] = field(default_factory=list)  # raw offsets in diagnostic mode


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

    Recognizes the edge CSV header first, then inspects up to the first 64 bytes. Returns 'text' if every sampled byte
    is an ASCII digit or whitespace; otherwise returns 'binary'.
    """
    if raw_data.startswith((b"timestamp_us,level\n", b"timestamp_us,level\r")):
        return 'edges'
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

def _framed_starts(bits: list[int], size: int, sync_word: str,
                   result: DecodeResult) -> Iterator[int]:
    """Yield complete payload starts and record the markers of truncated frames."""

    if not isinstance(sync_word, str) or not sync_word or set(sync_word) - {'0', '1'}:
        raise ValueError("sync_word must be a nonempty string of 0 and 1 symbols")
    marker = bytes(map(int, sync_word))
    capture = bytes(bits)
    offset = capture.find(marker)
    while offset >= 0:
        start = offset + len(marker)
        following = capture.find(marker, start)
        end = len(capture) if following < 0 else following
        if end - start >= size:
            yield start
        else:
            result.discarded_sync_offsets.append(offset)
        offset = following


def decode_manchester(
    bits: list[int],
    num_data_bytes: int,
    convention: str = 'ieee',
    invert: bool = False,
    *,
    preserve_alignment: bool = False,
    sync_word: str | None = None,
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
        preserve_alignment: Keep invalid bit positions and their bytes as None.
        sync_word:      Reserved raw-symbol delimiter preceding each payload.

    Returns:
        Decoded packets and counters. trailing_bits counts unused raw symbols
        after the last complete packet. incomplete_bytes counts complete packets
        whose output ends in a partial byte in legacy mode.

    Raises:
        ValueError: For an invalid packet size, convention or sync word.
    """
    if isinstance(num_data_bytes, bool) or not isinstance(num_data_bytes, int) or num_data_bytes < 1:
        raise ValueError("num_data_bytes must be a positive integer")
    if convention not in ('ieee', 'thomas'):
        raise ValueError("convention must be 'ieee' or 'thomas'")

    result = DecodeResult(raw_bits=bits)
    packet_size = num_data_bytes * 16
    result.trailing_bits = len(bits)
    if sync_word is None:
        starts = range(0, len(bits) - packet_size + 1, packet_size)
    else:
        starts = _framed_starts(bits, packet_size, sync_word, result)
    for start in starts:
        result.trailing_bits = len(bits) - start - packet_size
        result.num_packets += 1
        if sync_word is not None:
            result.sync_offsets.append(start - len(sync_word))
        packet = bits[start:start + packet_size]
        result.packets.append(packet)
        decoded = []
        for index in range(0, packet_size, 2):
            first, second = packet[index], packet[index + 1]
            if first == second:
                result.manchester_errors += 1
                if preserve_alignment:
                    decoded.append(None)
                    result.error_offsets.append(start + index)
                continue
            bit = second if convention == 'ieee' else first
            decoded.append(1 - bit if invert else bit)

        result.decoded_packets.append(decoded)
        whole_bytes, remainder = divmod(len(decoded), 8)
        if remainder:
            result.incomplete_bytes += 1
        values = []
        for offset in range(0, whole_bytes * 8, 8):
            chunk = decoded[offset:offset + 8]
            values.append(None if None in chunk else bits_to_dec(chunk))
        result.packet_bytes.append(values)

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
