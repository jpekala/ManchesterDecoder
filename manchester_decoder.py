#!/usr/bin/env python3
"""
Manchester Decoder — CLI entry point.

Usage examples:
  python manchester_decoder.py -f data.bin -d 14
  python manchester_decoder.py -f data.txt -d 14 --format text
  python manchester_decoder.py -f data.bin -d 14 --output hex --verbose
  python manchester_decoder.py -f data.bin -d 14 --convention thomas --invert
  python manchester_decoder.py -f data.bin -d 14 --output hex -o results.txt
"""

from __future__ import annotations

import os
import sys
import argparse
from typing import Optional

from decoder.core import validate_bits, parse_text_bits, detect_format, decode_manchester
from decoder.utils import print_results


# ---------------------------------------------------------------------------
# Screen utilities
# ---------------------------------------------------------------------------

def clear_screen() -> None:
    """Clear the terminal — works on Windows (cls) and Unix (clear)."""
    os.system('cls' if os.name == 'nt' else 'clear')


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='manchester_decoder.py',
        description='Decode Manchester-encoded binary data.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Manchester encoding conventions:
  ieee   (default) — second bit of each transition pair is the data bit
                     (IEEE 802.3: 0→10, 1→01)
  thomas           — first bit of each transition pair is the data bit
                     (G.E. Thomas: 0→01, 1→10)

Examples:
  %(prog)s -f data.bin -d 14
  %(prog)s -f data.txt -d 14 --format text
  %(prog)s -f data.bin -d 14 --output hex --verbose
  %(prog)s -f data.bin -d 14 --convention thomas --invert
  %(prog)s -f data.bin -d 14 --output hex -o results.txt
""",
    )

    # --- Required ---
    parser.add_argument(
        '-f', '--file',
        required=True,
        metavar='FILE',
        help='Input file containing Manchester-encoded bits.',
    )
    parser.add_argument(
        '-d', '--data-bytes',
        required=True,
        type=int,
        metavar='N',
        help='Number of data bytes per packet (e.g. 14).',
    )

    # --- Input format ---
    parser.add_argument(
        '--format',
        choices=['auto', 'binary', 'text'],
        default='auto',
        help=(
            'Input format. '
            '"binary": each byte is 0x00 or 0x01 (original format). '
            '"text": file contains ASCII "0" and "1" characters. '
            '"auto": detect automatically (default).'
        ),
    )

    # --- Decode options ---
    parser.add_argument(
        '--convention',
        choices=['ieee', 'thomas'],
        default='ieee',
        help='Manchester convention to use (default: ieee).',
    )
    parser.add_argument(
        '--invert',
        action='store_true',
        help='Invert all decoded bits before byte conversion.',
    )

    # --- Output options ---
    parser.add_argument(
        '--output',
        choices=['ascii', 'hex', 'binary'],
        default='ascii',
        help='Output format for decoded data (default: ascii).',
    )
    parser.add_argument(
        '-o', '--output-file',
        metavar='FILE',
        help='Write decoded output to this file instead of stdout.',
    )
    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Show per-packet detail alongside the summary.',
    )
    parser.add_argument(
        '--no-clear',
        action='store_true',
        help='Do not clear the screen before printing results.',
    )

    return parser


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    # Validate data-bytes
    if args.data_bytes <= 0:
        print(
            f'ERROR: --data-bytes must be a positive integer, got {args.data_bytes}.',
            file=sys.stderr,
        )
        return 1

    # Read input file
    try:
        with open(args.file, 'rb') as fh:
            raw_data = fh.read()
    except FileNotFoundError:
        print(f'ERROR: File not found: {args.file}', file=sys.stderr)
        return 1
    except PermissionError:
        print(f'ERROR: Permission denied reading: {args.file}', file=sys.stderr)
        return 1
    except OSError as exc:
        print(f'ERROR: Could not read file: {exc}', file=sys.stderr)
        return 1

    if not raw_data:
        print('ERROR: Input file is empty.', file=sys.stderr)
        return 1

    # Determine format and parse to a flat bit list
    fmt = args.format if args.format != 'auto' else detect_format(raw_data)
    try:
        if fmt == 'text':
            bits = parse_text_bits(raw_data.decode('ascii', errors='replace'))
        else:
            bits = validate_bits(raw_data)
    except ValueError as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1

    # Decode
    result = decode_manchester(
        bits=bits,
        num_data_bytes=args.data_bytes,
        convention=args.convention,
        invert=args.invert,
    )

    if result.num_packets == 0:
        print(
            'WARNING: No complete packets found. '
            'Check --data-bytes value vs input length '
            f'({len(bits)} raw bits, need multiples of {args.data_bytes * 2 * 8}).',
            file=sys.stderr,
        )

    # Clear screen unless suppressed
    if not args.no_clear:
        clear_screen()

    # Write results
    out_fh = None
    try:
        if args.output_file:
            out_fh = open(args.output_file, 'w', encoding='utf-8')
            out = out_fh
        else:
            out = sys.stdout

        print_results(
            result,
            output_mode=args.output,
            verbose=args.verbose,
            out=out,
        )
    except OSError as exc:
        print(f'ERROR: Could not write output file: {exc}', file=sys.stderr)
        return 1
    finally:
        if out_fh:
            out_fh.close()

    return 0


if __name__ == '__main__':
    sys.exit(main())
