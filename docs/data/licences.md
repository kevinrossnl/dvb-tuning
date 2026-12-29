# Licences

You may use, change and share the published lists under the [GNU General Public License v2.0 or
later](https://www.gnu.org/licenses/old-licenses/gpl-2.0.html) (GPL-2.0-or-later).

| What | Licence | Good to know |
|---|---|---|
| The published lists: enigma2, dvbv5, Neutrino, VDR, DVBViewer/TransEdit, Kaffeine, Satlink ST-6986 and Satlook Micro | GPL-2.0-or-later | It fits the GPL-2.0 of dtv-scan-tables, a source of the cable, terrestrial and ATSC lists |
| The services, the reports, `CHANGES.md` and `metadata/` | GPL-2.0-or-later | Names and IDs of channels are facts. Those from the feeds keep the terms of the website |
| One file per source, in `sources/` of the `results` branch | The terms of that source | Named in each file |
| The feeds in `inputs/feeds/` | The terms of the website they come from | |
| Receiver scans in `inputs/receivers/` | [CC0 1.0](../../DATA-LICENSE) | You may use them for anything |
| The code | GPL-2.0-or-later ([LICENSE](../../LICENSE)) | [A few files](#files-of-this-repository) have another licence |

The full text about the data is in [DATA-LICENSE](../../DATA-LICENSE).

## Data of the sources

[Sources and attribution](../sources/attribution.md) has every source with its licence and the attribution it asks for. The
largest open lists:

| Source | Licence |
|---|---|
| dtv-scan-tables | GPL-2.0 |
| HansSettings | CC BY-NC 4.0: not for commercial use |

Transponders that only HansSettings knows are therefore left out of every format except the enigma2 lists.

Values of a transponder, such as the frequency, polarization and symbol rate, are shared as facts.

The `results` branch has the text of the GPL-2.0 as `LICENSE`.

## Files of this repository

[REUSE.toml](../../REUSE.toml) names the licence of every file, in the [REUSE](https://reuse.software) format. The texts are
in `LICENSES/`. Files with another licence or origin:

- `clients/enigma2/plugin/ChannelListsUpdate/qrcodegen.py`: MIT.
- `dvbgen/namespace.py`, `dvbgen/formats/enigma2.py` and `dvbgen/formats/lamedb5.py`: made from enigma2, so they follow
  its GPL version 2.
- `clients/enigma2-lite/plugin/ChannelListsUpdateLite/roots.pem`: public root certificates of Let's Encrypt, DigiCert and Sectigo.
- `dvbgen/map/shapes.json`: made from [Natural Earth](https://www.naturalearthdata.com/), which is in the public domain.

## What you send in

A receiver scan in a pull request is published under CC0 1.0. A code contribution is published under GPL-2.0-or-later.
