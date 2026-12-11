"""Decoders operating on half-bit-aligned digital levels."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from .core import bits_to_dec


def _pairs(symbols: Sequence[int]) -> Iterator[tuple[int, int]]:
    if len(symbols) % 2:
        raise ValueError(f"incomplete pair at raw offset {len(symbols) - 1}")
    for offset in range(0, len(symbols), 2):
        first, second = symbols[offset:offset + 2]
        if (first, second) not in ((0, 1), (1, 0)):
            raise ValueError(f"invalid Manchester pair at raw offset {offset}")
        yield first, second


def decode_differential(symbols: Sequence[int], *, previous_level: int | None = None
                        ) -> list[int | None]:
    """Decode aligned pairs. A boundary transition gives zero, its absence one.

    Without the level before the capture the first bit is unknown (None).
    """
    if previous_level not in (None, 0, 1):
        raise ValueError("previous_level must be 0, 1 or None")
    bits = []
    for first, second in _pairs(symbols):
        bits.append(None if previous_level is None else int(first == previous_level))
        previous_level = second
    return bits


@dataclass(frozen=True)
class RC5Frame:
    raw_bits: tuple[int, ...]
    address: int
    command: int
    toggle: int


def decode_rc5(symbols: Sequence[int], *, active_low: bool = False) -> RC5Frame:
    """Decode one aligned 14-bit RC-5 envelope frame, including field-bit commands."""
    if len(symbols) != 28:
        raise ValueError("RC-5 requires one 14-bit frame (28 half-bit symbols)")
    bits = tuple(second ^ active_low for _, second in _pairs(symbols))
    if bits[0] != 1:
        raise ValueError("invalid RC-5 start bit; check frame alignment and polarity")
    command = ((1 - bits[1]) << 6) | bits_to_dec(list(bits[8:]))
    return RC5Frame(bits, bits_to_dec(list(bits[3:8])), command, bits[2])
