"""Decode Manchester-encoded packets."""

from ._version import __version__
from .core import DecodeResult, decode_manchester
from .edges import parse_edge_csv
from .protocols import RC5Frame, decode_differential, decode_rc5


__all__ = ["DecodeResult", "decode_manchester", "parse_edge_csv", "decode_differential", "RC5Frame", "decode_rc5"]
