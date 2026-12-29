# VDR export

Besides enigma2's lists, every run writes the same transponders as `channels.conf` lines for
[VDR](https://www.tvdr.de), the Video Disk Recorder (2.4 and later; checked against the sources of VDR 2.6.9 and
[vdr-plugin-satip](https://github.com/rofafor/vdr-plugin-satip) 2.4.1). Code: `dvbgen/formats/vdr.py`,
`scripts/results/export_format.py vdr`, tests: `tests/formats/test_vdr.py` (golden files in `tests/data/vdr/`). On a VDR
machine `clients/vdr/channel-lists-update-vdr.sh` installs them with a backup, and keeps the `channels.conf` of before the first install ([clients/vdr/](../../../clients/vdr/README.md)).

Published in `formats/vdr/` of the `results` branch (`dvbgen/layout.py`), with its own `SHA256SUMS` and `vdr.tar.gz`
(every file in one download, the same bytes for the same files). Every run checks the files as VDR reads them
(`scripts/results/export_format.py --check vdr`, `dvbgen/formats/vdr.py` validate); a problem stops the publication.

| file | what | made from |
|------|------|-----------|
| `formats/vdr/dvb-s/<Name>-<position>E\|W.conf` | one file per satellite entry (`Astra-1KR-1L-1M-1N-19.2E.conf`) | satellites.xml |
| `formats/vdr/dvb-c/<country>-<name>.conf` | one file per cable provider (`nl-Example_Kabel.conf`) | cables.xml |
| `formats/vdr/dvb-t/<country>-<name>.conf` | one file per terrestrial region (`uk-Winter_Hill.conf`) | terrestrial.xml |
| `services/<type>/<group>/channels.conf` | the services of a group as real channels | services.json |

The file names are those of the dvbv5 export ([dvbv5.md](dvbv5.md)) with `.conf`. The files are UTF-8.

## What we can offer VDR, and the choice

VDR keeps everything in one `channels.conf`: there is no scan list as in enigma2 or Neutrino. VDR learns new channels
and transponders itself from the SDT and NIT of every transponder it tunes, also in its EPG scan of the transponders of
its channels, with the setup "Update channels" on 4 (add new channels) or 5 (also new transponders; VDR's default).
Scanning is left to plugins (wirbelscan) or to `w_scan`/`dvbv5-scan` and a converter. Two things are useful:

1. **Transponder lines** (`formats/vdr/`): per transponder one channel with the tuning values, named after the
   frequency (`10729 V 23500`, `474 MHz T2 PLP 0`), the satellite, provider or region as provider, NID 0, TID 0 and a
   SID made from the stream, no PIDs. VDR can tune them, its EPG scan visits them, and
   with "Update channels" 4 or 5 it adds the real channels of each transponder. This works for every satellite, cable
   provider and region of the run, also where no source reports services.
2. **Channels** (`services/<type>/<group>/channels.conf`): the services of `services.json` with name, provider, SID,
   NID (the original network ID) and TID, no PIDs. VDR reads the PIDs from the PAT and PMT when it tunes the channel
   ("Update channels" 2 or more), and replaces CAID 0 with the CA systems it finds.
   - Only the service types VDR adds from the SDT itself are written (`sdt.c`: 0x01, 0x02, 0x04, 0x05, 0x0A, 0x16, 0x19, 0x1F, 0x20).
   - Left out is a service without a SID, of a transponder VDR can not tune, or with the channel ID of an earlier one.

Both are made: the transponder lines because they cover every list, the channels where the data is there. VDR's
`sources.conf` and `diseqc.conf` are not written: they belong to the dish and the hardware of the machine, and VDR
reads a channel of a source that is not in `sources.conf` all the same.

## The line

One channel per line, 13 fields separated by `:` (vdr(5), "CHANNELS"):

```
:19.2E Astra 1KR/1L/1M/1N
11229 V 22000;19.2E Astra 1KR/1L/1M/1N:11229:VC23M5O0P0S1:S19.2E:22000:0:0:0:0:1:0:0:0
```

| field | written |
|-------|---------|
| Name;Provider | the name, `;`, the provider; `:` becomes `\|` (VDR's own replacement), `,` and `;` in a name become `.` (`,` starts VDR's short name, `;` the provider); no control characters, at most 100 characters |
| Frequency | DVB-S: MHz (VDR has no finer unit there; kHz rounded); DVB-C and DVB-T: kHz, from 1 GHz on Hz (VDR multiplies a value below 1000000 by 1000 until it is above, so 1002000 kHz would be read as 1.002 MHz) |
| Parameters | [the tuning values](#parameters) |
| Source | `S<position>E\|W` (`S19.2E`, `S0.8W`; the real position, the band step of satellites.xml undone), `C`, `T` |
| Srate | the symbol rate in kS/s for DVB-S and DVB-C (rounded), 0 for DVB-T |
| VPID, APID, TPID, CAID | 0 |
| SID | transponder lines: 1; 1 + the input stream of a DVB-S2 multistream transponder; 257 + the PLP of DVB-T2 (+ 1000 for a second transponder of one MHz after rounding); channels: the service ID |
| NID, TID | transponder lines: 0 (VDR then uses the frequency and polarization in the channel ID); channels: ONID and TSID |
| RID | 0 (vdr-plugin-satip reads `RID % 100` as the frontend to use) |

With NID and TID 0 the channel ID of a transponder line is its source, frequency (MHz, with the polarization) and SID:
the same transponder has the same ID in every file, so VDR keeps one line when several files of one source are put
together (`cChannels::DeleteDuplicateChannels`), and two signals on one frequency (T and T2, two streams or PLPs) keep
two IDs.

The first line of every file is a group line, `:` and the name of the satellite, provider, region or group. There are
no comment lines: VDR reads `channels.conf` without comments (`cChannels::Load` with AllowComments false), so a `#`
line would be an error in its log.

## Parameters

Written exactly as VDR writes them back (`cDvbTransponderParameters::ToString` in `dvbdevice.c`), so the lines stay the
same when VDR saves the file again: the polarization letter first, then the keys in the order B C D G M N O P Q S T X
Y, each only for the sources and delivery systems VDR writes it for. A value VDR keeps as "auto" (999) is left out, as
VDR does.

| | DVB-S / DVB-S2 | DVB-C | DVB-T / DVB-T2 |
|---|---|---|---|
| example | `HC34M2S0`, `VC23M5O0P0S1`, `LC67M5O0P3S1` | `C34M256`, `M999` | `B8C23G32M64S0T8Y0`, `B8C23G128M256P0Q0S1T32X0` |
| polarization | `H`, `V`, `L`, `R` | | |
| B bandwidth | | | 5, 6, 7, 8, 10 MHz, 1712 kHz |
| C code rate | FEC: 12, 23, 34, 35, 45, 56, 67, 78, 89, 910; 0 none | the same | high priority, the same |
| D code rate LP | | | the same |
| G guard interval | | | 4 (1/4), 8, 16, 32, 128, 19128 (19/128), 19256 |
| M modulation | 2 QPSK, 5 8PSK, 6 16APSK, 7 32APSK, 16 QAM16 | 16, 32, 64, 128, 256 | 2 QPSK, 16, 64, 256 |
| O rolloff | DVB-S2: 0 (auto; the lists have no rolloff) | | |
| P stream | DVB-S2: the input stream of a multistream transponder (`is_id`), else 0 | | DVB-T2: the PLP |
| Q, X | | | DVB-T2: 0 (T2 system ID, SISO), as VDR writes them |
| S system | 0 DVB-S, 1 DVB-S2 | (not written by VDR) | 0 DVB-T, 1 DVB-T2 |
| T mode | | | 1, 2, 4, 8, 16, 32 (k carriers) |
| Y hierarchy | | | 0, 1, 2, 4 |

Inversion (`I`) and the pilot (`N`) are left out (auto; vdr(5): "if in doubt, omit"). Two exceptions to "auto is left
out": DVB-S with enigma2's modulation auto is `M2` (DVB-S has only QPSK), and a cable line with FEC and modulation both
auto is `M999`: VDR would write an empty field there, which it can not read back (`sscanf("%m[^:]")` needs a character).

## Left out

- **Physical layer scrambling** (PLS): VDR 2.6 has no parameter for it, so a scrambled satellite transponder can not
  be tuned; such transponders and their services are left out (and counted in `reports/run.md`).
- **DVB-C annex C**: VDR tunes annex A; `S1` would be DVB-C2 for vdr-plugin-satip.
- The **T2MI** values of a satellite transponder: no field; the line tunes the outer stream.
- enigma2's **"DVB-T or T2"**: VDR does not try both, so the transponder gets two lines, `S0` and `S1`. In a services
  `channels.conf` both would have the same channel ID; the first (`S0`) is kept.
- Satellite transponders that only the channel list HansSettings knows (its licence, CC BY-NC 4.0, does not allow free
  reuse), as in the other exports.

## SAT>IP (vdr-plugin-satip)

vdr-plugin-satip turns the same lines into the SAT>IP request (`param.c`, GetTransponderUrlParameters): `src` from the
description of the source in `sources.conf` (a number at its start, else 1), `freq` in MHz, `pol`, `ro`, `msys`,
`mtype`, `plts`, `sr`, `fec`; for DVB-T2 `plp`, `t2id`, `sm`. It sends no `isi` for DVB-S2 (only the default stream of a
multistream transponder) and no PLS. `RID % 100` other than 0 selects a frontend, which is why RID stays 0.

## The check

`dvbgen/formats/vdr.py` validate reads every line as VDR does (`cChannel::Parse`, `cDvbTransponderParameters::Parse`). It checks:

- 13 fields, a name, and a source VDR knows;
- the parameter keys and values of VDR's tables: an unknown key or value makes VDR stop parsing;
- a polarization for satellite channels only;
- the keys in VDR's order, and only those VDR writes for the source: DVB-S2 with O and P, DVB-T2 with P, Q and X;
- SID 1-65535 (an ID with SID 0 is invalid) and RID 0;
- the frequency and symbol rate in their range;
- no two channels with one channel ID: VDR keeps only the first.

The test compares every parameter field with an independent copy of VDR's ToString. The 10% limit of the results run applies to the enigma2 lists, from
which these files are made.
