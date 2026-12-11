#!/usr/bin/env python3
"""Compatibility entry point for running the decoder from a checkout."""

from manchester_decoder.cli import build_parser, clear_screen, main

if __name__ == "__main__":
    raise SystemExit(main())
