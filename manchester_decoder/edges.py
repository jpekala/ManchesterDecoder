"""Convert timestamped digital level changes to Manchester half-bit symbols."""

import csv
import math
from io import StringIO


def parse_edge_csv(text: str, bit_rate: float, *, tolerance: float = 0.2) -> list[int]:
    """Read timestamp_us,level CSV with a final timestamp and empty level.

    The first row begins a half-bit. Each level lasts until the next row.
    Tolerance is an absolute fraction of one nominal half-bit interval.
    """
    if not math.isfinite(bit_rate) or bit_rate <= 0:
        raise ValueError("bit_rate must be positive and finite")
    if not math.isfinite(tolerance) or not 0 <= tolerance < 0.5:
        raise ValueError("tolerance must be in [0, 0.5) half-bits")

    rows = csv.reader(StringIO(text.strip()))
    if next(rows, None) != ["timestamp_us", "level"]:
        raise ValueError("expected CSV header timestamp_us,level")
    half_bit_us = 500_000 / bit_rate
    symbols = []
    previous_time = None
    previous_level = None
    for line, row in enumerate(rows, 2):
        if len(row) != 2:
            raise ValueError(f"expected timestamp_us,level on line {line}")
        timestamp = float(row[0])
        if not math.isfinite(timestamp):
            raise ValueError(f"invalid timestamp on line {line}")
        level = row[1].strip()
        if level not in ("0", "1", ""):
            raise ValueError(f"invalid level on line {line}")
        if previous_time is not None:
            if previous_level is None:
                raise ValueError("unexpected row after capture end")
            if timestamp <= previous_time:
                raise ValueError(f"timestamps must increase on line {line}")
            units = (timestamp - previous_time) / half_bit_us
            count = 1 if units < 1.5 else 2
            if abs(units - count) > tolerance + 1e-12:
                raise ValueError(f"timing error at {timestamp:g} us: interval from "
                                 f"{previous_time:g} us spans {units:.3f} half-bits")
            symbols.extend([previous_level] * count)
            if level == str(previous_level):
                raise ValueError(f"expected a level change at {timestamp:g} us")
        elif not level:
            raise ValueError("expected initial level before capture end")
        previous_level = int(level) if level else None
        previous_time = timestamp
    if previous_level is not None or not symbols:
        raise ValueError("expected an initial level and a final timestamp with empty level")
    return symbols
