#!/usr/bin/env python3
"""Legacy binary-file CLI backed by the shared Manchester decoder."""

import argparse
import sys
from pathlib import Path

from manchester_decoder.core import bits_to_dec, decode_manchester, validate_bits


def main() -> int:
    parser = argparse.ArgumentParser(description="Decode Manchester-encoded binary data.")
    parser.add_argument("-f", "--fileName", required=True, type=Path)
    parser.add_argument("-d", "--dataBytes", required=True, type=int)
    args = parser.parse_args()
    if args.dataBytes <= 0:
        parser.error("--dataBytes must be positive")
    try:
        bits = validate_bits(args.fileName.read_bytes())
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    result = decode_manchester(bits, args.dataBytes)
    print(f"Manchester decode errors = {result.manchester_errors}")
    print(f"Incomplete bytes captured =  {result.incomplete_bytes}")
    print("Decoded Message: ")
    for packet, decoded in zip(result.packet_bytes, result.decoded_packets):
        sys.stdout.write("".join(map(chr, packet)))
        # The legacy report also emits a character for a final partial byte.
        remainder = len(decoded) % 8
        if remainder:
            sys.stdout.write(chr(bits_to_dec(decoded[-remainder:])))
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
