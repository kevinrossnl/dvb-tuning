# The run

Made 2027-01-02 08:28 UTC from main [a8fbd551](https://github.com/kevinrossnl/dvb-tuning/commit/a8fbd55100db08efe9c54ada393b67cb60c253de), run [53272274929](https://github.com/kevinrossnl/dvb-tuning/actions/runs/53272274929).

How this run was made: the settings, the weight of every source, the exports to other formats and the load of the project.

## Run

- Date: 2027-01-02 08:28 UTC
- What changed since the previous run: [CHANGES.md](../CHANGES.md) (satellites.xml: no changes in this run (last change 2026-12-29 01:34 UTC); cables.xml: no changes in this run (last change 2026-12-31 05:10 UTC); terrestrial.xml: no changes in this run (last change 2026-12-29 16:58 UTC); atsc.xml: no changes in this run (last change 2026-12-27 21:33 UTC))
- Lines of the feeds that are not for the lists: 3408 (analogue 19, data 4, feed 1011, implausible 68, inactive 144, planned 1206, regional 398, test 7, unlisted 359, unsupported 192), in [left-out.json](../metadata/left-out.json)
- Position check: [satellites-positions.md](satellites-positions.md) (210 OK)
- feed kingofsat: generated 2026-12-28 (weight 1); source read 2026-12-28 (5 days ago)
- feed lyngsat: generated 2026-12-27 (weight 1.5); source read 2026-12-27 (6 days ago)
- feed sat-si: generated 2026-12-22 (weight 1.5); source read 2026-12-22 (11 days ago)
- channel list settings-openpli-community: 2026-12-04, commit f5c0103e (weight 1.5)
- Receiver scans: 3
- Services: 53 groups in [../services/](../services/)
- cables.xml: 11680 transponders in 234 providers ([about this list](cables.md))
- terrestrial.xml: 15116 transponders in 1573 regions ([about this list](terrestrial.md))
- atsc.xml: 3299 transponders in 109 lists ([about this list](atsc.md))
- Satellite names: from curated/satellites/names.json (also order and flags), then the previous output, new positions from the heaviest source
- Positions: the previous output first; a new position goes to the nearest active object (ITU filing as fallback) (position gate: [about satellites.xml](satellites.md))
- Weights: receiver scans 3 together (one group vote: per field one value per account, then the value of a trusted account weighs 3, of other accounts 1, 2 or 3 by the number of accounts that agree; one other account alone only makes proposals; a scan counts for 90 days), lyngsat feed 1.5 (and enough alone for a transponder), channel lists 1.5 each when used, kingofsat feed 1, sat-si feed 1.5 (the operators' own lists from the signal; it only confirms: it adds no transponder and a value only it gives does not win), other feeds 1. maintainers' corrections 10 (curated/satellites/corrections.json; more than all others together). In the output: a transponder whose sources weigh 2 or more together (for example receivers plus any other source, or the KingOfSat feed plus a channel list), or that LyngSat lists. A transponder that only receivers report needs receivers of at least 2 accounts.
- dvbv5 export: 210 dvbv5 files written to formats/dvbv5/dvb-s; 234 files to formats/dvbv5/dvb-c; 1573 files to formats/dvbv5/dvb-t
- Neutrino export: formats/neutrino/satellites.xml; cables: 37 file(s); terrestrial: 85 files in formats/neutrino/terrestrial
- VDR export: 210 files to formats/vdr/dvb-s, 234 files to formats/vdr/dvb-c, 1573 files to formats/vdr/dvb-t; left out: 58 scrambled
- DVBViewer/TransEdit export: 146 files to formats/dvbviewer; left out: 40 duplicate, 46 multistream, 58 scrambled
- Kaffeine export: formats/kaffeine/scanfile.dvb with 210 satellite, 234 cable, 1573 terrestrial sections; left out: 34 duplicate, 46 multistream, 58 scrambled
- Satlink ST-6986 export: formats/satlink/user_db.bin with 87 satellites and 1622 transponders; left out: 12 T2MI, 105 duplicate, 1 modulation, 8 multistream, 216 no room, 19 scrambled, 76 symbol rate
- Satlook Micro export: formats/satlook: transponders: 78 in europe.smd, 100 in middle-east-africa.smd, 100 in asia-pacific.smd, 63 in americas.smd; left out: 2641 DVB-S2, 13 FEC, 1 duplicate, 70 symbol rate

## Monitoring

Load of the project in the 24 hours before 2027-01-02 08:29 UTC (information only; an issue with the label monitoring opens when a value is past its threshold, see scripts/results/monitor.py).

| What | Value | Threshold |
|---|---|---|
| Pull requests | 0 | more than 200 |
| Failed automatic merges | 0 | more than 5 |
| API requests left this hour | 4999 of 5000 | less than 0.2 |
| Jobs, wait for a runner | 3 runs, median 0.1 min, longest 0.3 min | more than 30 |
| Size of the repository | 15.1 MB | more than 1000 |
| Results runs that published, start to end (median) | 5.4 min | more than 15 |

The results branch as the run before published it (thresholds: scripts/checks/perf-budgets.json):

| Folder | Files | Size |
|---|---:|---:|
| formats/dvbv5 | 2020 | 8.5 MB |
| formats/dvbviewer | 3 | 0.0 MB |
| formats/enigma2 | 338 | 6.5 MB |
| formats/kaffeine | 3 | 0.1 MB |
| formats/neutrino | 126 | 7.5 MB |
| formats/satlink | 5 | 0.1 MB |
| formats/satlook | 8 | 0.1 MB |
| formats/vdr | 2020 | 3.9 MB |
| metadata | 20 | 4.6 MB |
| provenance | 275 | 8.5 MB |
| reports | 312 | 2.8 MB |
| services | 216 | 4.4 MB |
| sources | 154 | 7.6 MB |
| state | 6 | 0.1 MB |
| top level | 6 | 0.1 MB |
| total | 5512 | 54.9 MB |
