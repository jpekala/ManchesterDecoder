"""Frame recovery and aligned diagnostic output through the API and CLI."""

import subprocess
import sys

import pytest

from manchester_decoder import decode_manchester
from manchester_decoder.core import parse_text_bits

A = "1001101010101001"
B = "1001101010100110"
SYNC = "00001111"


def test_bad_pair_preserves_next_byte():
    bits = parse_text_bits("00" + A[2:] + B)
    result = decode_manchester(bits, 2, preserve_alignment=True)
    assert result.packet_bytes == [[None, ord("B")]]
    assert result.decoded_packets[0][:8] == [None, 1, 0, 0, 0, 0, 0, 1]
    assert result.error_offsets == [0]
    assert result.manchester_errors == 1
    assert result.incomplete_bytes == 0
    assert decode_manchester(bits, 2).packet_bytes == [[0x82]]


def test_sync_recovers_next_packet_from_truncated_payload():
    # Start mid-frame, get A, lose part of the second frame, and recover B.
    capture = "101" + SYNC + A + SYNC + A[:6] + SYNC + B + "10"
    result = decode_manchester(parse_text_bits(capture), 1, sync_word=SYNC)
    assert result.packet_bytes == [[ord("A")], [ord("B")]]
    assert result.sync_offsets == [3, 41]
    assert result.discarded_sync_offsets == [27]
    assert result.trailing_bits == 2
    assert result.num_packets == 2


@pytest.mark.parametrize("capture", [A, SYNC, SYNC + B[:-1], ""])
def test_no_complete_frame(capture):
    result = decode_manchester(parse_text_bits(capture), 1, sync_word=SYNC)
    assert result.sync_offsets == result.packet_bytes == []
    assert result.trailing_bits == len(capture)


@pytest.mark.parametrize("word", ["", "02", "01 10"])
def test_invalid_sync_word(word):
    with pytest.raises(ValueError, match="sync_word"):
        decode_manchester([], 1, sync_word=word)


@pytest.mark.parametrize("mode,expected", [
    ("ascii", "?B"), ("hex", "?? 42"), ("binary", "???????? 01000010"),
])
def test_cli_framed_diagnostics(tmp_path, mode, expected):
    capture = tmp_path / "capture.txt"
    capture.write_text("101" + SYNC + "00" + A[2:] + B)
    output = subprocess.check_output([
        sys.executable, "-m", "manchester_decoder", "-f", str(capture), "-d", "2",
        "--sync-word", SYNC, "--preserve-alignment", "--verbose", "--no-clear",
        "--output", mode,
    ], text=True)
    assert "Sync offsets: 3" in output
    assert "Invalid pair offsets: 11" in output
    assert expected in output
