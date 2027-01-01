# What is tested: the full tables

Made from [testing-matrix.json](https://github.com/kevinrossnl/dvb-tuning/blob/main/docs/maintainers/testing-matrix.json) (state of 2026-12-30). The short version, and how to help: [testing.md](https://github.com/kevinrossnl/dvb-tuning/blob/main/docs/maintainers/testing.md).

Of the 916 combinations of a function with an image, tuner, receiver or program, 446 ran on a real receiver or in a real run: 22 with the code of today, 401 with older code, 20 with a version that was not written down and 3 with a known problem. Another 114 ran only in a container of the image (114 with older or unknown code), 193 only in automated tests, and 163 not at all.

- ✅: tested on a real receiver (or a real run on GitHub), with the current code
- ❔: tested on a receiver, but the version was not written down: it may be older than the current code
- 🕓: tested on a receiver, but with an older version than the current code: needs a retest
- 📦: tested in a container of the image rootfs (QEMU): the image's own shell, BusyBox, Python, opkg and OpenSSL, with fixtures of real boxes instead of tuners; no enigma2 screens, tuners or standby
- 📦🕓: tested in such a container, but with an older or unknown version
- 🧪: only automated tests: CI with stand-ins, fixtures or a fake root, or a check with the real program without a tuner; where the evidence says so, only a code review
- ⚠️: tested, known problem
- 🧰: can not be tested with the test farm as it is: something is needed (N..., see "What is needed")
- ❌: not tested
- n/a: does not apply

| Part | Combinations | ✅ | ❔ | 🕓 | 📦 | 📦🕓 | 🧪 | ⚠️ | 🧰 | ❌ | n/a |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Plugin for enigma2: function × image](testing-matrix-enigma2.md#plugin-for-enigma2-function--image) | 210 | 0 | 5 | 88 | 0 | 31 | 30 | 0 | 0 | 56 | 0 |
| [Plugin for enigma2: function × tuner and reception](testing-matrix-receivers.md#plugin-for-enigma2-function--tuner-and-reception) | 54 | 0 | 2 | 9 | 0 | 0 | 32 | 0 | 0 | 1 | 10 |
| [Command line channel-lists-update: option × image](testing-matrix-receivers.md#command-line-channel-lists-update-option--image) | 56 | 0 | 1 | 34 | 0 | 13 | 8 | 0 | 0 | 0 | 0 |
| [Receivers: receiver model × part](testing-matrix-models.md#receivers-receiver-model--part) | 21 | 3 | 2 | 6 | 0 | 0 | 0 | 0 | 1 | 4 | 5 |
| [Update-only script channel-lists-update.sh: function × image](testing-matrix-scripts.md#update-only-script-channel-lists-updatesh-function--image) | 130 | 5 | 0 | 79 | 0 | 20 | 13 | 0 | 12 | 1 | 0 |
| [Channel Lists Update Lite (a menu around the script): function × image](testing-matrix-scripts.md#channel-lists-update-lite-a-menu-around-the-script-function--image) | 100 | 6 | 0 | 51 | 0 | 13 | 10 | 1 | 0 | 2 | 17 |
| [Neutrino: function × image](testing-matrix-neutrino.md#neutrino-function--image) | 55 | 6 | 0 | 12 | 0 | 3 | 11 | 2 | 0 | 20 | 1 |
| [Scripts: shell and downloader](testing-matrix-neutrino.md#scripts-shell-and-downloader) | 36 | 0 | 1 | 8 | 0 | 6 | 18 | 0 | 0 | 0 | 3 |
| [Formats: program × list](testing-matrix-formats.md#formats-program--list) | 81 | 1 | 1 | 5 | 0 | 0 | 30 | 0 | 2 | 27 | 15 |
| [Workflows on GitHub](testing-matrix-formats.md#workflows-on-github) | 20 | 0 | 8 | 0 | 0 | 0 | 10 | 0 | 1 | 1 | 0 |
| [Lists per country and position in the plugin: function × image](testing-matrix-lists.md#lists-per-country-and-position-in-the-plugin-function--image) | 98 | 0 | 0 | 48 | 0 | 11 | 14 | 0 | 0 | 25 | 0 |
| [Lists per country and position in channel-lists-update.sh and the lite plugin: function × image](testing-matrix-lists.md#lists-per-country-and-position-in-channel-lists-updatesh-and-the-lite-plugin-function--image) | 80 | 0 | 0 | 57 | 0 | 3 | 8 | 0 | 5 | 3 | 4 |
| [Countries and satellites in the Neutrino client: function × image](testing-matrix-lists-clients.md#countries-and-satellites-in-the-neutrino-client-function--image) | 20 | 1 | 0 | 3 | 0 | 12 | 4 | 0 | 0 | 0 | 0 |
| [Files per country in the VDR client](testing-matrix-lists-clients.md#files-per-country-in-the-vdr-client) | 4 | 0 | 0 | 0 | 0 | 2 | 2 | 0 | 0 | 0 | 0 |
| [Lists per country and position on the results branch](testing-matrix-lists.md#lists-per-country-and-position-on-the-results-branch) | 6 | 0 | 0 | 1 | 0 | 0 | 3 | 0 | 0 | 2 | 0 |
| **All** | **971** | **22** | **20** | **401** | **0** | **114** | **193** | **3** | **21** | **142** | **55** |

What the test farm needs for the 🧰 cells and some ❌ cells:

| What | Cells that wait for it | Name in the full tables |
|---|---:|---|
| A Dreambox with DreamOS (OE 2.5/2.6 with dpkg), for example a DM900, DM920 or DM7080 | 18 | N1 |
| A second GitHub account that is not on the list of trusted accounts | 1 | N3 |
| A dish on a DiSEqC 1.2/USALS motor (positioner), with its own cable to a test box | 6 | N4 |
| Unicable/JESS: an LNB or a multiswitch with Unicable (EN 50494) or JESS (EN 50607) | 6 | N5 |
| A position with multistream/PLS and T2MI transponders (9.0E or 39.0E): an extra LNB on the multi-LNB dish, holders and cable | 12 | N6 |
| Cable and terrestrial tuners: a VU+ Zero 4K with DVB-C/T2, a DVB-C/T2 Dual Hybrid tuner for the Solo4K, a USB DVB-T2/C tuner and a DVB-T2 antenna | 33 | N7 |
| The first release (waiting for a decision) | 1 | N11 |
| A Windows PC with DVBViewer and TransEdit | 1 | N12 |
| A tuner for ATSC (8VSB) or QAM-B cable, for example a USB stick, with a signal or a modulator | 2 | N13 |
| A satellite tuner that receives 16APSK/32APSK (DVB-S2X), in an enigma2 box or as a SAT>IP server | - | N-APSK |

Performance on real receivers (not counted here): [testing-matrix-performance.md](testing-matrix-performance.md), 0 of 32 values measured.
