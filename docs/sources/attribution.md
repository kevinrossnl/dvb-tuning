# Sources and attribution

Where does the data come from, and what may you do with it? This page names every source, with its address, its licence or terms, and the attribution: how the source wants to be named.

- **You use the lists:** read [the licence of the output](#licence-of-the-output).
- **You want to know when a source was last read:** [`SOURCES.md`](https://github.com/kevinrossnl/dvb-tuning/blob/results/SOURCES.md) on the results branch has the same list with dates.
- **You own a source and want its data removed:** see [Removal requests](takedown.md).

This page is made by a program, so do not edit it: `python3 -m dvbgen attribution docs`.

## Licence of the output

You may use, change and share the files this project makes under the [GNU General Public License v2.0 or later (GPL-2.0-or-later)](https://www.gnu.org/licenses/old-licenses/gpl-2.0.html), which fits the GPL-2.0 of dtv-scan-tables, a source of the cable, terrestrial and ATSC lists. That goes for:

- the lists `satellites.xml`, `cables.xml`, `terrestrial.xml` and `atsc.xml`;
- the same lists for other programs and meters, in `formats/`: dvbv5, Neutrino, VDR, DVBViewer/TransEdit, Kaffeine, Satlink ST-6986 and Satlook Micro;
- the services in `services/`;
- the report, `CHANGES.md`, `*-changes.json` and the files in `provenance/`;
- the code of this project (`LICENSE`).

**Not for the files per source**, in `sources/` of the results branch. Each of them keeps the licence or terms of its own source. The tables on this page and the file itself name them.

**Only facts are taken from the sources:** the values that a receiver needs to tune (frequency, polarization, symbol rate, modulation, IDs), and the names of satellites, networks and services. When a source has terms of its own, they are in its row and apply to its data.

## Open lists

Lists that anyone may download, and two that this project makes itself. Every results run reads them, at most once per 24 hours. The downloaded files are not published. The published files hold only the values taken from them.

| Source | URL | Used for | Licence or terms | Attribution |
|---|---|---|---|---|
| tvheadend, dtv-scan-tables | [github.com](https://github.com/tvheadend/dtv-scan-tables) | cable (dvb-c/), terrestrial (dvb-t/) and ATSC (atsc/) lists | GPL-2.0, the licence of that repository | dtv-scan-tables |
| dvb-tuning, TV channels per country with ATSC | `curated/atsc/plan.json` | atsc.xml (every channel of a country, from the references named in that file) | GPL-2.0-or-later, this project | none needed |
| dvb-tuning, lists to search every channel | `docs/how-it-works/scan-lists.md` | cables.xml and terrestrial.xml (made by calculation, no data of others) | GPL-2.0-or-later, this project | none needed |
| HansSettings (channel list) | [gitlab.openpli.org](https://gitlab.openpli.org/openpli/hanssettings) | satellites.xml: the transponders of this channel list count as one vote (weight 1.5 by default), never enough alone to put a transponder in the list. They are left out of the files of every other format, and the channel list itself is not published | [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/), by HansSettings: attribution required, no commercial use | HansSettings |

## Satellite feeds

A feed is a file with the transponders and services of one source. The maintainers make these feeds from public websites, and from the lists that operators broadcast unencrypted. They respect robots.txt and never go past a bot check. In the vote these feeds are weighed like the other sources.

| Source | URL | Used for | Licence or terms | Attribution |
|---|---|---|---|---|
| LyngSat feed | [www.lyngsat.com](https://www.lyngsat.com) | transponders and services of the public website, delivered by the maintainers as a feed (`inputs/feeds/lyngsat.json`) | the terms of lyngsat.com apply to its data; the transponder parameters are shared as facts | Source: LyngSat (lyngsat.com) |
| KingOfSat feed | [kingofsat.net](https://kingofsat.net) | transponders and services of the public website, delivered by the maintainers as a feed (`inputs/feeds/kingofsat.json`) | the terms of kingofsat.net apply to its data; the transponder parameters are shared as facts | Source: KingOfSat (kingofsat.net) |
| Operators' lists from the signal | [www.ses.com](https://www.ses.com) | confirms transponders of the other sources and adds none; read from the satellite signal by the maintainers and delivered as a feed (`inputs/feeds/sat-si.json`) | service information broadcast in the clear (ETSI EN 300 468); the transponder parameters are shared as facts | Source: service information broadcast by SES, M7 Group and the other operators of the transponders read |

## Cable and terrestrial: official sources

Lists from the regulators, network operators and cable providers themselves. They are always in the report. They only count for the lists when the setting `CABLES_TERRESTRIAL_FEEDS_VOTE` is on.

What is special about a source, and which sources are not used: the notes for [cable](cables-notes.md), [terrestrial](terrestrial-notes.md), [outside Europe](cables-terrestrial-overseas.md) and [ATSC](atsc-notes.md).

- [Attribution: official cable sources](attribution-cable.md): 78 sources
- [Attribution: official terrestrial sources](attribution-terrestrial.md): 59 sources
- [Attribution: official ATSC sources](attribution-atsc.md): 4 sources

## Checks only

The lists are compared with these sources, to find mistakes. Nothing of them goes into the published lists.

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

The main source of the lists: what the receivers of contributors measured themselves. The scans are in `inputs/receivers/` of the main branch. Their contributors publish them under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/): anyone may use them for anything.
