# Manchester Decoder

A Python 3 command-line tool for decoding Manchester-encoded binary data. Originally written in 2018 and fully refactored in 2026.

## What is Manchester Encoding?

Manchester encoding is a line code used in data communications where each bit is represented by a transition rather than a level. Each logical bit occupies two symbols (a transition pair):

| Convention | Logical 0 | Logical 1 |
|---|---|---|
| **IEEE 802.3** (default) | `1 0` | `0 1` |
| **G.E. Thomas** | `0 1` | `1 0` |

If both symbols in a pair are identical (no transition), that is a Manchester decode error.

## Requirements

- Python 3.8+
- pytest (for running tests)

```
pip install -r requirements.txt
```

## Installation

```bash
git clone https://github.com/jpekala/ManchesterDecoder.git
cd ManchesterDecoder
```

No installation needed — run directly with Python.

## Usage

```
python manchester_decoder.py -f FILE -d N [options]
```

### Required Arguments

| Argument | Description |
|---|---|
| `-f`, `--file FILE` | Input file containing Manchester-encoded bits |
| `-d`, `--data-bytes N` | Number of data bytes per packet (e.g. `14`) |

### Input Format Options

| Argument | Description |
|---|---|
| `--format auto` | Auto-detect input format (default) |
| `--format binary` | Each byte in the file is `0x00` or `0x01` (one bit per byte) |
| `--format text` | File contains ASCII `0` and `1` characters |

### Decode Options

| Argument | Description |
|---|---|
| `--convention ieee` | IEEE 802.3 convention — second bit of pair is data (default) |
| `--convention thomas` | G.E. Thomas convention — first bit of pair is data |
| `--invert` | Invert all decoded bits before byte conversion |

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
python manchester_decoder.py -f capture.bin -d 14
```

Decode a text file of `0`s and `1`s:
```bash
python manchester_decoder.py -f capture.txt -d 14 --format text
```

Hex dump output with per-packet detail:
```bash
python manchester_decoder.py -f capture.bin -d 14 --output hex --verbose
```

Use G.E. Thomas convention with inverted bits:
```bash
python manchester_decoder.py -f capture.bin -d 14 --convention thomas --invert
```

Save results to a file:
```bash
python manchester_decoder.py -f capture.bin -d 14 --output hex -o results.txt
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
By default the tool inspects the first 64 bytes of the file. If all bytes are ASCII `0`/`1` or whitespace, text format is assumed; otherwise binary format is assumed.

## Packet Sizing

The tool divides the input bit stream into fixed-size packets:

```
packet_size = num_data_bytes × 2 × 8
```

Each decoded data byte requires 8 bits; Manchester encoding doubles each bit into a transition pair, so one decoded byte occupies 16 raw bits. The tool processes as many complete packets as the input contains and reports any leftover bits.

## Output Example

```
--------------------------------------------
  Manchester Decoder Results
--------------------------------------------
  Packets found:            3
  Manchester decode errors: 0
  Incomplete bytes:         0
--------------------------------------------

Decoded Message:

Hello World!
```

With `--output hex --verbose`:

```
--------------------------------------------
  Manchester Decoder Results
--------------------------------------------
  Packets found:            1
  Manchester decode errors: 0
  Incomplete bytes:         0
--------------------------------------------

Packet 0:
00000000  48 65 6C 6C 6F 20 57 6F  72 6C 64 21              |Hello World!|
```

## Project Structure

```
ManchesterDecoder/
├── manchester_decoder.py     # CLI entry point
├── decoder/
│   ├── __init__.py
│   ├── core.py               # Decode logic: validate_bits, decode_manchester, bits_to_dec
│   └── utils.py              # Output formatting: hex dump, binary, ASCII
├── tests/
│   ├── test_core.py          # 36 unit tests for decode logic
│   └── test_utils.py         # 26 unit tests for output formatting
├── packet_parser_stub.py     # Original Python 2 source (kept for reference)
└── requirements.txt
```

## Running Tests

```bash
python -m pytest tests/ -v
```

All 62 tests should pass. The test suite covers:
- Binary and text input parsing
- Input format auto-detection
- `bits_to_dec` with invert and reverse flags
- Full IEEE and G.E. Thomas decode pipelines
- Manchester error detection
- All three output formatters
- Edge cases: empty input, single bytes, multiple packets, cross-convention mismatch

## History

- **2018** — Original Python 2 single-file script (`packet_parser_stub.py`)
- **2026** — Full rewrite: Python 3, modular architecture, both Manchester conventions, multiple output modes, 62-test suite
