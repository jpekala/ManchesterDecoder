# Manchester Decoder

Decode Manchester-encoded captures from a Python program or the `manchester-decode` command. Read binary symbols, text bits, or timestamped edges. Decode fixed-size Manchester packets, Differential Manchester bits, or a 14-bit RC-5 infrared frame.

## What is Manchester Encoding?

Manchester encoding is a line code used in data communications where each bit is represented by a transition rather than a level. Each logical bit occupies two symbols (a transition pair):

| Convention | Logical 0 | Logical 1 |
|---|---|---|
| **IEEE 802.3** (default) | `1 0` | `0 1` |
| **G.E. Thomas** | `0 1` | `1 0` |

If both symbols in a pair are identical (no transition), that is a Manchester decode error.

## Requirements

The package requires Python 3.10 or newer and uses only the standard library at runtime. Development uses CPython 3.15.2 and pytest 9.2.0.

## Installation

Install the library from [PyPI](https://pypi.org/project/manchester-decoder/) in your active virtual environment.

```bash
python -m pip install manchester-decoder
```

Import it as `manchester_decoder`. For an isolated install of the `manchester-decode` command, use pipx.

```bash
pipx install manchester-decoder
manchester-decode --help
```

To install from a checkout or extracted source archive, run `python -m pip install .` from the project directory.

## Usage

```bash
printf '1001101010101001' > capture.txt
manchester-decode -f capture.txt -d 1 --no-clear
```

This decodes one packet to `A`. You can also invoke the installed CLI with `python -m manchester_decoder`. From a checkout, `python manchester_decoder.py` accepts the same arguments.

## Python API

```python
from manchester_decoder import DecodeResult, decode_manchester
from manchester_decoder.core import parse_text_bits

bits = parse_text_bits("1001101010101001 10")
result: DecodeResult = decode_manchester(bits, num_data_bytes=1)
assert result.packet_bytes == [[65]]
assert result.trailing_bits == 2
assert result.incomplete_bytes == result.manchester_errors == 0
```

Supply a list of encoded 0 and 1 integers, a positive integer packet size in bytes, and optionally `convention="thomas"` or `invert=True`. Invalid sizes and unknown conventions raise `ValueError`. Use `validate_bits` from `manchester_decoder.core` to parse a binary capture.

## Timestamped edges, Differential Manchester and RC-5 (2.3.0)

### Read a digital edge capture

Use the CSV header `timestamp_us,level`. The first row gives the level at the
start of the first half-bit. Each subsequent edge gives its timestamp in
microseconds and the **new** level. Finish with the capture end time and an
empty level so the decoder can measure the final run. Timestamps must increase.
Crop to the signal of interest, including the entire first and last half-bit.

At 10,000 data bits per second each half-bit lasts 50 µs. For example:

```python
from manchester_decoder import parse_edge_csv, decode_differential

csv_text = "timestamp_us,level\n0,0\n50,1\n150,0\n200,"
symbols = parse_edge_csv(csv_text, bit_rate=10_000, tolerance=0.2)
assert symbols == [0, 1, 1, 0]
assert decode_differential(symbols, previous_level=1) == [0, 1]
```

The reader accepts runs of one or two half-bits. The tolerance is measured
in half-bit periods: `0.2` allows ±10 µs around either 50 or 100 µs in this
example. A timing error identifies the offending interval. Use a fraction from
zero to less than 0.5. Long idle gaps should be trimmed or split into frames.

### Decode Differential Manchester

A transition at the start of a bit means zero; no boundary transition means one.
Every bit still needs a midpoint transition. Supply the signal level immediately
before the first bit when known. Omitting it yields `None` for the first bit
(`?` in the CLI). The decoder assumes pair alignment and raises `ValueError`
on a missing midpoint or an odd number of symbols. Inverting all levels,
including the previous level, gives the same payload.

```bash
manchester-decode -f edges.csv --format edges --bit-rate 10000 --tolerance 0.2 --protocol differential --previous-level 1
```

Use the same edge reader for ordinary Manchester packets with
`manchester-decode -f edges.csv --bit-rate 10000 -d 1`, or pass its returned
symbols to `decode_manchester` in Python.

### Decode an RC-5 remote-control frame

The [example edge capture](https://github.com/jpekala/ManchesterDecoder/blob/v2.3.0/examples/rc5.csv) is a synthetic demodulated infrared
envelope with 889 µs half-bits. From the checkout, both entry points decode it:

```bash
manchester-decode -f examples/rc5.csv --protocol rc5 --no-clear
# RC-5 address=5 command=17 toggle=1 bits=11100101010001
```

```python
from pathlib import Path
from manchester_decoder import parse_edge_csv, decode_rc5

levels = parse_edge_csv(Path("examples/rc5.csv").read_text(), bit_rate=500_000 / 889)
frame = decode_rc5(levels)
assert (frame.address, frame.command, frame.toggle) == (5, 17, 1)
assert len(frame.raw_bits) == 14
```

Supply one complete frame, including the leading idle half-bit of the start
bit. A burst is level 1 by default. For a receiver whose output goes low during
a burst, use `active_low=True` or `--active-low`. The CLI uses the nominal
RC-5 rate for edge CSV unless `--bit-rate` is supplied. Text and binary symbol
inputs also work with either protocol. The 14-bit frame includes the field bit
for commands 64–127. Repeated frames from a held button retain their toggle;
compare frames from the same remote to identify a new press. RC-5 returns the
observed toggle on each call.

### Required Arguments

| Argument | Description |
|---|---|
| `-f`, `--file FILE` | Input file containing Manchester-encoded bits |
| `-d`, `--data-bytes N` | Payload bytes per packet, required only for the default Manchester decoder |

### Input Format Options

| Argument | Description |
|---|---|
| `--format edges` | Read timestamped digital levels in CSV format |
| `--format auto` | Auto-detect input format (default) |
| `--format binary` | Each byte in the file is `0x00` or `0x01` (one bit per byte) |
| `--format text` | File contains ASCII `0` and `1` characters |

### Decode Options

| Argument | Description |
|---|---|
| `--convention ieee` | IEEE 802.3 convention — second bit of pair is data (default) |
| `--convention thomas` | G.E. Thomas convention — first bit of pair is data |
| `--invert` | Invert all decoded bits before byte conversion |
| `--preserve-alignment` | Keep unknown bit positions and report invalid pair offsets |
| `--sync-word BITS` | Find each payload after this reserved sequence of raw 0/1 symbols |

### Output Options

| Argument | Description |
|---|---|
| `--output ascii` | Print decoded bytes as ASCII text (default) |
| `--output hex` | Print a hex dump with ASCII sidebar |
| `--output binary` | Print space-separated 8-bit binary strings |
| `-o`, `--output-file FILE` | Write output to a file instead of stdout |
| `--verbose` | Show per-packet detail alongside the summary |
| `--no-clear` | Do not clear the screen before printing results |

## Examples

Decode a binary file with 14 data bytes per packet:
```bash
manchester-decode -f capture.bin -d 14
```

Decode a text file of `0`s and `1`s:
```bash
manchester-decode -f capture.txt -d 14 --format text
```

Hex dump output with per-packet detail:
```bash
manchester-decode -f capture.bin -d 14 --output hex --verbose
```

Use G.E. Thomas convention with inverted bits:
```bash
manchester-decode -f capture.bin -d 14 --convention thomas --invert
```

Save results to a file:
```bash
manchester-decode -f capture.bin -d 14 --output hex -o results.txt
```

## Input File Formats

### Binary format
Each byte in the file represents one encoded bit: `0x00` = 0, `0x01` = 1. This is the original format used when capturing raw bit streams from hardware.

### Text format
A plain text file containing only `0` and `1` characters. Whitespace (spaces, tabs, newlines) is ignored, so formatted bit strings like this are accepted:

```
01101001 01101000 01101001
```

### Auto-detection
Auto-detection recognizes the edge CSV header first. For other files the tool inspects the first 64 bytes of the file. If all bytes are ASCII `0`/`1` or whitespace, text format is assumed; otherwise binary format is assumed.

## Manchester Packet Sizing

The tool divides the input bit stream into fixed-size packets:

```
packet_size = num_data_bytes × 2 × 8
```

Each decoded data byte requires 8 bits; Manchester encoding doubles each bit into a transition pair, so one decoded byte occupies 16 raw bits. The tool processes as many complete packets as the input contains and reports the remaining raw symbol count as `trailing_bits`. Each identical pair inside a complete packet increments `manchester_errors`. In the default mode, after skipping those pairs, a packet with a partial decoded byte increments `incomplete_bytes`. Only whole bytes appear in `packet_bytes`.

## Diagnosing damaged captures (2.2.0)

Use `--preserve-alignment` to keep eight decoded positions per byte. An invalid
pair contributes an unknown bit (`None` in `decoded_packets`), and its byte is
`None` in `packet_bytes`. Later bytes retain their positions. The report displays
an unknown byte as `?` in ASCII, `??` in hex, or `????????` in binary.
`error_offsets` records the zero-based raw symbol index of each bad pair’s first
symbol. Unknown bytes count toward alignment; they do not increment
`incomplete_bytes`.

```bash
printf '101 00001111 0001101010101001 1001101010100110' > damaged.txt
manchester-decode -f damaged.txt -d 2 --sync-word 00001111 --preserve-alignment --output hex --no-clear
```

The marker starts at offset 3. The first payload pair is invalid at offset 11.
The hex output is `?? 42`: the second byte still decodes to `B`.

For captures that start mid-packet, set `--sync-word` to a delimiter reserved
by the protocol. Supply the raw symbols as transmitted, before convention
selection or inversion. The decoder looks for exact, non-overlapping matches
at any raw symbol offset. Each marker begins one fixed-size payload; `-d`
excludes the marker. If the next marker or end of input arrives too soon, the
decoder discards the truncated frame and continues at the next marker. Choose a
pattern that cannot also occur in or across payload data, because an in-band
match starts a new frame.

The Python API accepts both options independently:

```python
bits = parse_text_bits("101 00001111 100110 00001111 1001101010100110")
result = decode_manchester(bits, 1, sync_word="00001111", preserve_alignment=True)
assert result.packet_bytes == [[0x42]]
assert result.discarded_sync_offsets == [3]
assert result.sync_offsets == [17]
```

`sync_offsets` lists markers for complete packets in output order.
`trailing_bits` counts all raw symbols after the last complete payload, or the
entire capture when no payload was recovered. Without a sync word, packet
boundaries start at raw offset zero as before.

## Output Example

```
--------------------------------------------
  Manchester Decoder Results
--------------------------------------------
  Packets found:            1
  Manchester decode errors: 0
  Trailing raw bits:        0
  Incomplete bytes:         0
--------------------------------------------

Decoded Message:

A
```

## Compatibility

The original `packet_parser_stub.py` runs on Python 3 and accepts `--fileName` and `--dataBytes`. Its legacy report includes a character for a partial decoded byte. Both script entry points and the old `decoder.core` and `decoder.utils` imports are available in the checkout and source archive. Use `manchester_decoder` for installed library code.

## Development and verification

```bash
uv python install
uv venv
uv pip install -r requirements.txt
source .venv/bin/activate
python -m pytest
uv build
```

The development pin lives in `.python-version`. The test extra in `pyproject.toml` supplies pytest. The CI workflow exercises Python 3.10 through 3.15. Tests cover both conventions, input validation, transition errors, trailing symbols, output formats, and the legacy CLI.

## History

- **2018** — The original Python 2 decoder read binary captures.
- **2.0** — The Python 3 rewrite added text input, both conventions and multiple output formats.
- **2.1** — The library and installed command share the packet decoder. This release adds packet argument validation, trailing-bit reporting, wheel and source packaging, and a Python 3 compatibility entry point for the original flags.
- **2.2** — Alignment diagnostics and sync-word framing.
- **2.3** — Timestamped edge CSV, Differential Manchester, and RC-5 frame decoding.

## License and release

ManchesterDecoder is distributed under the [MIT License](LICENSE).

The release workflow runs on version tags such as `v2.1.0`. It verifies the
package version, tests and builds the distributions, validates clean installs,
and records SHA-256 hashes. It publishes to TestPyPI first, checks the indexed
package, and then submits the same distributions to the production environment
for approval. Configure Trusted Publishing on each index for
`jpekala/ManchesterDecoder`, workflow `release.yml`, and the respective GitHub
environment (`testpypi` or `pypi`). Configure a required reviewer for `pypi`.

After the public PyPI install checks pass, the workflow compares the wheel and
source archive with PyPI’s SHA-256 hashes. It publishes a GitHub release for the
same tag and verifies both attached files against those hashes.
