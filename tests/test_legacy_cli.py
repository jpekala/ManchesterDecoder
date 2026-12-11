import subprocess
import sys
from pathlib import Path


def test_legacy_cli_keeps_partial_bytes(tmp_path):
    # IEEE 'A', then seven valid ones and a transition error.
    capture = tmp_path / "capture.bin"
    capture.write_bytes(bytes(map(int, "1001101010101001" + "01" * 7 + "00")))
    script = Path(__file__).resolve().parents[1] / "packet_parser_stub.py"
    report = subprocess.check_output(
        [sys.executable, script, "--fileName", capture, "--dataBytes", "1"],
        text=True,
    )
    assert "Manchester decode errors = 1" in report
    assert "Incomplete bytes captured =  1" in report
    assert report.endswith("A\x7f\n")
