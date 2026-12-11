"""
Unit tests for manchester_decoder/core.py

Tests cover:
  - validate_bits        (binary input parsing)
  - parse_text_bits      (text input parsing)
  - detect_format        (auto-detection)
  - bits_to_dec          (bit-list to integer conversion)
  - decode_manchester    (full pipeline, both conventions)
"""

import pytest
from manchester_decoder.core import (
    validate_bits,
    parse_text_bits,
    detect_format,
    bits_to_dec,
    decode_manchester,
)


# ---------------------------------------------------------------------------
# validate_bits
# ---------------------------------------------------------------------------

class TestValidateBits:
    def test_all_zeros(self):
        assert validate_bits(b'\x00\x00\x00') == [0, 0, 0]

    def test_all_ones(self):
        assert validate_bits(b'\x01\x01\x01') == [1, 1, 1]

    def test_mixed(self):
        assert validate_bits(b'\x00\x01\x00\x01') == [0, 1, 0, 1]

    def test_empty(self):
        assert validate_bits(b'') == []

    def test_invalid_byte_raises(self):
        with pytest.raises(ValueError, match='0x41'):
            validate_bits(b'\x00\x41\x01')

    def test_invalid_byte_offset_in_message(self):
        with pytest.raises(ValueError, match='offset 2'):
            validate_bits(b'\x00\x01\xFF')


# ---------------------------------------------------------------------------
# parse_text_bits
# ---------------------------------------------------------------------------

class TestParseTextBits:
    def test_simple(self):
        assert parse_text_bits('0101') == [0, 1, 0, 1]

    def test_whitespace_skipped(self):
        assert parse_text_bits('01 01\n10\t10') == [0, 1, 0, 1, 1, 0, 1, 0]

    def test_empty(self):
        assert parse_text_bits('') == []

    def test_invalid_character_raises(self):
        with pytest.raises(ValueError, match="'2'"):
            parse_text_bits('0102')


# ---------------------------------------------------------------------------
# detect_format
# ---------------------------------------------------------------------------

class TestDetectFormat:
    def test_binary_zeros_ones(self):
        assert detect_format(b'\x00\x01\x00\x01') == 'binary'

    def test_text_ascii(self):
        assert detect_format(b'01010110') == 'text'

    def test_text_with_newline(self):
        assert detect_format(b'0101\n1010') == 'text'

    def test_empty_defaults_binary(self):
        assert detect_format(b'') == 'binary'

    def test_mixed_high_bytes_is_binary(self):
        # 0xFF is not a valid text byte
        assert detect_format(b'\xFF\x00\x01') == 'binary'


# ---------------------------------------------------------------------------
# bits_to_dec
# ---------------------------------------------------------------------------

class TestBitsToDec:
    def test_zero(self):
        assert bits_to_dec([0, 0, 0, 0, 0, 0, 0, 0]) == 0

    def test_max_byte(self):
        assert bits_to_dec([1, 1, 1, 1, 1, 1, 1, 1]) == 255

    def test_known_value_A(self):
        # 'A' = 0x41 = 0b01000001
        assert bits_to_dec([0, 1, 0, 0, 0, 0, 0, 1]) == 0x41

    def test_known_value_0xA5(self):
        # 0xA5 = 0b10100101
        assert bits_to_dec([1, 0, 1, 0, 0, 1, 0, 1]) == 0xA5

    def test_invert(self):
        # 0x41 inverted -> 0xBE
        assert bits_to_dec([0, 1, 0, 0, 0, 0, 0, 1], invert=True) == 0xBE

    def test_reverse(self):
        # [0,1,0,0,0,0,0,1] reversed -> [1,0,0,0,0,0,1,0] = 0x82
        assert bits_to_dec([0, 1, 0, 0, 0, 0, 0, 1], reverse=True) == 0x82

    def test_invert_and_reverse(self):
        bits = [0, 1, 0, 0, 0, 0, 0, 1]
        inverted = [1, 0, 1, 1, 1, 1, 1, 0]
        reversed_inverted = list(reversed(inverted))
        expected = 0
        for b in reversed_inverted:
            expected = (expected << 1) | b
        assert bits_to_dec(bits, invert=True, reverse=True) == expected

    def test_single_bit_one(self):
        assert bits_to_dec([1]) == 1

    def test_single_bit_zero(self):
        assert bits_to_dec([0]) == 0

    def test_empty_list(self):
        assert bits_to_dec([]) == 0


# ---------------------------------------------------------------------------
# decode_manchester  — IEEE convention
# ---------------------------------------------------------------------------

def _manchester_encode_ieee(bits: list) -> list:
    """Encode bits using IEEE 802.3 convention: 0 -> [1,0], 1 -> [0,1]."""
    encoded = []
    for b in bits:
        if b == 0:
            encoded += [1, 0]
        else:
            encoded += [0, 1]
    return encoded


class TestDecodeManchesterIEEE:
    def _encode_bytes(self, byte_values: list) -> list:
        bits = []
        for byte in byte_values:
            for shift in range(7, -1, -1):
                bits.append((byte >> shift) & 1)
        return _manchester_encode_ieee(bits)

    def test_single_byte_A(self):
        # 'A' = 0x41
        encoded = self._encode_bytes([0x41])
        result = decode_manchester(encoded, num_data_bytes=1, convention='ieee')
        assert result.num_packets == 1
        assert result.manchester_errors == 0
        assert result.packet_bytes[0] == [0x41]

    def test_single_byte_zero(self):
        encoded = self._encode_bytes([0x00])
        result = decode_manchester(encoded, num_data_bytes=1)
        assert result.packet_bytes[0] == [0x00]

    def test_single_byte_max(self):
        encoded = self._encode_bytes([0xFF])
        result = decode_manchester(encoded, num_data_bytes=1)
        assert result.packet_bytes[0] == [0xFF]

    def test_multi_byte_hello(self):
        msg = b'Hello'
        encoded = self._encode_bytes(list(msg))
        result = decode_manchester(encoded, num_data_bytes=len(msg))
        assert result.num_packets == 1
        assert result.manchester_errors == 0
        decoded_bytes = result.packet_bytes[0]
        assert bytes(decoded_bytes) == msg

    def test_two_packets(self):
        # Two separate packets, each containing 'Hi'
        msg = b'Hi'
        encoded = self._encode_bytes(list(msg)) * 2
        result = decode_manchester(encoded, num_data_bytes=len(msg))
        assert result.num_packets == 2
        assert bytes(result.packet_bytes[0]) == msg
        assert bytes(result.packet_bytes[1]) == msg

    def test_manchester_error_detection(self):
        # Inject a pair [0, 0] (both same -> error)
        # Encode 'A' then corrupt the first pair to [0, 0]
        encoded = self._encode_bytes([0x41])
        encoded[0] = 0
        encoded[1] = 0  # now both are 0 -> violation
        result = decode_manchester(encoded, num_data_bytes=1)
        assert result.manchester_errors == 1

    def test_no_packets_if_input_too_short(self):
        result = decode_manchester([0, 1], num_data_bytes=2)
        assert result.num_packets == 0

    def test_invert_flag(self):
        # Encode 0x00, then invert -> should decode as 0xFF
        encoded = self._encode_bytes([0x00])
        result = decode_manchester(encoded, num_data_bytes=1, invert=True)
        assert result.packet_bytes[0] == [0xFF]

    def test_incomplete_bytes_counted(self):
        # Feed decoded bits that aren't a multiple of 8 by injecting raw bits
        # We'll use 15 Manchester-encoded bits (yields 7 decoded bits -> incomplete)
        # Easiest: encode 1 byte (16 raw bits), then drop the last 2 raw bits
        encoded = self._encode_bytes([0x41])
        truncated = encoded[:-2]  # 14 raw bits -> 7 decoded bits
        # Manually call decode with a crafted packet_size=14 scenario
        # Use num_data_bytes=1 but shorten the input so no full packet forms,
        # then test incomplete_bytes via a direct decoded_packet injection.
        # Simpler: just verify the counter via packet that has leftover bits.
        # We construct two bytes encoded = 32 raw bits, then strip 2 -> 30 raw bits.
        # With num_data_bytes=1 (packet_size=16): 30//16=1 packet, leaving 14 bits.
        encoded2 = self._encode_bytes([0x41, 0x42])  # 32 raw bits
        truncated2 = encoded2[:-2]                   # 30 raw bits -> 1 packet (16 bits), 14 leftover
        result = decode_manchester(truncated2, num_data_bytes=1)
        # 1 full packet (16 raw bits -> 8 decoded bits -> 1 byte), no incomplete
        assert result.num_packets == 1
        assert result.incomplete_bytes == 0


# ---------------------------------------------------------------------------
# decode_manchester  — Thomas convention
# ---------------------------------------------------------------------------

def _manchester_encode_thomas(bits: list) -> list:
    """G.E. Thomas convention: 1 -> [1,0], 0 -> [0,1]."""
    encoded = []
    for b in bits:
        if b == 1:
            encoded += [1, 0]
        else:
            encoded += [0, 1]
    return encoded


class TestDecodeManchesterThomas:
    def _encode_bytes(self, byte_values: list) -> list:
        bits = []
        for byte in byte_values:
            for shift in range(7, -1, -1):
                bits.append((byte >> shift) & 1)
        return _manchester_encode_thomas(bits)

    def test_single_byte_A(self):
        encoded = self._encode_bytes([0x41])
        result = decode_manchester(encoded, num_data_bytes=1, convention='thomas')
        assert result.packet_bytes[0] == [0x41]

    def test_cross_convention_mismatch(self):
        # Thomas-encoded data decoded with IEEE convention should NOT match
        encoded = self._encode_bytes([0x41])
        result = decode_manchester(encoded, num_data_bytes=1, convention='ieee')
        assert result.packet_bytes[0] != [0x41]


@pytest.mark.parametrize("size", [0, -1, 1.5, True])
def test_invalid_packet_size(size):
    with pytest.raises(ValueError, match="positive integer"):
        decode_manchester([], size)


def test_unknown_convention():
    with pytest.raises(ValueError, match="convention"):
        decode_manchester([], 1, convention="ieee802")


@pytest.mark.parametrize("tail", [0, 1, 15])
def test_trailing_bits_are_independent_of_transition_errors(tail):
    from manchester_decoder import DecodeResult, decode_manchester

    result = decode_manchester([0, 0] + [1, 0] * 7 + [1] * tail, 1)
    assert isinstance(result, DecodeResult)
    assert result.trailing_bits == tail
    assert result.incomplete_bytes == result.manchester_errors == 1
    assert result.num_packets == 1


def test_capture_shorter_than_one_packet():
    result = decode_manchester([1, 0], 1)
    assert result.trailing_bits == 2
    assert result.num_packets == result.incomplete_bytes == result.manchester_errors == 0
