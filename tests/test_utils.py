"""
Unit tests for manchester_decoder/utils.py

Tests cover:
  - format_hex_dump   (hex dump formatting)
  - format_binary     (binary string formatting)
  - format_ascii      (ascii rendering)
  - print_results     (integration: full output for each mode)
"""

import io
import pytest
from manchester_decoder.utils import format_hex_dump, format_binary, format_ascii, print_results
from manchester_decoder.core import decode_manchester


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_result(byte_values: list, num_data_bytes: int = None):
    """Build a DecodeResult by encoding bytes with IEEE Manchester and decoding."""
    if num_data_bytes is None:
        num_data_bytes = len(byte_values)

    def encode(bits):
        out = []
        for b in bits:
            out += [1, 0] if b == 0 else [0, 1]
        return out

    raw_bits = []
    for byte in byte_values:
        for shift in range(7, -1, -1):
            raw_bits.append((byte >> shift) & 1)

    return decode_manchester(encode(raw_bits), num_data_bytes=num_data_bytes)


# ---------------------------------------------------------------------------
# format_hex_dump
# ---------------------------------------------------------------------------

class TestFormatHexDump:
    def test_single_byte(self):
        out = format_hex_dump([0x41])
        assert '41' in out
        assert 'A' in out

    def test_non_printable_replaced_with_dot(self):
        out = format_hex_dump([0x00])
        assert '.' in out

    def test_16_bytes_single_line(self):
        data = list(range(16))
        out = format_hex_dump(data)
        assert out.count('\n') == 0  # all on one line

    def test_17_bytes_two_lines(self):
        data = list(range(17))
        out = format_hex_dump(data)
        assert out.count('\n') == 1

    def test_offset_increments(self):
        data = list(range(32))
        out = format_hex_dump(data)
        lines = out.splitlines()
        assert lines[0].startswith('00000000')
        assert lines[1].startswith('00000010')

    def test_custom_bytes_per_line(self):
        data = list(range(8))
        out = format_hex_dump(data, bytes_per_line=4)
        assert out.count('\n') == 1  # 8 bytes / 4 per line = 2 lines

    def test_empty_list(self):
        assert format_hex_dump([]) == ''


# ---------------------------------------------------------------------------
# format_binary
# ---------------------------------------------------------------------------

class TestFormatBinary:
    def test_zero(self):
        assert format_binary([0]) == '00000000'

    def test_max(self):
        assert format_binary([255]) == '11111111'

    def test_A(self):
        assert format_binary([0x41]) == '01000001'

    def test_multiple_bytes(self):
        out = format_binary([0x00, 0xFF])
        assert out == '00000000 11111111'

    def test_empty(self):
        assert format_binary([]) == ''


# ---------------------------------------------------------------------------
# format_ascii
# ---------------------------------------------------------------------------

class TestFormatAscii:
    def test_printable(self):
        assert format_ascii([0x41, 0x42]) == 'AB'

    def test_non_printable_dot(self):
        assert format_ascii([0x00, 0x1F, 0x7F]) == '...'

    def test_space_is_printable(self):
        assert format_ascii([0x20]) == ' '

    def test_tilde_is_printable(self):
        assert format_ascii([0x7E]) == '~'

    def test_del_not_printable(self):
        assert format_ascii([0x7F]) == '.'

    def test_empty(self):
        assert format_ascii([]) == ''


# ---------------------------------------------------------------------------
# print_results — integration
# ---------------------------------------------------------------------------

class TestPrintResults:
    def _capture(self, result, **kwargs) -> str:
        buf = io.StringIO()
        print_results(result, out=buf, **kwargs)
        return buf.getvalue()

    def test_ascii_mode_contains_message(self):
        result = _make_result([ord('H'), ord('i')])
        out = self._capture(result, output_mode='ascii')
        assert 'Hi' in out

    def test_hex_mode_contains_hex(self):
        result = _make_result([0x41])
        out = self._capture(result, output_mode='hex')
        assert '41' in out

    def test_binary_mode_contains_bits(self):
        result = _make_result([0xFF])
        out = self._capture(result, output_mode='binary')
        assert '11111111' in out

    def test_summary_shows_packet_count(self):
        result = _make_result([0x41])
        out = self._capture(result, output_mode='ascii')
        assert 'Packets found' in out
        assert '1' in out

    def test_summary_shows_no_errors(self):
        result = _make_result([0x41])
        out = self._capture(result, output_mode='ascii')
        assert 'Manchester decode errors: 0' in out

    def test_verbose_ascii_shows_per_packet(self):
        result = _make_result([0x41])
        out = self._capture(result, output_mode='ascii', verbose=True)
        assert 'Packet' in out
        assert '41' in out

    def test_verbose_hex_shows_per_packet(self):
        # Two packets
        result = _make_result([0x41, 0x42], num_data_bytes=1)
        out = self._capture(result, output_mode='hex', verbose=True)
        assert 'Packet 0' in out
        assert 'Packet 1' in out

    def test_empty_result_no_crash(self):
        result = _make_result([], num_data_bytes=1)
        out = self._capture(result, output_mode='ascii')
        assert 'no bytes decoded' in out
