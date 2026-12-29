# DVBViewer/TransEdit transponder lists

Every run writes the satellite transponders as `.ini` transponder lists for the Windows program DVBViewer and
its tool TransEdit. Code: `dvbgen/formats/dvbviewer.py`, `scripts/results/export_format.py dvbviewer`; tests:
`tests/formats/test_dvbviewer.py` (expected files in `tests/data/dvbviewer/`).

Published in `formats/dvbviewer/` of the `results` branch as `dvbviewer.tar.gz`, with one `<number>.ini` per orbital
position (all bands together); next to it only `README.md` (how to install them) and `SHA256SUMS`, no loose files.
Licence: GPL-2.0-or-later, as the lists.

## ProgDVB: use satellites.xml

ProgDVB does not need these lists. Copy `formats/enigma2/satellites.xml` to `C:\ProgramData\ProgDVB\Transponders` and
start ProgDVB again. Tested on 2026-12-22 with ProgDVB 7.80.2 (x64, Windows, without a tuner): it reads the list of
satellites from that file, with every position and its name; the values of the transponders were not checked. `.ini`
files in the same folder were not read, also not after a restart.

## The format

```
[SATTYPE]
1=0192
2=19.2E Astra 1N/1P
[DVB]
0=2
1=10729,V,23500,34,S2,8PSK
2=10743,H,22000,Auto,DVB-S,QPSK
```

| Key | Written | Source |
|-----|---------|--------|
| `[SATTYPE]` 1 | the position: 0-1800 is degrees east x 10, 1801-3599 is (360 - degrees west) x 10; four digits | the author of TransEdit [1] |
| `[SATTYPE]` 2 | the position and the names of the satellites, ASCII; DVBViewer and TransEdit show it as the name of the list | [1], [2] |
| `[SATTYPE]` 3-6 | not written: DiSEqC, LOF 1, LOF 2 and LOF switch; TransEdit takes its defaults | [1], [2] |
| `[DVB]` 0 | the number of transponders | [1] |
| field 1 | MHz, rounded; TransEdit 4 also reads kHz | [1], [3] |
| field 2 | `H`, `V`, `L`, `R` | `H`, `V`: [1]; `L`, `R`: [not certain](#not-certain) |
| field 3 | kS/s, rounded | [1] |
| field 4 | the digits of the FEC (`34` is 3/4) | [1]; 9/10 and auto: [not certain](#not-certain) |
| field 5, 6 | `DVB-S,QPSK` or `S2,` and `QPSK`, `8PSK`, `16APSK`, `32APSK`, `AUTO` | the [downloadable lists](#two-forms-of-the-line) |

Windows line ends, ASCII. The lines are sorted by frequency.

### Two forms of the line

There are two forms after the FEC. TransEdit writes one number for modulation, system, rolloff, inversion and pilots
(bits 0-1, 2, 3-4, 5-6 and 7), and an optional description [1]. The downloadable lists have
`S2,8PSK` there.

This export uses the second form. The manual of TransEdit tells the user to download such lists from KingOfSat, and says that what is
missing in them is set to its default [2]. A user also keeps a list in this form for DVBViewer on GitHub [4].

## Not certain

Not found in the documentation, and not tested in DVBViewer or TransEdit (closed source, for Windows):

- `Auto` for an unknown FEC and `91` for 9/10 are taken from the downloadable lists; how the programs read them is not
  documented. The same goes for `L` and `R`, for `16APSK` and `32APSK`, and for `AUTO` as the modulation.
- Whether an old version reads the field `S2`.
- Multistream and physical layer scrambling: no field is documented.

## Left out

Counted in `reports/run.md` of every run: multistream transponders and transponders with physical layer scrambling (no field;
a line without the values could not be received), a line that is the same as another after rounding to MHz, and the
transponders that only HansSettings has (licence). T2MI has no field: the line tunes the outer stream. Cable and
terrestrial lists are not written: their `.ini` form is not documented.

## Sources

1. [Forum of DVBViewer: the file format for the transponder list ini files](https://www.dvbviewer.tv/forum/topic/50957-transedit-the-file-format-for-the-transponder-list-ini-files), with the answer of the moderator who also publishes TransEdit
2. [Manual of TransEdit, main window](https://www.dvbviewer.com/griga/TransEdit%20E/MainWindow.html)
3. [Wiki of DVBViewer, TransEdit 4.x](https://en.dvbviewer.tv/wiki/TransEdit_4.x): "Satellite Frequencies"
4. [dvbviewer-transponders](https://github.com/dresiss/dvbviewer-transponders)
