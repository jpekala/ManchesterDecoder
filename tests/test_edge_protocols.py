"""Reference waveforms for the public signal and protocol APIs."""

import subprocess
import sys

import pytest

from manchester_decoder import decode_differential, decode_manchester, decode_rc5, parse_edge_csv


def waveform(symbols, half_us, jitter=0):
    rows = ["timestamp_us,level", f"0,{symbols[0]}"]
    for index in range(1, len(symbols)):
        if symbols[index] != symbols[index - 1]:
            rows.append(f"{index * half_us + (-1)**index * jitter},{symbols[index]}")
    rows.append(f"{len(symbols) * half_us},")
    return "\n".join(rows)


@pytest.mark.parametrize("jitter", [0, 4])
def test_timed_capture_decodes_ab(jitter):
    symbols = "10011010101010011001101010100110"
    levels = parse_edge_csv(waveform(symbols, 50, jitter), 10000)
    assert decode_manchester(levels, 2).packet_bytes == [[65, 66]]


@pytest.mark.parametrize("csv,rate,tolerance,reason", [
    ("0,1\n64,", 10000, 0.2, "64 us"),
    ("0,1\n0,", 10000, 0.2, "increase"),
    ("0,1", 10000, 0.2, "final timestamp"),
    ("0,1\n50,1", 10000, 0.2, "change"),
    ("0,1\n50,\n100,0", 10000, 0.2, "after capture end"),
    ("0,1\n50,", 0, 0.2, "bit_rate"),
    ("0,1\n50,", 10000, 0.5, "tolerance"),
])
def test_invalid_timing(csv, rate, tolerance, reason):
    with pytest.raises(ValueError, match=reason):
        parse_edge_csv("timestamp_us,level\n" + csv, rate, tolerance=tolerance)


def test_differential_reference_and_polarity():
    symbols = [0, 1, 1, 0, 0, 1, 0, 1]
    assert decode_differential(symbols, previous_level=1) == [0, 1, 1, 0]
    assert decode_differential([1 - s for s in symbols], previous_level=0) == [0, 1, 1, 0]
    assert decode_differential(symbols) == [None, 1, 1, 0]


@pytest.mark.parametrize("toggle", [0, 1])
@pytest.mark.parametrize("command", [17, 81])
def test_rc5_fields(toggle, command):
    raw = f"1{int(command < 64)}{toggle}00101{command % 64:06b}"
    levels = [int(v) for bit in raw for v in ("01" if bit == "1" else "10")]
    frame = decode_rc5(levels)
    assert frame.raw_bits == tuple(map(int, raw))
    assert (frame.address, frame.command, frame.toggle) == (5, command, toggle)
    assert decode_rc5([1 - s for s in levels], active_low=True) == frame


def test_protocol_errors():
    with pytest.raises(ValueError, match="raw offset 2"):
        decode_differential([1, 0, 1, 1])
    with pytest.raises(ValueError, match="incomplete pair"):
        decode_differential([1])
    with pytest.raises(ValueError, match="28"):
        decode_rc5([0, 1])
    with pytest.raises(ValueError, match="start bit"):
        decode_rc5([1, 0] * 14)


@pytest.mark.parametrize("symbols,half_us,options,expected", [
    ("1001101010101001", 50, ["-d", "1", "--bit-rate", "10000"], "\nA\n"),
    ("01100101", 50, ["--protocol", "differential", "--bit-rate", "10000"], "?110"),
    ("0101011010011001100110101001", 889, ["--protocol", "rc5"],
     "address=5 command=17 toggle=1 bits=11100101010001"),
])
def test_cli_edge_input(tmp_path, symbols, half_us, options, expected):
    capture = tmp_path / "capture.csv"
    capture.write_text(waveform(symbols, half_us))
    report = subprocess.check_output([sys.executable, "-m", "manchester_decoder",
                                      "-f", capture, "--no-clear", *options], text=True)
    assert expected in report
