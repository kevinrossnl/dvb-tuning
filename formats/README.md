# The lists in every format

- [enigma2/](enigma2/): `satellites.xml`, `cables.xml`, `terrestrial.xml` and `atsc.xml` for enigma2 receivers (the files the
  plugin Channel Lists Update and `channel-lists-update.sh` install), with their `SHA256SUMS`; the same lists per
  country (`terrestrial/<cc>.xml`, `cables/<cc>.xml`, with `_common.xml` for the lists of every country) and per
  orbital position (`satellites/19.2e.xml`), and `index.json` with every part, its checksum and its counts. Every
  part is a complete file; the common part and the countries in the order of the index give the full list.
- [dvbv5/](dvbv5/): the same transponders as dvbv5 initial-tuning files (dtv-scan-tables format) for Linux DVB
  programs: dvbv5-scan, TVHeadend, VDR, Kaffeine, w_scan_cpp; `dvbv5.tar.gz` has all of them in one download.
- [neutrino/](neutrino/): the same lists as Neutrino scan lists (gui-neutrino of the Tuxbox-Project and its forks):
  `satellites.xml`, `cables.xml` and one `terrestrial/<country>.xml` per country, for `/var/tuxbox/config`;
  `neutrino.tar.gz` has all of them in one download.
- [vdr/](vdr/): the same transponders as channels.conf files for VDR (one file per satellite, cable provider and
  terrestrial region, transponder lines from which VDR finds the channels); `vdr.tar.gz` has all of them in one
  download.
- [dvbviewer/](dvbviewer/): `dvbviewer.tar.gz`, the satellite transponders as `.ini` transponder lists for the Windows
  program DVBViewer and its tool TransEdit, one file per orbital position (only as this archive). ProgDVB:
  use `enigma2/satellites.xml` (tested with ProgDVB 7.80.2: it reads the list of satellites from it).
- [kaffeine/](kaffeine/): `kaffeine.tar.gz`, the same transponders as `scanfile.dvb`, the one file with scan lists of
  the Linux program Kaffeine (only as this archive).
- [satlink/](satlink/): **experimental**, `user_db.bin` for the satellite meter Satlink ST-6986. It replaces all channels and
  settings of the meter, so read the README of the folder first. `satlink.tar.gz` has all files in one download.
- [satlook/](satlook/): **experimental**, `.smd` lists for the satellite meters Satlook Micro+, Micro G2 and Micro HD, one per part of
  the world. A list replaces the one in the meter, so read the README of the folder first. `satlook.tar.gz` has all files in one
  download.

Every format is made from the same run: the same transponders, the same licence (GPL-2.0-or-later, see the README of
the branch).
