# Satlook Micro

## EXPERIMENTAL: read this first

- **For the Satlook Micro+, Micro G2 and Micro HD of Emitor only.** Emitor describes one file for these three. Tested on
  one Micro G2 with firmware smG2HD-125-EU: the list loads and comes back the same, and the meter found
  Astra 19.2E and 28.2E with it. No other model was tried.
- **It does not fit the Satlook Lite, the Satlook Digital NIT, the Satlook Color HD or a Combolook.** The Satlook Micro HD Color is
  not known.
- **It replaces all 100 transponders and the 5 EasyFind profiles of the meter.** So make a backup first, and keep it.
- Use a full battery or the charger, and do not pull out the cable while it sends.
- You use it at your own risk. This project gives no guarantee.
- It is not made, checked or endorsed by Emitor.

Every run writes DVB-S transponders as `.smd` lists for the satellite meters Satlook Micro of Emitor. How to load one, and how to go back:
[the user page](../../users/satlook.md). Code: `dvbgen/formats/satlook.py`, `scripts/results/export_format.py satlook`; tests:
`tests/formats/test_satlook.py`. When it breaks: [the maintainer page](../../maintainers/satlook-format.md).

Published in `formats/satlook/` of the `results` branch. Licence: GPL-2.0-or-later, as the lists.

| File | What |
|---|---|
| `europe.smd` | 30.0W to 45.0E, Ku band |
| `middle-east-africa.smd` | 30.0W to 75.0E, Ku and C band |
| `asia-pacific.smd` | 45.0E to 180.0E, Ku and C band |
| `americas.smd` | 140.0W to 30.0W, Ku and C band |
| `satellites.txt` | what is in every list |
| `README.md` | the warnings and the steps |
| `satlook.tar.gz` | all of them in one download |

## Which meters

| Meter | File | Where that comes from |
|---|---|---|
| Micro+, Micro G2, Micro HD | `.smd` | the manual of the G2 and HD; Emitor Editor opens "Micro+, G2, HD" files; one firmware for the three |
| Micro HD Color | not known | it has another firmware and its own programs |
| Lite | `.csv` | its manual: lines as `"DVB";"Name";MHz;...` |
| Digital NIT, Color HD | not known | their manuals were not read |
| Combolook | another | its manual: another program (`chedit.exe`) |

**A DVB-S line is the same for the G2 and the HD.** The two lists that Emitor has with its firmware show it. The HD can also have DVB-S2
lines. Those have another number in the byte of the FEC, and they are not in these files.

## What comes in

- **At most 100 transponders per file**, the memory of the meter.
- **Only DVB-S**, QPSK, 2000 to 45000 kS/s, with a FEC the meter knows.
- **Every satellite gets one transponder before another gets a second**, and at most 4. When there is no room for all, the satellites
  with the most transponders go first.
- **One line per signal.** Two lines with the same voltage, at most 3 MHz and 2 % of the symbol rate apart, are one.
- **Left is written as H and right as V:** they take the same LNB voltage.
- **Never in it:** transponders that only HansSettings has (licence), and Ka band.
- **EasyFind:** five profiles from west to east, each with six satellites: the ones with the most transponders of that part. A preset is a
  transponder that only that satellite has, if there is one.

## Which transponders of a satellite

A list for a meter is there to find the right satellite, not to be complete. In this order:

1. **At least 10000 kS/s:** easy to find and to align on.
2. **On one satellite only.** No other satellite of the region has a DVB-S carrier within 5 MHz with the same LNB voltage. The symbol rate
   does not count, because the meter finds it by itself. So a lock says which satellite it is.
3. **One of each voltage and band** before a second one, to test the LNB, the tone and the switch.
4. **Found by a receiver.** Only for `europe.smd`, where most scans come from: a scan says nothing about the beams of another region.
5. **The most sources**, and then one with television or radio channels: it is really there, and it stays.
6. **The nearest to the middle of the band**, so that the same lists always give the same choice.

`satellites.txt` names the other satellites after "also" when a transponder is not on one satellite only. Beams are not known, so a
transponder in the list can still be out of reach.

## The format

From the manual of the Satlook Micro G2 / HD (appendix F) and the help of Emitor Editor, compared with the lists Emitor gives with its
firmware and with a backup of one Micro G2.

A file is text with 105 lines. A line is a space, `&&<Pos:001>`, 48 bytes in hexadecimal with a space after each, and `CR CR LF`. An empty
position has `FF` in all bytes.

| Byte, position 1-100 | What |
|---|---|
| 0 | `55` for DVB, `AA` for DSS, anything else: empty |
| 1-9 | name, ASCII, at most 8 characters, ends with `00`. The HD has 4 more in bytes 25-28 |
| 11-12 | the frequency after the LNB in MHz, high byte first |
| 13 | `00` 13 V, `01` 18 V |
| 14 | `01` with the 22 kHz tone |
| 15 | FEC: `00` 1/2, `01` 2/3, `02` 3/4, `03` 5/6, `04` 6/7, `05` 7/8. From `10` a modulation of the HD |
| 16-17 | symbol rate in kS/s times 1.024, high byte first |
| 22 | LNB type: `01` universal, `07` 10750, `0A` 11250, `0D` 5150 MHz |
| 23-24 | frequency of the satellite in MHz, high byte first |

| Byte, position 101-105 | What |
|---|---|
| 0-8 | name of the EasyFind profile, at most 8 characters, ends with `00` |
| 9-14 | its six positions in the memory, 1 to 99 |
| 16-23 | position 101 only: the version of the list |
| 24-31 | position 101 only: its date, `YYYYMMDD` |

The connection is RS232, 57600 baud, 8N1, with XON/XOFF.

## Not certain

- The manual names five satellites per profile. Emitor Editor names six for the HD, and a Micro G2 filled in the sixth itself with
  position 1 when it was empty. So these files have six.
- The manual says that the symbol rate has the low byte first. The files of Emitor and the backup have the high byte first, and so do these.
- The numbers `07` and `0A` of the LNB type follow the order of the list in Emitor Editor. `01` and `0D` are in a backup.
- Whether a meter with the firmware for America, which has another version, takes these files.
- Whether the oldest firmware of the Micro+, from before EasyFind, takes positions 101 to 105.

## Tested

One Satlook Micro G2 with firmware smG2HD-125-EU, on 2026-12-27: Emitor Editor read the list of the meter, and the saved file has exactly
this form. `europe.smd` was sent to the meter and read back: all 100 transponders were the same, byte for byte. The meter changed only an
empty sixth preset of two profiles.

Reception, the same day with firmware smG2HD-132-EU: positions 44 (19.2E, 11127 V) and 59 (28.2E, 11264 V) locked. For 44 the meter
read "19.2E ASTRA 1" from the signal.

**Only 13 V without 22 kHz is tested.** Six positions with 18 V or 22 kHz (45, 46, 47, 58, 60 and
61) did not lock on this meter, while a receiver on the same cable has them. The meter showed the right voltage and tone for 46, so
a fault in this meter is likely, but it was not measured.
