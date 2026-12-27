# dvbv5 initial-tuning files

The transponders of this run in the dvbv5 format of libdvbv5 (v4l-utils), the format of
[dtv-scan-tables](https://github.com/tvheadend/dtv-scan-tables): for `dvbv5-scan`, TVHeadend ("pre-defined muxes"),
w_scan_cpp, Kaffeine and VDR (through `dvb-format-convert`). One `[CHANNEL]` block per transponder, the name of the
satellite, provider or region as a comment line at the top of each file:

- `dvb-s/`: from `satellites.xml`, one file per satellite entry, named `<Name>-<position>E|W` (FREQUENCY in kHz,
  POLARIZATION, SYMBOL_RATE, INNER_FEC, DELIVERY_SYSTEM DVBS or DVBS2, MODULATION, STREAM_ID for multistream
  transponders, PLS_CODE and PLS_MODE for scrambled ones).
- `dvb-c/`: from `cables.xml`, one file per cable provider, named `<country>-<name>` as in dtv-scan-tables (FREQUENCY in
  Hz, DELIVERY_SYSTEM DVBC/ANNEX_A or DVBC/ANNEX_C, SYMBOL_RATE, INNER_FEC, MODULATION, INVERSION).
- `dvb-t/`: from `terrestrial.xml`, one file per terrestrial region, named `<country>-<name>` (FREQUENCY in Hz,
  DELIVERY_SYSTEM DVBT or DVBT2, BANDWIDTH_HZ, CODE_RATE_HP, CODE_RATE_LP, MODULATION, TRANSMISSION_MODE,
  GUARD_INTERVAL, HIERARCHY, INVERSION, STREAM_ID = the PLP for DVB-T2).
- `dvbv5.tar.gz`: all of the above in one download; `SHA256SUMS`: the checksum of every file of this folder.

`<country>` is the lower-case ISO country code (`uk` for the United Kingdom, as in dtv-scan-tables; `auto` for a list
without a country). A value enigma2 has as auto is `AUTO` (`QAM/AUTO` for a modulation; BANDWIDTH_HZ is left out).
`dvb-c/` and `dvb-t/` are only there when the run made `cables.xml` and `terrestrial.xml`.

Use, for example: `dvbv5-scan -l UNIVERSAL dvb-s/Astra-1N-1P-19.2E`, `dvbv5-scan dvb-c/de-Example`; for VDR: scan first
(`dvbv5-scan -o channels.conf dvb-t/uk-Example`), then convert what the scan found:
`dvb-format-convert -I DVBV5 -O VDR channels.conf vdr-channels.conf`. These files themselves have no channel names, which
the VDR format needs (dvb-format-convert skips every entry of them); `formats/vdr/` has VDR's own format without a scan.
More: docs/data/formats/dvbv5.md of the main branch.

PLS_CODE and PLS_MODE are read by TVHeadend; libdvbv5 skips them (a DVB-S2 transponder with physical layer scrambling
needs a program and driver that support it). "DVB-T or T2" (enigma2 tries both) is two blocks on one frequency, DVBT and
DVBT2, so a scan tries both too. Left out, because the format has no field for them: the T2MI values
(satellite) and the scan flags of enigma2. Left out as well:
satellite transponders that only the channel list HansSettings knows (its licence, CC BY-NC 4.0, does not allow free
reuse).
Licence of these files: GPL-2.0-or-later, the same terms as satellites.xml, cables.xml and terrestrial.xml (see the
README of the branch).
