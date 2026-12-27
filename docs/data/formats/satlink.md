# Satlink ST-6986

## EXPERIMENTAL: read this first

- Tested on one Satlink ST-6986 with firmware 3.26 only. **Do not load it on another model.**
- **It replaces everything in the database of the meter:** all channels, all satellites and transponders, and all settings
  per satellite (LNB, DiSEqC, motor).
- Receivers and meters of other makes use the same kind of file, but with other record sizes. A file that looks the same can
  still be wrong for your model.
- **Make a backup of `User DB` first**, and keep it.
- In USB Upgrade choose only `User DB`. **Never choose `All Code` or `Maincode`.**
- **Keep the power and the USB stick connected** until it is done. The manual warns that the meter may not start again
  otherwise.
- You use it at your own risk. This project gives no guarantee.
- It is not made, checked or endorsed by Satlink.

Every run writes the Ku band satellites as `user_db.bin`, the "User DB" of the satellite meter Satlink ST-6986. How to load it, and how to
go back: [the user page](../../users/satlink.md). Code: `dvbgen/formats/satlink.py`, `scripts/results/export_format.py satlink`; tests:
`tests/formats/test_satlink.py`. When it breaks: [the maintainer page](../../maintainers/satlink-format.md).

Published in `formats/satlink/` of the `results` branch. Licence: GPL-2.0-or-later, as the lists.

| File | What |
|---|---|
| `user_db.bin` | the file for the meter |
| `satellites.txt` | which satellites are in it, and which are not |
| `README.md` | the warnings and the steps |
| `satlink.tar.gz` | all of them in one download |

## What comes in

- **At most 89 satellite records and 1669 transponders.** The meter was seen to hold that many. Whether more fit is not known.
- **The satellites nearest to 10 degrees east come first.** A satellite comes in whole or not at all, with at most 96 transponders.
- **Only what the manual names:** 2000 to 45000 kS/s, and QPSK, 8PSK and 16APSK. It names no 32APSK, multistream or T2MI, so those are
  left out. Transponders with physical layer scrambling are too.
- **One line per signal.** Two lines with the same polarization, at most 3 MHz and 2 % of the symbol rate apart, are one.
- **Left is written as H and right as V**, as in the lists of the meter: they take the same LNB voltage.
- **Names** have at most 16 characters, in ASCII: the first satellite of the position.
- **Never in it:** transponders that only HansSettings has (licence), channels, C band and Ka band.

## Other models

This kind of file is not only of Satlink. 23 public example files of receivers with a chip of Montage have the same start, the same order
of the numbers in the header, and the same checksum. So it is very likely the general database of that platform, used by receivers and
meters of several makes. Whether the ST-6986 has such a chip is not confirmed.

**The sizes of the records differ per model:**

| Bytes of the header | Record | ST-6986 | Seen in files of receivers |
|---|---|---|---|
| 16-19 | satellite | 68 | 68, 72 |
| 24-27 | transponder | 40 | 20, 24, 56 |
| 32-35 | channel | 200 | 156, 192, 196 |

Do you have another model? [You can help to test it](../../users/satlink.md#other-receivers-and-meters).

A file with other sizes than the model expects must not be loaded. The same sizes are no guarantee either: the meaning of a byte can
still differ. This command reads a backup and compares the sizes. It changes nothing:

```
python3 -m dvbgen.formats.satlink user_db.bin
```

## The format

Found by comparing backups of one ST-6986: before and after a change on the meter, and before and after loading a changed file. No
software of a meter or receiver was used. Numbers are little endian.

| Bytes of the header | What |
|---|---|
| 0-11 | `*^_^*DB(^o^)` |
| 12-15 | length of the part after the header |
| 16-39 | size and number of the satellite, transponder and channel records |
| 40-47 | zeros |
| 48-51 | CRC-32/MPEG-2 over exactly that length: polynomial `04C11DB7`, starts at `FFFFFFFF`, not reflected, not inverted |
| 52-63 | zeros. Some files of receivers have one more block at the end, outside the checksum, and its length in bytes 52-55 |

After the header comes each satellite: its record, the number of its transponders (4 bytes), and those. A transponder is its record, the
number of its channels (4 bytes), and those.

| Record | Byte | What |
|---|---|---|
| satellite | 0 | number (2 bytes) |
| | 2 | bit 0: the 22 kHz tone; bit 2: DiSEqC on; bits 4 and 5: the port less one |
| | 4 | 4 bytes. Bit 11: an LNB with two frequencies; bits 15 to 29: the position in 1/100 degree; bit 30: west |
| | 8, 10 | high and low LNB frequency in MHz (2 bytes each) |
| | 12 | 4 bytes, the kind: `00009740` for a satellite, `01800000` for DVB-T and `02000000` for DVB-C |
| | 16 | name, UTF-16, filled up with zeros |
| transponder | 0 | frequency in MHz (2 bytes) |
| | 4 | symbol rate in kS/s (4 bytes) |
| | 9 | `40` for vertical |
| | 10 | number (2 bytes) |
| | 13 | `2` from 11700 MHz; after a scan also `4` for DVB-S or `8` for DVB-S2 |
| | 14 | number of its satellite (2 bytes) |
| | 32 | 4 bytes, a measurement of the meter |

- **Numbers.** Satellites, transponders and channels share one row of numbers without gaps: their order in the file.
- **DVB-T and DVB-C** are the first two satellite records, without transponders. An empty database of the meter has only these two.
- **The tone.** With bit 0 off the meter still switches to the high band by itself.

## Not certain

- `00009740` is the same in every satellite record. It is 1210 times 32: probably the first user band of Unicable, 1210 MHz.
- DVB-C has the position 9.11 degrees in every backup. It is written the same.
- The rest of a channel record is not described here: this format writes none.
- Other models and other firmware were not tried.

## Tested

One ST-6986 with firmware 3.26, on 2026-12-27:

- A file with four satellites and one with 87 satellites and 1622 transponders were loaded through USB Upgrade. The second one had the same
  bytes as this format makes of the lists of that day, except for the DiSEqC ports of four satellites.
- A backup made after that had the same satellites, transponders, names and settings.
- A scan of one transponder on each of 13.0E, 19.2E, 23.5E and 28.2E found channels. The high band worked too.
