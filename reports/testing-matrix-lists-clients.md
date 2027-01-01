# Test matrix: lists per country, Neutrino and VDR

Made from [testing-matrix.json](https://github.com/kevinrossnl/dvb-tuning/blob/main/docs/maintainers/testing-matrix.json). How the tests are done: [testing-register.md](https://github.com/kevinrossnl/dvb-tuning/blob/main/docs/maintainers/testing-register.md). Can you help? [testing.md](https://github.com/kevinrossnl/dvb-tuning/blob/main/docs/maintainers/testing.md). All tables: [testing-matrix.md](testing-matrix.md); [enigma2 plugin](testing-matrix-enigma2.md), [tuners and command line](testing-matrix-receivers.md), [receiver models](testing-matrix-models.md), [channel-lists-update.sh and the lite plugin](testing-matrix-scripts.md), [Neutrino, shells and downloaders](testing-matrix-neutrino.md), [formats and workflows](testing-matrix-formats.md), [lists per country and per position](testing-matrix-lists.md).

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

A cell names the evidence (B = a real receiver or run, K = a known problem, C = automated tests, S = a check with the real program, R = a run in a container of the image rootfs) and what is needed (N, under [What is needed](#what-is-needed)); the evidence is listed under the first table of this page that uses it. In the image columns ❌ means: not run on that image yet; the CI column says whether the tests cover the logic. `🕓 B5 · 📦 R3`: the box test is older than the code, the rootfs run R3 is current ([how the age is worked out](https://github.com/kevinrossnl/dvb-tuning/blob/main/docs/maintainers/testing-register.md#the-age-of-a-test)).

**This page: 24 combinations: ✅ 1, ❔ 0, 🕓 3, 📦 0, 📦🕓 14, 🧪 6, ⚠️ 0, 🧰 0, ❌ 0, n/a 0**; all pages: 971 combinations: ✅ 22, ❔ 20, 🕓 401, 📦 0, 📦🕓 114, 🧪 193, ⚠️ 3, 🧰 21, ❌ 142, n/a 55 (state of 2026-12-30).

## Countries and satellites in the Neutrino client: function × image

The options -c, -C and -P of channel-lists-update-neutrino.sh ([neutrino.md](https://github.com/kevinrossnl/dvb-tuning/blob/main/docs/users/neutrino.md#country-and-parts)). Not tested yet: a list of several countries loaded by a running Neutrino (it needs a cable or terrestrial tuner).

| Function | CI | NI-Neutrino | neutrino-tangos | neutrino-ddt | gui-neutrino (Tuxbox) |
| --- | :---: | :---: | :---: | :---: | :---: |
| -c nl,de: several countries in one terrestrial.xml | 🧪 C18 | 🕓 B100 | 📦🕓 R43 | 📦🕓 R42 | 📦🕓 R41 |
| -c auto: the country of the scan settings, else of the time zone | 🧪 C18 | 🕓 B100 | 📦🕓 R43 | 📦🕓 R42 | 📦🕓 R41 |
| -C: the cable providers of the chosen countries | 🧪 C18 | 🕓 B100 | 📦🕓 R43 | 📦🕓 R42 | 📦🕓 R41 |
| -P: satellites by position, those set up in Neutrino always | 🧪 C18 | ✅ B127 B100 | 📦🕓 R43 | 📦🕓 R42 | 📦🕓 R41 |

20 combinations: ✅ 1, ❔ 0, 🕓 3, 📦 0, 📦🕓 12, 🧪 4, ⚠️ 0, 🧰 0, ❌ 0, n/a 0.

- **B100**: 2026-12-28, Coolstream Trinity Duo (DVB-S2, AVL6211), NI-Neutrino nightly 2025-04-13 (BusyBox 1.36.1 ash without the command built-in, no sha256sum or openssl), channel-lists-update-neutrino.sh: install, unchanged, a list with only another date unchanged, previous twice, original, cron and uncron; the default source on GitHub (checksum with Lua, 211 satellites, unchanged on the second run); GNU wget 1.21.3, curl and BusyBox sh over http; pzapit -c and -R restart; -c nl,de and -C nl,de as put together on a PC, -P auto (4 positions), 5W-10E and all, -c auto from the region and from the cable provider in scan.conf; the Lua menu: update, country (ad), settings, previous, the lists of the image. Neutrino starts with satellites.xml and keeps the four satellites that are set up. Scan by the menu, NIT off, from an empty channel list: 13.0E 1514 services, 19.2E 1083, 23.5E 665, 28.2E 602. *Version `78f1210cd2`.*
- **B127**: 2026-12-30, Coolstream Trinity Duo, NI-Neutrino nightly, channel-lists-update-neutrino.sh of version 1.1: status, dry run, update from GitHub (210 satellites, unchanged on the second run), previous twice, original, pzapit -c, -P auto as a dry run (4 satellites). No scan. *Version `a9c76f6c22`.*
- **C18**: tests/clients/neutrino/test_neutrino_update.py: a fake results folder and fake Neutrino programs, run with sh, dash and BusyBox sh; the Lua menu against stand-ins.
- **R41**: 2026-12-28, Tuxbox-Neutrino (Tuxbox-OS 4.0.35, own build) (images for the VU+ Solo4K, VU+ Zero 4K) in a container of the image rootfs (QEMU arm): 20 checks passed on both *Version `03ffdfbdea`.*
- **R42**: 2026-12-28, neutrino-ddt (DDT-Neutrino 4.0.0, own build) (images for the VU+ Solo4K, VU+ Zero 4K) in a container of the image rootfs (QEMU arm): 15 checks passed on both; not passed: neutrino.default_source *Version `03ffdfbdea`.*
- **R43**: 2026-12-28, neutrino-tangos (tc-buildsystem, own build) (images for the VU+ Solo4K, VU+ Zero 4K) in a container of the image rootfs (QEMU arm): 16 checks passed on both *Version `03ffdfbdea`.*

## Files per country in the VDR client

The option --country of channel-lists-update-vdr.sh.

| Function | CI | VDR machine |
| --- | :---: | :---: |
| install --country: every file of a country, a channel ID once | 🧪 C31 | 📦🕓 RV3 RV2 |
| --country auto: the country of the time zone | 🧪 C31 | 📦🕓 RV3 RV2 |

4 combinations: ✅ 0, ❔ 0, 🕓 0, 📦 0, 📦🕓 2, 🧪 2, ⚠️ 0, 🧰 0, ❌ 0, n/a 0.

- **C31**: tests/clients/vdr/test_vdr_update.py: channel-lists-update-vdr.sh with sh, dash and BusyBox sh against a local results folder and file:// downloads with curl, a fake systemctl; -u with GNU wget (tries once) and with BusyBox wget (refused without -k) through a fake wget.
- **RV2**: 2026-12-22, a VDR host in a container: Debian 13 with VDR 2.6.9 (no tuner, SAT>IP off), GNU wget 1.25.0, curl 8.14.1, BusyBox 1.37.0 and dash: a cable file and a services group installed over http with every downloader and shell (VDR stopped and started, unchanged on the second run, restore); install --country nl over http puts 288 channels in channels.conf and VDR has every one (SVDRP LSTC), unchanged with BusyBox sh; --country auto gives nl for Europe/Amsterdam. *Version `5a8628bacf`.*
- **RV3**: 2026-12-28, a VDR host in a container: Debian 13 with VDR 2.6.9 (no tuner, SAT>IP off), GNU wget 1.25.0, curl 8.14.1, BusyBox 1.37.0 and dash: a cable file and a services group installed over http with every downloader and shell (VDR stopped and started, unchanged on the second run, restore); install --country nl puts 450 channels in channels.conf and VDR has every one (SVDRP LSTC), unchanged with BusyBox sh; --country auto gives nl for Europe/Amsterdam; all 45266 lines of the results load without an error. *Version `3b119cbce8`.*

## What is needed

No cell on this page waits for hardware or a decision.
