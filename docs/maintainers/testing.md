# What is tested, and where help is welcome

What ran on a real receiver, how old that test is, and what nobody tried yet. The
[full tables](https://github.com/kevinrossnl/dvb-tuning/blob/results/reports/testing-matrix.md) have every function with its test, date and box.

## Tested on a real receiver

How to read a cell: `10 of 21, older code; last 2026-12-20` means that 10 of the 21 functions were tried on a real receiver
and worked, the last one on that day, and that the code changed after those tests. So they worked **then**. "Version unknown" means that nobody
wrote down which version ran. "In a container" means the software of the image on a PC: no screens, no tuner.

<!-- BEGIN generated: python3 scripts/docs/testing_matrix.py -->
Of the 908 combinations of a function with an image, tuner, receiver or program, 261 ran on a real receiver or in a real run: 0 with the code of today, 237 with older code, 23 with a version that was not written down and 1 with a known problem. Another 228 ran only in a container of the image (228 with older or unknown code), 194 only in automated tests, and 225 not at all.

| Image | Plugin | Script | Lite plugin |
|---|---|---|---|
| OpenATV 8.0 | 41 of 51: 35 older code, 6 version unknown; last 2026-12-20 | 13 of 21, older code; last 2026-12-20 | Not yet; 8 of 9 in a container |
| OpenATV 7.x | 18 of 51, older code; last 2026-12-20 | 10 of 21, older code; last 2026-12-20 | Not yet; 8 of 9 in a container |
| OpenPLi 9.2 | 21 of 51, older code; last 2026-12-20 | 12 of 21, older code; last 2026-12-20 | Not yet; 8 of 9 in a container |
| OpenViX 6.9 | 21 of 51, older code; last 2026-12-20 | 12 of 21, older code; last 2026-12-20 | Not yet; 8 of 9 in a container |
| OpenBH | 7 of 51, older code; last 2026-12-20 | 6 of 21, older code; last 2026-12-20 | Not yet; 8 of 9 in a container |
| Egami | 7 of 51, older code; last 2026-12-20 | 6 of 21, older code; last 2026-12-20 | Not yet; 8 of 9 in a container |
| VTi 15/16 | Does not run there | 15 of 20, older code; last 2026-12-20 | 5 of 9, older code; last 2026-12-20 |
| Another image with Python 2 | Does not run there | 7 of 21, older code; last 2026-12-19 | 9 of 10, older code; last 2026-12-19 |
| Original Vu+ image | Does not run there | 6 of 21, older code; last 2026-12-19 | Not yet; 8 of 9 in a container |
| DreamOS | Does not run there | Not yet | Does not run there |

| Neutrino | Neutrino client |
|---|---|
| NI-Neutrino | 8 of 15: 6 older code, 2 version unknown; last 2026-12-23 |
| neutrino-tangos | 4 of 15, older code; last 2026-12-20 |
| neutrino-ddt | 4 of 14: 3 older code, 1 known problem; last 2026-12-20 |
| gui-neutrino (Tuxbox, also for Neutrino-HD) | 2 of 15, older code; last 2026-12-20 |

| Tuner | Plugin |
|---|---|
| DVB-S2 FBC | 5 of 6, older code; last 2026-12-20 |
| DVB-S2, not FBC | Not yet |
| Unicable / JESS | Not yet |
| Positioner | Not yet |
| Multistream / PLS | Not yet |
| T2MI | Not yet |
| DVB-C | Not yet |
| DVB-T/T2 | Not yet |
| No tuner for it | 2 of 3, version unknown; last 2026-12-19 |

| List | Read by a program |
|---|---|
| satellites | 7 of 26: 5 older code, 2 version unknown; last 2026-12-23 |
| cables | Not yet |
| terrestrial | Not yet |
<!-- END generated -->

Every receiver was a Vu+ (Solo4K, Uno4K SE, Uno4K) or a Coolstream Trinity Duo, with satellite only: one dish with 13.0E, 19.2E,
23.5E and 28.2E. The [table per receiver model](https://github.com/kevinrossnl/dvb-tuning/blob/results/reports/testing-matrix-models.md) says which part ran on which.

## Known problems

- **VTi 16 on the Solo4K:** the driver of the built-in WLAN (rt5370sta) stops enigma2 at the start, also with the lists of the
  image itself. Without that driver VTi starts, but a reboot from VTi hangs until the power is switched off and on.
- **neutrino-ddt:** a known problem with `crontab`, described with the [Neutrino tables](https://github.com/kevinrossnl/dvb-tuning/blob/results/reports/testing-matrix-neutrino.md).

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
| Cable and terrestrial tuners: a VU+ Zero 4K with DVB-C/T2, a DVB-C/T2 Dual Hybrid tuner for the Solo4K, a USB DVB-T2/C tuner and a DVB-T2 antenna | 37 | N7 |
| A Dreambox clone (DM800se, MIPS, DVB-S2 not FBC) | 2 | N8 |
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
