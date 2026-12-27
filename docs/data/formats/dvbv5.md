# dvbv5 files (dvbv5-scan, TVHeadend, VDR, Kodi)

These files have the transponders of our lists for Linux DVB programs. They are in the dvbv5 format of
[dtv-scan-tables](https://github.com/tvheadend/dtv-scan-tables), on the `results` branch:

| Path | What |
|---|---|
| `formats/dvbv5/dvb-s/<Name>-<position>E\|W` | One file per satellite, for example `Astra-1KR-1L-1M-1N-19.2E` |
| `formats/dvbv5/dvb-c/<country>-<name>` | One file per cable provider, for example `nl-Example_Kabel` |
| `formats/dvbv5/dvb-t/<country>-<name>` | One file per terrestrial region, for example `uk-Winter_Hill` |
| `formats/dvbv5/dvbv5.tar.gz` | All of them in one download |
| `formats/dvbv5/SHA256SUMS` | The checksum of every file |

`<country>` is the ISO 3166-1 code in small letters. It is `uk` for the United Kingdom, as in dtv-scan-tables, and `auto`
for a list without a country. File names are plain ASCII. The full name is in the first line of each file.

They are made from the enigma2 lists; nothing is voted again. Transponders that only the channel list HansSettings knows
are left out, because its licence (CC BY-NC 4.0) does not allow free reuse. The files are under GPL-2.0-or-later.

## Use

**dvbv5-scan** (v4l-utils): scan a satellite with a universal LNB, a cable provider or a region:

```
dvbv5-scan -l UNIVERSAL -o channels.conf Astra-1KR-1L-1M-1N-19.2E
dvbv5-scan -o channels.conf nl-Example_Kabel
dvbv5-scan -o channels.conf uk-Winter_Hill
```

**TVHeadend** calls these files "pre-defined muxes":

1. Unpack `dvbv5.tar.gz` in a folder. Keep the subfolders `dvb-s`, `dvb-c` and `dvb-t`, and the file names. TVHeadend takes
   the orbital position from the end of the name.
2. Set Configuration > General > Base > "DVB scan files path" to that folder. You see this field with the view level
   Advanced. TVHeadend reads the folder at once.
3. Add a network with Configuration > DVB Inputs > Networks > Add, and choose the file under Pre-defined muxes.

In the linuxserver/tvheadend container, first mount the folder as a volume, for example `-v /path/to/dvbv5:/scan`. Then use
the path inside the container, `/scan`. An empty field means the files that came with TVHeadend.

**TVHeadend skips the APSK transponders** of these files, without a message. Version 4.3 does not know the names `APSK/16`,
`APSK/32` and `APSK/64`. On 19.2E that is 3 of the 94 transponders. The [TVHeadend
client](../../../clients/tvheadend/README.md) adds all transponders through the API of TVHeadend, and keeps them up to date.

**VDR** has [files of its own](vdr.md). You can also [scan with `dvbv5-scan`](#use) and convert the result:
`dvb-format-convert -I DVBV5 -O VDR channels.conf vdr-channels.conf`. Convert only a scan result. The files here have no
channel names, and VDR needs those. w_scan_cpp reads the dvbv5 format directly.

**Kodi**: Kodi uses a back-end (TVHeadend, VDR via vdr-plugin-vnsiserver, ...); give the files to that back-end.

## Format

One `[CHANNEL]` block per transponder, one `KEY = VALUE` per line:

```
# 19.2E Astra 1KR/1L/1M/1N

[CHANNEL]
	DELIVERY_SYSTEM = DVBS2
	FREQUENCY = 11229000
	POLARIZATION = VERTICAL
	SYMBOL_RATE = 22000000
	INNER_FEC = 2/3
	MODULATION = PSK/8
	INVERSION = AUTO
```

| Delivery system | Keys | Units and values |
|---|---|---|
| DVB-S / DVB-S2 (`DVBS`, `DVBS2`) | `FREQUENCY`, `POLARIZATION`, `SYMBOL_RATE`, `INNER_FEC`, `MODULATION`, `INVERSION`, `STREAM_ID`, `PLS_CODE`, `PLS_MODE` | FREQUENCY in **kHz**; POLARIZATION `HORIZONTAL`, `VERTICAL`, `LEFT`, `RIGHT`; MODULATION `QPSK`, `PSK/8`, `APSK/16`, `APSK/32` (left out when enigma2 has auto); `STREAM_ID` = the input stream of a multistream transponder (`is_id`, 0-255); `PLS_CODE` + `PLS_MODE` for physical layer scrambling (the gold code, mode 1). A DVB-S line has no input stream and no PLS |
| DVB-C (`DVBC/ANNEX_A`, `DVBC/ANNEX_C`) | `FREQUENCY`, `SYMBOL_RATE`, `INNER_FEC`, `MODULATION`, `INVERSION` | FREQUENCY in **Hz**; MODULATION `QAM/16` ... `QAM/256`, `QAM/AUTO` |
| DVB-T / DVB-T2 (`DVBT`, `DVBT2`) | `FREQUENCY`, `BANDWIDTH_HZ`, `CODE_RATE_HP`, `CODE_RATE_LP`, `MODULATION`, `TRANSMISSION_MODE`, `GUARD_INTERVAL`, `HIERARCHY`, `INVERSION`, `STREAM_ID` | FREQUENCY and BANDWIDTH_HZ in **Hz** (BANDWIDTH_HZ left out for auto: libdvbv5 only takes a number); `STREAM_ID` = the PLP of DVB-T2 |

- **Auto:** a value that enigma2 keeps as "auto" is `AUTO`, or `QAM/AUTO` for a modulation. It is left out where the format
  has no auto value.
- **Not in the format:** the T2MI values of a satellite transponder and the scan flags of enigma2.
- **"DVB-T or T2"** has no value in the format. It becomes two blocks on one frequency, `DVBT` and `DVBT2`, so that a
  program tries both. A value that only DVB-T2 has is `AUTO` in the `DVBT` block. A channel of 1.7 or 10 MHz is only `DVBT2`.

**Scrambled transponders (PLS).** TVHeadend reads `PLS_CODE` and `PLS_MODE`: mode 0 root, 1 gold, 2 combo, as in enigma2.
libdvbv5 skips keys it does not know. So `dvbv5-scan` reads the files, but only tunes such a transponder with a driver and
program that support PLS.

## Checks

Every run checks every file against the tables of libdvbv5: the names of the values, the keys per delivery system, and the
units and ranges of the frequencies. A problem stops the publication. The code is in `dvbgen/formats/dvbv5.py`.
`tests/formats/test_dvbv5.py` also reads the files with `dvb-format-convert` when it is installed.

## Sources

- v4l-utils, libdvbv5: `lib/libdvbv5/dvb-file.c` (the reader, `dvb_read_file`), `lib/libdvbv5/dvb-v5.c` (the names
  of the keys and values), `lib/libdvbv5/dvb-v5-std.c` (the keys per delivery system), `lib/include/libdvbv5/dvb-v5-std.h`
  (`PLS CODE`/`PLS MODE`: used only for file conversion) - <https://git.linuxtv.org/v4l-utils.git>
- dtv-scan-tables: the folder and file names (`dvb-s/<Name>-<position>`, `dvb-c/<country>-<provider>`,
  `dvb-t/<country>-<region>`) - <https://github.com/tvheadend/dtv-scan-tables>
- TVHeadend: `src/input/mpegts/scanfile.c` (the keys it reads, `PLS_CODE`, `PLS_MODE`, `STREAM_ID`; the position from
  the file name, `scanfile_network_dvbs_pos`), `src/config.c` (the setting `muxconfpath`, "DVB scan files path") -
  <https://github.com/tvheadend/tvheadend>
