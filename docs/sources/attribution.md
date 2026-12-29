# Sources and attribution

Every source this project reads, with its URL, its licence or terms and the attribution it asks for. The results branch has the same list with the date every source was last read (`SOURCES.md`). How a source asks for its data to be removed: [takedown.md](takedown.md).

This file is generated from the tables the generator uses: `python3 -m dvbgen attribution docs` (the tests check that it is current).

## Licence of the output

The files this project makes (`satellites.xml`, `cables.xml`, `terrestrial.xml`, `atsc.xml`, the services in `services/`, the files of the other formats in `formats/` (dvbv5, Neutrino, VDR, DVBViewer/TransEdit, Kaffeine, Satlink ST-6986 and Satlook Micro), the report, `CHANGES.md`, `*-changes.json`, the files in `provenance/`) are published under the [GNU General Public License v2.0 or later (GPL-2.0-or-later)](https://www.gnu.org/licenses/old-licenses/gpl-2.0.html), which fits the GPL-2.0 of dtv-scan-tables, a source of the cable, terrestrial and ATSC lists. The files per source in `sources/` of the results branch keep the licence or terms of their own source, named in the tables below and in each file. The code of this project is under the same licence (`LICENSE`).

Only facts are taken from the sources: transponder and network parameters (frequency, polarization, symbol rate, modulation, IDs) and the names of satellites, networks and services. Where a source has terms of its own, they are named below and apply to its data.

## Open lists

Read at every results run (at most once per 24 hours). The downloaded files are kept in the GitHub Actions cache of the workflows and are not published; the output and the per-source files of the results branch hold only the values taken from them.

| Source | URL | Used for | Licence or terms | Attribution |
|---|---|---|---|---|
| tvheadend, dtv-scan-tables | [github.com](https://github.com/tvheadend/dtv-scan-tables) | cable (dvb-c/), terrestrial (dvb-t/) and ATSC (atsc/) lists | GPL-2.0, the licence of that repository | dtv-scan-tables |
| dvb-tuning, TV channels per country with ATSC | `curated/atsc/plan.json` | atsc.xml (every channel of a country, from the references named in that file) | GPL-2.0-or-later, this project | none needed |
| dvb-tuning, lists to search every channel | `docs/how-it-works/scan-lists.md` | cables.xml and terrestrial.xml (made by calculation, no data of others) | GPL-2.0-or-later, this project | none needed |
| HansSettings (channel list) | [gitlab.openpli.org](https://gitlab.openpli.org/openpli/hanssettings) | the lamedb transponders of the channel list (a vote, weight 1.5 by default; never enough alone to put a transponder in satellites.xml, and left out of the files of every other format); the lamedb itself is not published | [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/), by HansSettings: attribution required, no commercial use | HansSettings |

## Satellite feeds

The maintainers read these public websites (respecting robots.txt, never past a bot check) and the lists operators broadcast in the clear, and deliver the transponders and services as feeds; the generator weighs them like the other sources.

| Source | URL | Used for | Licence or terms | Attribution |
|---|---|---|---|---|
| LyngSat feed | [www.lyngsat.com](https://www.lyngsat.com) | transponders and services of the public website, delivered by the maintainers as a feed (`inputs/feeds/lyngsat.json`) | the terms of lyngsat.com apply to its data; the transponder parameters are shared as facts | Source: LyngSat (lyngsat.com) |
| KingOfSat feed | [kingofsat.net](https://kingofsat.net) | transponders and services of the public website, delivered by the maintainers as a feed (`inputs/feeds/kingofsat.json`) | the terms of kingofsat.net apply to its data; the transponder parameters are shared as facts | Source: KingOfSat (kingofsat.net) |
| Operators' lists from the signal | [www.ses.com](https://www.ses.com) | confirms transponders of the other sources (it adds none); read from the satellite signal by the maintainers and delivered as a feed (`inputs/feeds/sat-si.json`) | service information broadcast in the clear (ETSI EN 300 468); the transponder parameters are shared as facts | Source: service information broadcast by SES, M7 Group and the other operators of the transponders read |

## Cable and terrestrial: official sources

Regulators, network operators and cable providers (`dvbgen/official/`). They are in the report and vote only with the setting `CABLES_TERRESTRIAL_FEEDS_VOTE`; what is special about a source, and which sources are not used, is in the notes for [cable](cables-notes.md), [terrestrial](terrestrial-notes.md), [outside Europe](cables-terrestrial-overseas.md) and [ATSC](atsc-notes.md).

- [Attribution: official cable sources](attribution-cable.md): 60 sources
- [Attribution: official terrestrial sources](attribution-terrestrial.md): 54 sources
- [Attribution: official ATSC sources](attribution-atsc.md): 4 sources

## Checks only

Read for the checks in the report; nothing of them goes into the output files.

| Source | URL | Used for | Licence or terms | Attribution |
|---|---|---|---|---|
| ČTÚ (CZ) | [ctu.gov.cz](https://ctu.gov.cz/vyhledavaci-databaze/prehled-televiznich-vysilacu?op=Hledat) | the check of terrestrial.xml (report only; the downloaded files are not published) | © ČTÚ; ČTÚ open data terms (share, use, cite, also commercially) | Source: ČTÚ (Český telekomunikační úřad) |
| MTDFP (ES) | [digital.gob.es](https://digital.gob.es/telecomunicaciones-infraestructuras-digitales/areas-interes/espectro-radioelectrico/servicio-radiodifusion-sonora-tv/estaciones-television-digital/estaciones-td-ambito-estatal) | the check of terrestrial.xml (report only; the downloaded files are not published) | Spanish public sector reuse conditions (Ley 37/2007, datos.gob.es/aviso-legal) | Source: Ministerio para la Transformación Digital y de la Función Pública |
| Traficom (FI) | [opendata.traficom.fi](https://opendata.traficom.fi/swagger/ui/index#/TVAsematiedot) | the check of terrestrial.xml (report only; the downloaded files are not published) | Traficom open data: free use with attribution | Source: Traficom (Finnish Transport and Communications Agency) |
| Ofcom (GB) | [www.ofcom.org.uk](https://www.ofcom.org.uk/tv-radio-and-on-demand/coverage-and-transmitters/transmitter-frequency) | the check of terrestrial.xml (report only; the downloaded files are not published) | Ofcom re-use terms: free use with attribution | Contains Ofcom data (c) Ofcom |
| ITU, Space Network List (annexes of the report to UN-COPUOS STSC) | [www.itu.int](https://www.itu.int/en/ITU-R/space/snl/Pages/default.aspx) | the position check and gate (report only; the workbook is not published, only the parsed filings: name, administration, nominal longitude) | © ITU; read for a check only | Source: ITU |
| CelesTrak, GP data of the active geosynchronous objects | [celestrak.org](https://celestrak.org/NORAD/elements/) | the position check and gate (report only; the downloaded elements are not published, only the derived longitude, inclination and drift of the geostationary objects) | the usage terms of celestrak.org; read for a check only | Source: CelesTrak |
| The fleet pages of the satellite operators | `curated/satellites/operators.json` | the position check (report only); one page per operator, listed in that file | the terms of each site | the operator |

## Receiver scans

The scans that contributors send in by pull request (`inputs/receivers/` of the main branch) are published under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) by their contributors; they are the main source of the output.
