# One file per source

Every run writes one file per open list and per feed, next to the combined lists. They show what a source says, without the
vote. They are in the folders of `sources/` on the
[`results` branch](https://github.com/kevinrossnl/dvb-tuning/tree/results/sources).

For satellite these are `lyngsat.xml`, `kingofsat.xml`, `sat-si.xml` and `settings-openpli-community.xml`.
A source with weight 0 has no file.

**Receiver scans have no file here.** One file per receiver would make the list very long. The scans themselves are in
`inputs/receivers/` of `main`.

## What a satellite file contains

- Every line of the source, with its own values.
- The positions of the combined file, after the [alignment](voting.md#positions).
- The satellite name the source uses. A source with two names on one position gets the first one.
- A line the source lists twice only once. A line with frequency or symbol rate 0 is left out, because enigma2 drops it.

The layout is the same as that of the combined file, and enigma2's reader checks it before publishing. A cable or terrestrial
file has the network names of the source; see [Cable FEC](cables-terrestrial-values.md#cable-fec) for the one value that
changes.

## Licences

The comment at the top of every file names the source and its licence. `SOURCES.md` lists them too.

| File | Licence |
|---|---|
| `dtv-scan-tables.xml` | GPL-2.0 |
| `settings-openpli-community.xml` | CC BY-NC 4.0 (attribution, no commercial use) |
| `lyngsat.xml`, `kingofsat.xml` | derived from those websites, whose terms apply to their data |

The combined output stays GPL-2.0-or-later. Every source with its URL and terms:
[Sources and attribution](../sources/attribution.md), and with dates in `SOURCES.md` of the results.

Only a source in `SOURCES` of `dvbgen/per_source.py` gets a file.
