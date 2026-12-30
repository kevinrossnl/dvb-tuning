# What is tested, and where help is welcome

What ran on a real receiver, how old that test is, and what nobody tried yet. The
[full tables](https://github.com/kevinrossnl/dvb-tuning/blob/results/reports/testing-matrix.md) have every function with its test, date and box.

## Tested on a real receiver

How to read a cell: `10 of 21, older code; last 2026-12-20` means that 10 of the 21 functions were tried on a real receiver
and worked, the last one on that day, and that the code changed after those tests. So they worked **then**. "Version unknown" means that nobody
wrote down which version ran. "In a container" means the software of the image on a PC: no screens, no tuner.

<!-- BEGIN generated: python3 scripts/docs/testing_matrix.py -->
Of the 916 combinations of a function with an image, tuner, receiver or program, 446 ran on a real receiver or in a real run: 43 with the code of today, 384 with older code, 16 with a version that was not written down and 3 with a known problem. Another 114 ran only in a container of the image (114 with older or unknown code), 193 only in automated tests, and 163 not at all.

| Image | Plugin | Script | Lite plugin |
|---|---|---|---|
| OpenATV 8.0 | 47 of 52: 9 code of today, 36 older code, 2 version unknown; last 2026-12-30 | 17 of 21: 5 code of today, 12 older code; last 2026-12-30 | 4 of 9, code of today; last 2026-12-30 |
| OpenATV 7.x | 28 of 52, older code; last 2026-12-28 | 19 of 21, older code; last 2026-12-28 | 8 of 9, older code; last 2026-12-28 |
| OpenPLi 9.2 | 26 of 52: 7 code of today, 19 older code; last 2026-12-30 | 18 of 21, older code; last 2026-12-28 | 8 of 9: 2 code of today, 6 older code; last 2026-12-30 |
| OpenViX 6.9 | 25 of 52, older code; last 2026-12-29 | 18 of 21, older code; last 2026-12-28 | 8 of 9, older code; last 2026-12-28 |
| OpenBH | 25 of 52, older code; last 2026-12-28 | 18 of 21, older code; last 2026-12-28 | 8 of 9, older code; last 2026-12-28 |
| Egami | 25 of 52, older code; last 2026-12-28 | 18 of 21, older code; last 2026-12-28 | 8 of 9, older code; last 2026-12-28 |
| VTi 15/16 | Does not run there | 15 of 20, older code; last 2026-12-20 | 5 of 9, older code; last 2026-12-20 |
| Another image with Python 2 | Does not run there | 17 of 21, older code; last 2026-12-28 | 9 of 10: 8 older code, 1 known problem; last 2026-12-28 |
| Original Vu+ image | Does not run there | 19 of 21, older code; last 2026-12-28 | 8 of 9, older code; last 2026-12-29 |
| DreamOS | Does not run there | Not yet | Does not run there |

| Neutrino | Neutrino client |
|---|---|
| NI-Neutrino | 13 of 15: 7 code of today, 6 older code; last 2026-12-30 |
| neutrino-tangos | 4 of 15, older code; last 2026-12-20 |
| neutrino-ddt | 5 of 14: 3 older code, 2 known problem; last 2026-12-20 |
| gui-neutrino (Tuxbox, also for Neutrino-HD) | 2 of 15, older code; last 2026-12-20 |

| Tuner | Plugin |
|---|---|
| DVB-S2 FBC | 6 of 6: 2 code of today, 4 older code; last 2026-12-30 |
| DVB-S2, not FBC | Not yet |
| Unicable / JESS | Not yet |
| Positioner | Not yet |
| Multistream / PLS | Not yet |
| T2MI | Not yet |
| DVB-C | 1 of 2, older code; last 2026-12-29 |
| DVB-T/T2 | 2 of 3: 1 code of today, 1 older code; last 2026-12-30 |
| No tuner for it | 2 of 3, version unknown; last 2026-12-19 |

| List | Read by a program |
|---|---|
| satellites | 7 of 26: 1 code of today, 5 older code, 1 version unknown; last 2026-12-28 |
| cables | Not yet |
| terrestrial | Not yet |
<!-- END generated -->

The receivers: Vu+ Solo4K, Uno4K SE, Uno4K and Zero 4K, an Octagon SF8008, a DM800se (MIPS, 132 MB of memory) and a Coolstream
Trinity Duo. Reception was tested by satellite, with one dish for 13.0E, 19.2E, 23.5E and 28.2E, and on the SF8008 with three DVB-T2
channels. The Zero 4K (DVB-C/T2) and the DM800se
(DVB-C) have no signal: the lists were installed for their tuners, nothing was received. The [table per receiver model](https://github.com/kevinrossnl/dvb-tuning/blob/results/reports/testing-matrix-models.md) says which part ran on which.

## Known problems

- **VTi 16 on the Solo4K:** the driver of the built-in WLAN (rt5370sta) stops enigma2 at the start, also with the lists of the
  image itself. Without that driver VTi starts, but a reboot from VTi hangs until the power is switched off and on.
- **Channel Lists Update Lite 1.0 on an image with only BusyBox wget** (OpenPLi, the original Vu+ image): the update stops, because
  this wget can not check the certificate of the server. On OpenPLi `opkg install curl` helps. On the original Vu+ image it does not:
  its certificates are too old. Newer versions download with the Python of the image.
- **neutrino-ddt:** known problems with `crontab` and with the download from GitHub, described with the [Neutrino tables](https://github.com/kevinrossnl/dvb-tuning/blob/results/reports/testing-matrix-neutrino.md).

## Where help is welcome

You have one of these, or another image, brand or program than in the tables? A test report helps, also when something fails.

<!-- BEGIN generated: python3 scripts/docs/testing_matrix.py -->
| What | Cells that wait for it | Name in the full tables |
|---|---:|---|
| A Dreambox with DreamOS (OE 2.5/2.6 with dpkg), for example a DM900, DM920 or DM7080 | 18 | N1 |
| A second GitHub account that is not on the list of trusted accounts | 1 | N3 |
| A dish on a DiSEqC 1.2/USALS motor (positioner), with its own cable to a test box | 6 | N4 |
| Unicable/JESS: an LNB or a multiswitch with Unicable (EN 50494) or JESS (EN 50607) | 6 | N5 |
| A position with multistream/PLS and T2MI transponders (9.0E or 39.0E): an extra LNB on the multi-LNB dish, holders and cable | 12 | N6 |
| Cable and terrestrial tuners: a VU+ Zero 4K with DVB-C/T2, a DVB-C/T2 Dual Hybrid tuner for the Solo4K, a USB DVB-T2/C tuner and a DVB-T2 antenna | 33 | N7 |
| A Windows PC with DVBViewer and TransEdit | 1 | N12 |
| A tuner for ATSC (8VSB) or QAM-B cable, for example a USB stick, with a signal or a modulator | 2 | N13 |
| A satellite tuner that receives 16APSK/32APSK (DVB-S2X), in an enigma2 box or as a SAT>IP server | - | N-APSK |
<!-- END generated -->

Also welcome: scans and uploads on another image than OpenATV 8.0, and the lists in TVHeadend, VDR, w_scan_cpp, dvbv5-scan or
Kodi with a real tuner.

## Report a test result

Open an issue with the template **Test report**. It asks for the part, the image and its version, the receiver, the tuner and
what it receives, and what happened. Add the self-test report when there is one (`channel-lists-update --report`, or
`channel-lists-update.sh status`).

- Trying a new version of the plugin? Follow the [box checklist](../users/box-checklist.md).
- Something does not work for you as a user? See [Test and report a problem](../users/test-and-report.md).

How we test, and how a result gets into the tables: [Recording a test](testing-register.md).
