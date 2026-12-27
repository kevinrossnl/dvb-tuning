# Formats

The same transponders in every format of the `formats/` folder of the `results` branch.

## Pages

- [enigma2: satellites.xml, cables.xml and terrestrial.xml](enigma2.md): the enigma2 files
- [dvbv5 initial-tuning files (dvbv5-scan, TVHeadend, VDR, Kodi back-ends)](dvbv5.md): dvbv5 initial-tuning files
- [Neutrino scan lists (gui-neutrino and its forks)](neutrino.md): satellites.xml, cables.xml and terrestrial.xml for
  /var/tuxbox/config, the mapping of every value and Neutrino's limits
- [VDR channels.conf files](vdr.md): transponder lines per satellite, cable provider and terrestrial region, and the
  services as VDR channels; every parameter and what is left out
- [DVBViewer/TransEdit transponder lists](dvbviewer.md): `.ini` files per orbital position, what is certain about the
  form and what is not. ProgDVB: use `satellites.xml` (tested with 7.80.2: it reads the list of satellites from it)
- [Kaffeine scan data](kaffeine.md): `scanfile.dvb` with every satellite, cable provider and terrestrial region
- [Satlink ST-6986](satlink.md): **experimental**, `user_db.bin` for this satellite meter, the format and what is not certain.
  Another receiver or meter that saves its list as `user_db.bin`? [Help us test it](../../users/satlink.md#other-receivers-and-meters).
- [Satlook Micro](satlook.md): **experimental**, `.smd` lists for the satellite meters Satlook Micro+, Micro G2 and Micro HD, one per part
  of the world, and which other Satlook meters use another file
