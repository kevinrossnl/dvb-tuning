# Kaffeine scan data

Every run writes its transponders as `scanfile.dvb`, the one file in which Kaffeine (the KDE media player for Linux)
keeps its scan lists. Code: `dvbgen/formats/kaffeine.py`, `scripts/results/export_format.py kaffeine`; tests:
`tests/formats/test_kaffeine.py` (expected file in `tests/data/kaffeine/`).

Published in `formats/kaffeine/` of the `results` branch as `kaffeine.tar.gz` with `scanfile.dvb`; next to it only
`README.md` and `SHA256SUMS`, no loose file. Licence: GPL-2.0-or-later, as the lists.

## Install

1. Close Kaffeine and keep a copy of `~/.local/share/kaffeine/scanfile.dvb`.
2. Unpack `kaffeine.tar.gz`, put `scanfile.dvb` there and start Kaffeine.
3. Choose the satellite, provider or region again in "Configure Television": the names differ from those of Kaffeine's
   own file, and Kaffeine finds a list by its name.

At its start Kaffeine compares the date in this file with the one of the file it was installed with, and replaces the
file of the user when that is older. The date here is the day of the run. "Update Scan Data over Internet" always
replaces the file. There are no ATSC and ISDB-T sections: who needs those keeps Kaffeine's own file.

## The format

Taken from the source of Kaffeine ([repository](https://invent.kde.org/multimedia/kaffeine), commit `7ffac9eb` of
2026-12-21): `DvbManager::readScanData` in `src/dvb/dvbmanager.cpp`, `fromString` and `enumToLinuxtv` in
`src/dvb/dvbtransponder.cpp`, and `tools/convertscanfiles.cpp`, which makes Kaffeine's own file from dtv-scan-tables.

The file starts with `[date]` and an ISO date (comment lines before it are skipped). Then come the sections,
`[<type>/<name>]` without spaces, each with one transponder per line. The fields are separated by one space:

| Line | Fields |
|------|--------|
| `C` | frequency (Hz), symbol rate (symbols/s), FEC, modulation |
| `S` | frequency (kHz), polarization, symbol rate, FEC |
| `S2` | the same, then rolloff (always `AUTO`: the lists have none) and modulation |
| `T` | frequency (Hz), bandwidth, FEC high, FEC low, modulation, transmission mode, guard interval, hierarchy |
| `T2` | the same, then the PLP |

| Field | Values written |
|-------|----------------|
| FEC | `1/2` ... `9/10`, `NONE`, `AUTO` |
| modulation | `C`: `QAM16` ... `QAM256`; `S2`: `QPSK`, `8PSK`, `16APSK`, `32APSK`; `T`: `QPSK`, `QAM16`, `QAM64`; `T2`: also `QAM256`; all: `AUTO` |
| bandwidth | `5MHz` ... `8MHz`, `AUTO`; `T2`: also `1.7MHz`, `10MHz` |
| transmission mode | `2k`, `4k`, `8k`, `AUTO`; `T2`: also `1k`, `16k`, `32k` |
| guard interval | `1/4`, `1/8`, `1/16`, `1/32`, `AUTO`; `T2`: also `1/128`, `19/128`, `19/256` |
| hierarchy | `NONE`, `1`, `2`, `4`, `AUTO` |

- The names are those of the dvbv5 files ([dvbv5.md](dvbv5.md)), so a terrestrial region with a stable ID is named after
  it. The name of a satellite section ends with its position (`-19.2E`): Kaffeine reads the position for a USALS rotor
  from the text after the last `-`.
- "DVB-T or T2" of enigma2 becomes a `T` and a `T2` line. With a device that only has DVB-T, Kaffeine drops the `T2`
  lines of a section, and in the same way `S2` for a DVB-S device.
- A `T` line whose value only DVB-T2 has gets `AUTO` there.

## Left out

Counted in `reports/run.md` of every run: multistream transponders and transponders with physical layer scrambling, DVB-C
annex C, a DVB-T line of 1.7 or 10 MHz, and the satellite transponders that only HansSettings has (licence). T2MI has
no field: the line tunes the outer stream.

## Checked with Kaffeine's own code

`export_format.py --check kaffeine` checks every line against [the format](#the-format) in every run. The parser of Kaffeine
itself was run on a complete file as well (2026-12-22, commit `7ffac9eb`, Qt 6 on Debian 13, without a tuner).
It read 1968 sections with 29757 lines without a warning, and wrote every line back the same.
