# Attribution: official ATSC sources

Lists from the regulators, network operators and cable providers themselves. Each row has the address, the licence or terms, and the attribution: how the source wants to be named.

The other sources, and what you may do with the lists: [Sources and attribution](attribution.md). This page is made by a program, so do not edit it: `python3 -m dvbgen attribution docs`.

"Used for" names the feed, the file with the lines of that source, and how it is read:

- **weekly**: the workflow `cables-terrestrial-sources` reads the source;
- **by the maintainers**: they deliver the feed in `inputs/feeds/`.

| Source | URL | Used for | Licence or terms | Attribution |
|---|---|---|---|---|
| ISED, Spectrum Management System Authorization Data Extract, broadcast service (CSV in a zip) (CA) | [open.canada.ca](https://open.canada.ca/data/en/dataset/508040d7-6fa9-46e4-afbc-aa61f3ca317e) | `atsc/ca-ised.json`, weekly | Open Government Licence - Canada (open.canada.ca/en/open-government-licence-canada) | Source: Innovation, Science and Economic Development Canada (ISED). Contains information licensed under the Open Government Licence - Canada |
| INE, national catalogue of radio stations and television channels (XLSX) (MX) | [www.ine.mx](https://www.ine.mx/actores-politicos/administracion-tiempos-estado/catalogo-medios-aprobados/) | `atsc/mx-ine.json`, by the maintainers | no licence stated with the catalogue; only facts are taken | Source: Instituto Nacional Electoral (INE), Mexico, Catalogo Nacional de estaciones de radio y canales de television (ine.mx) |
| FCC, public inspection files: licensed full-power and Class A television stations (JSON API) (US) | [publicfiles.fcc.gov](https://publicfiles.fcc.gov/developer) | `atsc/us-fcc.json`, weekly | free for everyone under the API terms of service of the FCC (fcc.gov/general/api-terms-service); the source must be named | Source: Federal Communications Commission, Public Inspection Files (publicfiles.fcc.gov) |
| FCC, TV Query: every licensed television station, also low power and translators (US) | [www.fcc.gov](https://www.fcc.gov/media/television/tv-query) | `atsc/us-fcctvq.json`, by the maintainers | station data of a US federal agency; no licence stated on the page | Source: Federal Communications Commission, TV Query (fcc.gov) |
