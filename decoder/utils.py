"""
Output formatting utilities for the Manchester decoder.

Supported output modes:
  ascii   — decoded bytes rendered as ASCII characters (original behaviour)
  hex     — hex dump with ASCII sidebar (16 bytes per line)
  binary  — space-separated 8-bit binary strings
"""

from __future__ import annotations

import sys
from typing import List, TextIO

from .core import DecodeResult


# ---------------------------------------------------------------------------
# Formatters
# ---------------------------------------------------------------------------

def format_hex_dump(byte_list: List[int], bytes_per_line: int = 16) -> str:
    """Return a hex dump string with offset, hex columns, and ASCII sidebar."""
    lines = []
    for i in range(0, len(byte_list), bytes_per_line):
        chunk = byte_list[i:i + bytes_per_line]
        hex_part = ' '.join(f'{b:02X}' for b in chunk)
        ascii_part = ''.join(chr(b) if 32 <= b < 127 else '.' for b in chunk)
        # Pad hex columns so the ASCII sidebar aligns consistently
        hex_col_width = bytes_per_line * 3 - 1
        lines.append(f'{i:08X}  {hex_part:<{hex_col_width}}  |{ascii_part}|')
    return '\n'.join(lines)


def format_binary(byte_list: List[int]) -> str:
    """Return bytes formatted as space-separated 8-bit binary strings."""
    return ' '.join(f'{b:08b}' for b in byte_list)


def format_ascii(byte_list: List[int]) -> str:
    """Return bytes as an ASCII string (non-printable bytes become '.')."""
    return ''.join(chr(b) if 32 <= b < 127 else '.' for b in byte_list)


# ---------------------------------------------------------------------------
# Report printer
# ---------------------------------------------------------------------------

def print_results(
    result: DecodeResult,
    output_mode: str = 'ascii',
    verbose: bool = False,
    out: TextIO = sys.stdout,
) -> None:
    """
    Print the full decode report to *out*.

    Args:
        result:      Populated DecodeResult from decode_manchester().
        output_mode: 'ascii', 'hex', or 'binary'.
        verbose:     Also print per-packet detail.
        out:         Output stream (defaults to stdout).
    """
    sep = '-' * 44
    print(sep, file=out)
    print('  Manchester Decoder Results', file=out)
    print(sep, file=out)
    print(f'  Packets found:            {result.num_packets}', file=out)
    print(f'  Manchester decode errors: {result.manchester_errors}', file=out)
    print(f'  Incomplete bytes:         {result.incomplete_bytes}', file=out)
    print(sep, file=out)
    print(file=out)

    # Flatten all packet bytes for non-verbose modes
    all_bytes = [b for pkt in result.packet_bytes for b in pkt]

    if not all_bytes:
        print('  (no bytes decoded)', file=out)
        return

    if output_mode == 'ascii':
        print('Decoded Message:', file=out)
        print(file=out)
        print(''.join(chr(b) for b in all_bytes), file=out)

    elif output_mode == 'hex':
        if verbose:
            for idx, pkt_bytes in enumerate(result.packet_bytes):
                print(f'Packet {idx}:', file=out)
                print(format_hex_dump(pkt_bytes), file=out)
                print(file=out)
        else:
            print('Hex Dump:', file=out)
            print(file=out)
            print(format_hex_dump(all_bytes), file=out)

    elif output_mode == 'binary':
        if verbose:
            for idx, pkt_bytes in enumerate(result.packet_bytes):
                print(f'Packet {idx}:', file=out)
                print(format_binary(pkt_bytes), file=out)
                print(file=out)
        else:
            print('Binary Output:', file=out)
            print(file=out)
            print(format_binary(all_bytes), file=out)

    # Per-packet detail appended to ascii mode when verbose
    if verbose and output_mode == 'ascii':
        print(file=out)
        print('Per-Packet Detail:', file=out)
        for idx, pkt_bytes in enumerate(result.packet_bytes):
            hex_str = ' '.join(f'{b:02X}' for b in pkt_bytes)
            ascii_str = format_ascii(pkt_bytes)
            print(f'  Packet {idx:>3}: [{hex_str}]  "{ascii_str}"', file=out)
