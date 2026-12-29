# Neutrino export

Besides enigma2's lists, every run writes the same transponders as the scan lists of **Neutrino**: the Tuxbox-Project's
[gui-neutrino](https://github.com/tuxbox-neutrino/gui-neutrino) and its forks, such as
[neutrino-ddt](https://github.com/Duckbox-Developers/neutrino-ddt) (Duckbox-Developers) and
[neutrino-tangos](https://github.com/TangoCash/neutrino-tangos). Code: `dvbgen/formats/neutrino.py`,
`scripts/results/export_format.py neutrino`, tests: `tests/formats/test_neutrino.py` (golden files in `tests/data/neutrino/`).
On the box, `channel-lists-update-neutrino.sh` installs them and keeps them up to date
([Neutrino receivers](../../users/neutrino.md), code in `clients/neutrino/`).

Published in `formats/neutrino/` of the `results` branch (`dvbgen/layout.py`), with its own `SHA256SUMS` and
`neutrino.tar.gz` (every file in one download, the same bytes for the same files). Every run checks the files as
Neutrino reads them (`scripts/results/export_format.py --check neutrino`, `dvbgen/formats/neutrino.py` validate: the XML,
[the limits](#limits-positions-of-cable-and-terrestrial-entries), unique names and positions, every attribute present and a value Neutrino understands); a problem
stops the publication.

| file | install as | made from |
|------|------------|-----------|
| `satellites.xml` | `/var/tuxbox/config/satellites.xml` | satellites.xml |
| `cables.xml` (`cables-1.xml`, ... above 255 providers) | `/var/tuxbox/config/cables.xml` | cables.xml |
| `cables/<country>.xml` | `/var/tuxbox/config/cables.xml`, instead of the whole list | the providers of one country |
| `terrestrial/<country>.xml` (`<country>-1.xml`, ... above 239 regions) | `/var/tuxbox/config/terrestrial.xml` | terrestrial.xml |

`<country>` is the ISO 3166-1 alpha-2 code in lower case (`gb`, `nl`, `se`); `generic.xml` holds the lists meant for
any country (brute-force and band lists). The files are UTF-8 with an XML declaration (Neutrino's parser, libxml2,
pugixml or its own xmltree, reads UTF-8 and ISO-8859-1).

## Which files Neutrino reads

zapit reads the three lists from `CONFIGDIR`, `/var/tuxbox/config` by default
([settings.h](https://github.com/tuxbox-neutrino/gui-neutrino/blob/a5a6d2b308dd0455d71cc1506c4846a15ec6d622/src/zapit/settings.h#L46-L48); the same in [neutrino-ddt](https://github.com/Duckbox-Developers/neutrino-ddt/blob/f30124ee74dfbd61323b4fb6f8ec5e089f80b533/src/zapit/include/zapit/settings.h) and
[neutrino-tangos](https://github.com/TangoCash/neutrino-tangos/blob/584add0eb903cc3eb17715f14ab5a452296866d5/src/zapit/include/zapit/settings.h)), each only when the box has a tuner of that type
(CServiceManager::LoadServices). These are the "providers" of the scan menu. `services.xml` and `bouquets.xml` in
`/var/tuxbox/config/zapit` are written by Neutrino's own scan, with the services found; they are **not** made here: a
services.xml without services would replace the user's channel list, and its transponder part is filled by the scan.

The reader is [CServiceManager::LoadScanXml and ParseSatTransponders](https://github.com/tuxbox-neutrino/gui-neutrino/blob/a5a6d2b308dd0455d71cc1506c4846a15ec6d622/src/zapit/getservices.cpp#L677-L935)
(neutrino-ddt: [getservices.cpp](https://github.com/Duckbox-Developers/neutrino-ddt/blob/f30124ee74dfbd61323b4fb6f8ec5e089f80b533/src/zapit/src/getservices.cpp), neutrino-tangos:
[getservices.cpp](https://github.com/TangoCash/neutrino-tangos/blob/584add0eb903cc3eb17715f14ab5a452296866d5/src/zapit/src/getservices.cpp); the three are the same code apart from the 8APSK line below).
The root element is not checked; `<sat>`, `<cable>` and `<terrestrial>` are its children, each with
`<transponder>` children. A missing attribute reads as 0.

## satellites.xml

`<sat name="19.2E Astra 1N/1P" flags="1" position="192">` has:

- `name`: shown in the menus;
- `flags`: not read by Neutrino, kept as enigma2 has it;
- `position`: in tenths of a degree, west negative, read as a signed number.

The position is the key. Neutrino keeps the transponders per position and empties them for every `<sat>` it reads. So two entries with one
position are written as one, with the first name.

The positions are those of enigma2's satellites.xml, with its band step (C band 0.1 degree further out). So C, Ku and Ka band of one
satellite stay apart.

| attribute | Neutrino | from enigma2 |
|-----------|----------|--------------|
| `frequency` | kHz (rounded to the MHz when read) | the same |
| `symbol_rate` | symbols/s | the same |
| `polarization` | 0 H, 1 V, 2 L, 3 R (bit 0: V/R) | the same |
| `fec_inner` | zapit's own enum ([frontend.cpp](https://github.com/tuxbox-neutrino/gui-neutrino/blob/a5a6d2b308dd0455d71cc1506c4846a15ec6d622/src/zapit/frontend.cpp#L88-L125), CFrontend::getCodeRate): 0 auto, 1 1/2, 2 2/3, 3 3/4, 4 5/6, 5 7/8, 6 8/9, 7 3/5, 8 4/5, 9 9/10, 10 6/7, 15 none | the same numbers; DVB-S only knows 1/2 ... 7/8 and reads others as auto |
| `system` | 0 DVB-S, 1 DVB-S2 (2 DSS, 3 Turbo, 4 ISDB-S) | the same; a DVB-S line has no input stream and no PLS |
| `modulation` | 0 auto, 1 QPSK, 2 8PSK, 3 8APSK (only some builds), 4 16APSK, 5 32APSK | the same, but 3 (QAM16 in enigma2) is written as 0 |
| `is_id` | input stream; 0 or missing: no stream filter; a DVB-S2 line with one becomes DVB-S2X | written only when above 0 |
| `pls_mode`, `pls_code` | 0 Root, 1 Gold, 2 Combo, but 0 is read as Gold; `pls_code` goes to the driver as the scrambling sequence index ([frontend.cpp](https://github.com/tuxbox-neutrino/gui-neutrino/blob/a5a6d2b308dd0455d71cc1506c4846a15ec6d622/src/zapit/frontend.cpp#L1634-L1642)), i.e. a gold code | always as `pls_mode="1"` and the gold code (a root code is converted, root2gold); left out for gold 0 |
| (`rolloff`) | read for DVB-S2, default 0.25 | not written (not in enigma2's list) |

Left out because Neutrino's list has no field for them: `t2mi_plp_id` and `t2mi_pid` (the stream still is listed;
Neutrino's VU+ ARM builds use `is_id` also as the T2MI PLP). As in the dvbv5 export, transponders whose only source is
the channel list HansSettings (CC BY-NC 4.0) are left out.

## cables.xml

`<cable name="Ziggo" flags="9">`: `name` and `flags` (scan flags: 1 network scan, 2 BAT, 4 ONIT, 8 skip known NITs; as
in enigma2). enigma2's `countrycode` is not written (Neutrino does not read it); `satfeed` and `nid` of Neutrino's own
list are not written either (enigma2 has no such values). The values are the enums of the Linux DVB API
(include/uapi/linux/dvb/frontend.h), which zapit puts into DTV_INNER_FEC and DTV_MODULATION as they are
([frontend.cpp](https://github.com/tuxbox-neutrino/gui-neutrino/blob/a5a6d2b308dd0455d71cc1506c4846a15ec6d622/src/zapit/frontend.cpp#L1651-L1658)).

| attribute | Neutrino | from enigma2 |
|-----------|----------|--------------|
| `frequency` | kHz (a value above 1000000 is read as Hz) | the same (kHz) |
| `symbol_rate` | symbols/s | the same |
| `fec_inner` | enum fe_code_rate: 0 NONE, 1 1/2, 2 2/3, 3 3/4, 4 4/5, 5 5/6, 6 6/7, 7 7/8, 8 8/9, 9 AUTO, 10 3/5, 11 9/10 | auto 0 → 9, 1/2 1 → 1, 2/3 2 → 2, 3/4 3 → 3, 5/6 4 → 5, 7/8 5 → 7, 8/9 6 → 8, 3/5 7 → 10, 4/5 8 → 4, 9/10 9 → 11, 6/7 10 → 6, none 15 → 0 |
| `modulation` | enum fe_modulation: 1 QAM16, 2 QAM32, 3 QAM64, 4 QAM128, 5 QAM256, 6 QAM_AUTO | auto 0 → 6, QAM16 ... QAM256 1 ... 5 the same; an unknown value → 6 |
| `system` | 0 DVB-C (annex A), 1 ISDB-C | always 0; enigma2's annex C (1) has no value in Neutrino and is written as DVB-C |

Inversion is not written: zapit always tunes with INVERSION_AUTO.

## terrestrial/<country>.xml

`<terrestrial name="Winter Hill (Europe DVB-T/T2)" flags="5">`, root `<locations>`. All values are Linux DVB API enums
(the comment at the top of Neutrino's own [terrestrial.xml](https://github.com/tuxbox-neutrino/gui-neutrino/blob/a5a6d2b308dd0455d71cc1506c4846a15ec6d622/data/config/terrestrial.xml) lists them).

| attribute | Neutrino | from enigma2 |
|-----------|----------|--------------|
| `frequency` | kHz (a value below 1000000 is multiplied by 1000; `centre_frequency` in Hz is read when `frequency` is missing) | centre_frequency rounded to the kHz |
| `bandwidth` | enum fe_bandwidth: 0 8 MHz, 1 7 MHz, 2 6 MHz, 3 AUTO, 4 5 MHz, 5 10 MHz, 6 1.712 MHz | 0 → 0, 1 → 1, 2 → 2, auto 3 → 3, 5 MHz 4 → 4, 1.712 MHz 5 → 6, 10 MHz 6 → 5 |
| `constellation` | enum fe_modulation: 0 QPSK, 1 QAM16, 3 QAM64, 5 QAM256, 6 AUTO | QPSK 0 → 0, QAM16 1 → 1, QAM64 2 → 3, auto 3 → 6, QAM256 4 → 5 |
| `code_rate_HP`, `code_rate_LP` | enum fe_code_rate (as cable) | 1/2 0 → 1, 2/3 1 → 2, 3/4 2 → 3, 5/6 3 → 5, 7/8 4 → 7, auto 5 → 9, 6/7 6 → 6, 8/9 7 → 8 |
| `transmission_mode` | enum fe_transmit_mode: 0 2k, 1 8k, 2 AUTO, 3 4k, 4 1k, 5 16k, 6 32k | the same numbers |
| `guard_interval` | enum fe_guard_interval: 0 1/32, 1 1/16, 2 1/8, 3 1/4, 4 AUTO, 5 1/128, 6 19/128, 7 19/256 | the same numbers |
| `hierarchy` | enum fe_hierarchy: 0 none, 1, 2, 3 (=4), 4 AUTO | `hierarchy_information`, the same numbers |
| `system` | 0 DVB-T, 1 DVB-T2 (2 DTMB, 3 ISDB-T); **missing: DVB-T2** | DVB-T 0 → 0, DVB-T2 1 → 1; "DVB-T or T2" (-1, enigma2 tries both) → two lines, system 0 and system 1 |
| `plp_id` | the PLP of DVB-T2 | written on every DVB-T2 line |

## Limits: positions of cable and terrestrial entries

| File | Positions | At most |
|---|---|---|
| terrestrial | 0xE11 ... 0xEFF | **239** entries |
| cable | 0xF01 ... 0xFFF | **255** entries |

Neutrino gives every cable and terrestrial entry a made-up position. Later it tells the delivery system from that position alone, and picks the
frontend with it: the middle hex digit is E for terrestrial and F for cable (`SAT_POSITION_TERR`, `SAT_POSITION_CABLE` in
[satconfig.h](https://github.com/tuxbox-neutrino/gui-neutrino/blob/a5a6d2b308dd0455d71cc1506c4846a15ec6d622/src/zapit/satconfig.h#L49-L50)).
gui-neutrino and neutrino-tangos count terrestrial from 0xE11 and cable from 0xF01
([getservices.cpp](https://github.com/tuxbox-neutrino/gui-neutrino/blob/a5a6d2b308dd0455d71cc1506c4846a15ec6d622/src/zapit/getservices.cpp#L968-L972)).
Entries above the limit would be taken for cable or satellite.

- **So the lists are split.** Terrestrial is one file per country. A country or a cable list above the limit is split into parts of nearly equal size,
  in the order of enigma2's list.
- **An entry of the channel list** (`services.xml`) whose name is not in the lists is numbered after them, so it takes a place too.

Entries are also found back by name (CServiceManager::GetSatellitePosition, over satellites, cable and terrestrial),
so names are made unique among the satellites, the cable providers and the terrestrial file they are in (" (2)" is
added).

## Settings of Neutrino the client reads

The same keys in gui-neutrino, NI, neutrino-ddt and neutrino-tangos (read in their sources, December 2026); lines of
`key=value`:

| file (in the configuration folder) | key | what |
|---|---|---|
| `scan.conf` | `terrestrialName`, `cableName` | the region and provider chosen in the scan menu ([CScanSettings::loadSettings](https://github.com/tuxbox-neutrino/gui-neutrino/blob/a5a6d2b308dd0455d71cc1506c4846a15ec6d622/src/system/settings.cpp)); `cableName` is `none` when never set. A name that is not in the list becomes the first entry (`fillCableSelect`, `fillTerrSelect` in `src/gui/scan_setup.cpp`) |
| `zapit/frontend.conf` | `fe<N>_position_<P>`, also `fe<A>_<N>_position_<P>` in gui-neutrino and NI | a satellite of tuner N ([CFEManager::getSatelliteConfig](https://github.com/tuxbox-neutrino/gui-neutrino/blob/a5a6d2b308dd0455d71cc1506c4846a15ec6d622/src/zapit/femanager.cpp)): 12 values, the first the position in tenths of a degree, the last 1 when it is set up. Only positions in the loaded lists are read and written back |

`zapit.conf` has no region, provider or satellite setting.

## What differs between the forks, and what is not certain

- 8APSK (`modulation="3"`): gui-neutrino only on VU+ ARM builds, neutrino-tangos always, neutrino-ddt on all but SH4,
  MIPS and DCube. Not written (enigma2 has no 8APSK).
- neutrino-ddt counts cable and terrestrial with one counter from 0xF00 and masks terrestrial with 0x0EFF
  ([getservices.cpp](https://github.com/Duckbox-Developers/neutrino-ddt/blob/f30124ee74dfbd61323b4fb6f8ec5e089f80b533/src/zapit/src/getservices.cpp#L823-L835)): there a box with both a cable and a terrestrial
  tuner shares 256 positions between both files.
- `is_id` 0 (stream 0 of a multistream transponder) can not be written: Neutrino reads 0 as no stream filter.
- enigma2's "DVB-T or T2" becomes two lines; the scan then tries both, which takes longer than enigma2's single try.
- Older Neutrino versions (Coolstream "neutrino-hd") were not checked.
