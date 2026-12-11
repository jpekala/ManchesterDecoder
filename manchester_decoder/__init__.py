"""Decode Manchester-encoded packets."""

from ._version import __version__
from .core import DecodeResult, decode_manchester


__all__ = ["DecodeResult", "decode_manchester"]
