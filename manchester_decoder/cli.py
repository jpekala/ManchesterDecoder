#!/usr/bin/env python3
"""
Manchester Decoder — CLI entry point.

Usage examples:
  manchester-decode -f data.bin -d 14
  manchester-decode -f data.txt -d 14 --format text
  manchester-decode -f data.bin -d 14 --output hex --verbose
  manchester-decode -f data.bin -d 14 --convention thomas --invert
  manchester-decode -f data.bin -d 14 --output hex -o results.txt
"""

from __future__ import annotations

import os
import sys
import argparse
from contextlib import nullcontext

from .core import validate_bits, parse_text_bits, detect_format, decode_manchester
from .edges import parse_edge_csv
from .protocols import decode_differential, decode_rc5
from .utils import print_results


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
        type=int,
        metavar='N',
        help='Number of data bytes per packet (e.g. 14).',
    )

    # --- Input format ---
    parser.add_argument(
        '--format',
        choices=['auto', 'binary', 'text', 'edges'],
        default='auto',
        help=(
            'Input format. '
            '"binary": each byte is 0x00 or 0x01 (original format). '
            '"text": file contains ASCII "0" and "1" characters. '
            '"edges": timestamp_us,level CSV. '
            '"auto": detect automatically (default).'
        ),
    )

    parser.add_argument('--protocol', choices=['manchester', 'differential', 'rc5'],
                        default='manchester', help='Decoder to use (default: manchester).')
    parser.add_argument('--bit-rate', type=float, help='Data bits per second for edge CSV.')
    parser.add_argument('--tolerance', type=float, help='Edge tolerance in half-bits (default: 0.2).')
    parser.add_argument('--previous-level', type=int, choices=[0, 1],
                        help='Signal level before the first differential bit.')
    parser.add_argument('--active-low', action='store_true', help='Decode an active-low RC-5 envelope.')

    # --- Decode options ---
    parser.add_argument(
        '--convention',
        choices=['ieee', 'thomas'],
        default=None,
        help='Manchester convention to use (default: ieee).',
    )
    parser.add_argument(
        '--invert',
        action='store_true',
        help='Invert all decoded bits before byte conversion.',
    )

    parser.add_argument('--preserve-alignment', action='store_true',
                        help='Keep invalid bit positions and mark affected bytes as unknown.')
    parser.add_argument('--sync-word', metavar='BITS',
                        help='Reserved raw 0/1 delimiter preceding each fixed-size payload.')

    # --- Output options ---
    parser.add_argument(
        '--output',
        choices=['ascii', 'hex', 'binary'],
        default=None,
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
    if args.protocol == 'manchester' and args.data_bytes is None:
        parser.error('Manchester packet decoding requires --data-bytes')
    if args.protocol != 'manchester' and any((args.data_bytes is not None, args.convention,
                                               args.sync_word is not None, args.preserve_alignment,
                                               args.invert, args.output, args.verbose)):
        parser.error('packet framing, convention, and packet output options require --protocol manchester')
    if args.previous_level is not None and args.protocol != 'differential':
        parser.error('--previous-level requires --protocol differential')
    if args.active_low and args.protocol != 'rc5':
        parser.error('--active-low requires --protocol rc5')
    if args.data_bytes is not None and args.data_bytes <= 0:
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
        if fmt != 'edges' and (args.bit_rate is not None or args.tolerance is not None):
            raise ValueError('--bit-rate and --tolerance require edge CSV input')
        if fmt == 'edges':
            rate = args.bit_rate
            if rate is None and args.protocol == 'rc5':
                rate = 500_000 / 889
            if rate is None:
                raise ValueError('edge CSV input requires --bit-rate')
            bits = parse_edge_csv(raw_data.decode('ascii'), rate,
                                  tolerance=0.2 if args.tolerance is None else args.tolerance)
        elif fmt == 'text':
            bits = parse_text_bits(raw_data.decode('ascii', errors='replace'))
        else:
            bits = validate_bits(raw_data)
        result = None
        if args.protocol == 'rc5':
            frame = decode_rc5(bits, active_low=args.active_low)
            raw = ''.join(map(str, frame.raw_bits))
            message = (f'RC-5 address={frame.address} command={frame.command} '
                       f'toggle={frame.toggle} bits={raw}')
        elif args.protocol == 'differential':
            decoded = decode_differential(bits, previous_level=args.previous_level)
            message = ''.join('?' if bit is None else str(bit) for bit in decoded)
        else:
            result = decode_manchester(
                bits, args.data_bytes, args.convention or 'ieee', args.invert,
                preserve_alignment=args.preserve_alignment, sync_word=args.sync_word,
            )
    except ValueError as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1

    if result is not None and result.num_packets == 0 and args.sync_word is not None:
        print('WARNING: No complete sync-framed packets found.', file=sys.stderr)
    elif result is not None and result.num_packets == 0:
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
    try:
        stream = open(args.output_file, 'w', encoding='utf-8') if args.output_file else nullcontext(sys.stdout)
        with stream as out:
            if result is None:
                print(message, file=out)
            else:
                print_results(result, output_mode=args.output or 'ascii', verbose=args.verbose, out=out)
    except OSError as exc:
        print(f'ERROR: Could not write output file: {exc}', file=sys.stderr)
        return 1

    return 0


if __name__ == '__main__':
    sys.exit(main())
