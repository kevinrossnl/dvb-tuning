# Operator fleets

Generated from [operators.json](operators.json) by `scripts/satellites/operators_md.py`; edit the JSON, not this file.
Used by the position check ([how it works](../../docs/how-it-works/position-check.md)). Positions in degrees, east (E) or west (W);
*uncertain*: the position is not confirmed (not on the fleet page or in a second source, or the satellite may have
moved or be out of service); the column Position status gives the reason under it (`uncertain_reason`, one part per
line). Orbit: "inclined orbit 2.46°" for an inclination above 1 degree (`inclination`, CelesTrak), information only.
Dates in the tables are written with non-breaking hyphens, so GitHub does not break them in a narrow column.
Other names: the aliases of a satellite, as CelesTrak, the ITU or a fleet page write them (`aliases`; used to link it
to the CelesTrak objects).

20 operators, 166 satellites, 6 uncertain.

## Operators

| Operator | Country | Satellites | Checked | Fleet page | Fleet page access |
|---|---|---:|---|---|---|
| [ABS](#abs) | – | 4 | 2026‑12‑13 | [www.absatellite.com](https://www.absatellite.com/) | ok |
| [Arabsat](#arabsat) | SA | 7 | 2026‑12‑13 | [www.arabsat.com](https://www.arabsat.com/the-fleet/) | Cloudflare, by hand |
| [AsiaSat](#asiasat) | HK | 5 | 2026‑12‑13 | [www.asiasat.com](https://www.asiasat.com/) | ok |
| [EchoStar](#echostar) | US | 7 | 2026‑12‑13 | [www.sec.gov](https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0001415404&type=10-Q&dateb=&owner=include&count=40) | SEC filing, in the action |
| [Eutelsat](#eutelsat) | FR | 23 | 2026‑12‑13 | [www.eutelsat.com](https://www.eutelsat.com/en/satellites.html) | ok |
| [Gazprom Space Systems](#gazprom-space-systems) | RU | 4 | 2026‑12‑13 | [www.gazprom-spacesystems.ru](https://www.gazprom-spacesystems.ru/en/infrastructure/) | ok |
| [Hellas Sat](#hellas-sat) | – | 2 | 2026‑12‑13 | [www.hellas-sat.net](https://www.hellas-sat.net/) | ok |
| [Hispasat](#hispasat) | ES | 8 | 2026‑12‑13 | [www.hispasat.com](https://www.hispasat.com/en/satellite-fleet) | ok |
| [Intelsat (part of SES since 2025)](#intelsat-part-of-ses-since-2025) | – | 29 | 2026‑12‑13 | [my.intelsat.com](https://my.intelsat.com/ephemeris/public) | ok |
| [Measat](#measat) | MY | 3 | 2026‑12‑13 | [www.measat.com](https://www.measat.com/our-coverage/measat-fleet/) | robots.txt, by hand |
| [Nilesat](#nilesat) | EG | 2 | 2026‑12‑13 | [nilesat.org](https://nilesat.org/) | ok |
| [RSCC](#rscc) | RU | 9 | 2026‑12‑13 | [eng.rscc.ru](https://eng.rscc.ru/) | untrusted certificate |
| [SES](#ses) | LU | 32 | 2026‑12‑13 | [www.ses.com](https://www.ses.com/network-and-technology/technical-data-and-tools/satellite-orbital-data) | ok |
| [Space Norway (Telenor Satellite)](#space-norway-telenor-satellite) | NO | 3 | 2026‑12‑13 | [spacenorway.com](https://spacenorway.com/) | ok |
| [Spacecom (Amos)](#spacecom-amos) | IL | 3 | 2026‑12‑13 | [amos-spacecom.com](https://amos-spacecom.com/) | Cloudflare, by hand |
| [Star One](#star-one) | BR | 5 | 2026‑12‑13 | [www.starone.com.br](https://www.starone.com.br/) | legacy TLS |
| [Telesat](#telesat) | CA | 10 | 2026‑12‑13 | [www.telesat.com](https://www.telesat.com/geo-satellites/) | ok |
| [Thaicom (Gulf Space Technology since 2026)](#thaicom-gulf-space-technology-since-2026) | TH | 2 | 2026‑12‑13 | [www.gulfspacetech.com](https://www.gulfspacetech.com/satellites/satellites) | ok |
| [Türksat](#türksat) | TR | 6 | 2026‑12‑13 | [www.turksat.com.tr](https://www.turksat.com.tr/en/satellite/satellite-fleet) | ok |
| [Yahsat](#yahsat) | AE | 2 | 2026‑12‑13 | [www.yahsat.com](https://www.yahsat.com/) | timeout, by hand |

Country (`country`): the seat of the operator (ISO 3166-1 alpha-2), only where it is unambiguous; – where the seat and the registration differ.

Fleet page access (`fleet_access`): how the page answers automated requests. ok; Cloudflare or bot protection: blocked, the maintainers check the page by hand (fleet lists in `inputs/fleets/`); legacy TLS: the server only speaks old TLS; untrusted certificate: its certificate is not trusted (both fetched with a read-only fallback); timeout: no answer in time, checked by hand; robots.txt, by hand: the site's robots.txt does not allow automated requests, so no workflow fetches the page and the maintainers read it by hand (fleet lists in `inputs/fleets/`); script, in the action: the page is built by scripts, the weekly workflow reads its visible text with a headless browser; SEC filing, in the action: the fleet page is the operator's list of reports at the SEC, the weekly workflow reads the satellite table of the newest quarterly or annual report into a fleet list in `inputs/fleets/`.

## All satellites by position

| Position | Satellite | Operator | Position status | Orbit | Other names |
|---:|---|---|---|---|---|
| 180.0W | Intelsat 18 | Intelsat (part of SES since 2025) |  |  |  |
| 177.0W | Yamal 300K | Gazprom Space Systems |  |  |  |
| 176.9W | NSS-9 | SES |  | inclined orbit 1.72° (CelesTrak 2026‑12‑13) |  |
| 139.0W | SES-22 | SES |  |  |  |
| 134.9W | SES-19 | SES |  |  |  |
| 133.0W | Galaxy 33 | Intelsat (part of SES since 2025) |  |  | G-33 |
| 131.0W | SES-21 | SES |  |  |  |
| 127.0W | Galaxy 37 | Intelsat (part of SES since 2025) |  |  | G-37 |
| 125.0W | Galaxy 30 | Intelsat (part of SES since 2025) |  |  | G-30 |
| 123.0W | Galaxy 18 | Intelsat (part of SES since 2025) |  |  | G-18 |
| 121.0W | Galaxy 31 | Intelsat (part of SES since 2025) |  |  | G-31 |
| 119.0W | EchoStar 14 | EchoStar |  |  |  |
| 118.8W | EchoStar 15 | EchoStar |  |  |  |
| 118.7W | Anik F3 | Telesat |  | inclined orbit 1.66° (CelesTrak 2026‑12‑13) |  |
| 117.0W | Eutelsat 117 West B | Eutelsat |  |  |  |
| 116.8W | Eutelsat 117 West A | Eutelsat |  |  |  |
| 114.9W | Eutelsat 115 West B | Eutelsat |  |  |  |
| 111.1W | Anik F2 | Telesat |  | inclined orbit 3.74° (CelesTrak 2026‑12‑13) |  |
| 110.0W | EchoStar 11 | EchoStar |  | inclined orbit 1.46° (CelesTrak 2026‑12‑13) |  |
| 110.0W | EchoStar 25 | EchoStar |  |  |  |
| 109.9W | EchoStar 23 | EchoStar |  |  |  |
| 107.3W | Anik F1R | Telesat |  | inclined orbit 4.77° (CelesTrak 2026‑12‑13) |  |
| 107.3W | Anik G1 | Telesat |  |  |  |
| 105.0W | SES-11 | SES |  |  | EchoStar 105 |
| 103.1W | SES-18 | SES |  |  |  |
| 103.1W | SES-20 | SES |  |  |  |
| 103.0W | SES-3 | SES |  | inclined orbit 1.78° (CelesTrak 2026‑12‑13) |  |
| 101.0W | SES-1 | SES |  |  |  |
| 99.0W | Galaxy 16 | Intelsat (part of SES since 2025) |  |  | G-16 |
| 97.0W | Galaxy 19 | Intelsat (part of SES since 2025) |  |  | G-19 |
| 93.1W | Galaxy 35 | Intelsat (part of SES since 2025) |  |  | G-35 |
| 91.1W | Nimiq 6 | Telesat |  |  |  |
| 91.0W | Galaxy 32 | Intelsat (part of SES since 2025) |  |  | G-32 |
| 91.0W | Intelsat 40e | Intelsat (part of SES since 2025) |  |  |  |
| 89.0W | Galaxy 36 | Intelsat (part of SES since 2025) |  |  | G-36 |
| 87.0W | SES-2 | SES |  |  |  |
| 84.0W | Star One D1 | Star One | *uncertain*<br>added from CelesTrak (2026‑12‑13)<br>not yet compared with the operator's fleet page |  |  |
| 75.0W | Star One C3 | Star One | *uncertain*<br>added from CelesTrak (2026‑12‑13)<br>not yet compared with the operator's fleet page |  |  |
| 74.0W | Hispasat 74W-1 | Hispasat |  |  | Amazonas 4A |
| 72.7W | Nimiq 5 | Telesat |  |  |  |
| 72.0W | Hispasat 72W-1 | Hispasat |  | inclined orbit 2.27° (CelesTrak 2026‑12‑13) | Amazonas 2 |
| 70.0W | Star One C4 | Star One |  |  |  |
| 70.0W | Star One D2 | Star One |  |  |  |
| 67.1W | SES-17 | SES |  |  |  |
| 67.0W | SES-10 | SES |  |  |  |
| 65.2W | Eutelsat 65 West A | Eutelsat |  |  |  |
| 65.0W | Star One C2 | Star One |  | inclined orbit 1.69° (CelesTrak 2026‑12‑13) |  |
| 63.0W | Telstar 19 Vantage | Telesat |  |  |  |
| 61.5W | EchoStar 16 | EchoStar |  |  |  |
| 61.4W | EchoStar 18 | EchoStar |  |  |  |
| 61.0W | Amazonas 3 | Hispasat |  |  |  |
| 61.0W | Amazonas 5 | Hispasat |  |  |  |
| 61.0W | Amazonas Nexus | Hispasat |  |  |  |
| 58.0W | Intelsat 21 | Intelsat (part of SES since 2025) |  |  |  |
| 55.5W | Intelsat 34 | Intelsat (part of SES since 2025) |  |  |  |
| 53.0W | Intelsat 23 | Intelsat (part of SES since 2025) |  |  |  |
| 47.5W | SES-14 | SES |  |  |  |
| 45.0W | Intelsat 14 | Intelsat (part of SES since 2025) |  |  |  |
| 43.2W | Intelsat 32e | Intelsat (part of SES since 2025) |  |  | SKYB-1 |
| 40.5W | SES-6 | SES |  |  |  |
| 37.5W | Telstar 11N | Telesat |  |  |  |
| 36.0W | Hispasat 36W-1 | Hispasat |  |  |  |
| 34.5W | Intelsat 35e | Intelsat (part of SES since 2025) |  |  |  |
| 31.7W | Intelsat 28 | Intelsat (part of SES since 2025) |  | inclined orbit 2.26° (CelesTrak 2026‑12‑13) |  |
| 30.0W | Hispasat 30W-5 | Hispasat |  |  |  |
| 30.0W | Hispasat 30W-6 | Hispasat |  |  |  |
| 27.5W | Intelsat 901 | Intelsat (part of SES since 2025) | *uncertain*<br>not among CelesTrak's active objects, still in service according to other sources |  |  |
| 24.5W | Astra 1L | SES |  | inclined orbit 1.78° (CelesTrak 2026‑12‑13) |  |
| 22.0W | SES-4 | SES |  |  |  |
| 18.0W | Intelsat 37e | Intelsat (part of SES since 2025) |  |  |  |
| 15.0W | Telstar 12 Vantage | Telesat |  |  |  |
| 14.0W | Express AM8 | RSCC |  |  |  |
| 8.0W | Eutelsat 8 West B | Eutelsat |  |  |  |
| 7.3W | Eutelsat 7 West A | Eutelsat |  |  |  |
| 7.0W | Nilesat 201 | Nilesat |  |  |  |
| 7.0W | Nilesat 301 | Nilesat |  |  |  |
| 5.0W | Eutelsat 5 West B | Eutelsat |  |  |  |
| 3.0W | ABS-3A | ABS |  |  |  |
| 1.0W | Intelsat 10-02 | Intelsat (part of SES since 2025) |  |  | IS-1002 |
| 0.8W | Thor 5 | Space Norway (Telenor Satellite) |  |  |  |
| 0.8W | Thor 6 | Space Norway (Telenor Satellite) |  |  |  |
| 0.8W | Thor 7 | Space Norway (Telenor Satellite) |  |  |  |
| 3.1E | Eutelsat 3B | Eutelsat |  |  |  |
| 4.8E | Astra 4A | SES |  |  |  |
| 4.8E | SES-5 | SES |  |  |  |
| 7.0E | Eutelsat 7C | Eutelsat |  |  |  |
| 9.0E | Eutelsat 9B | Eutelsat |  |  |  |
| 10.0E | Eutelsat 10B | Eutelsat |  |  |  |
| 13.0E | Eutelsat Hotbird 13F | Eutelsat |  |  |  |
| 13.0E | Eutelsat Hotbird 13G | Eutelsat |  |  |  |
| 16.0E | Eutelsat 7B | Eutelsat |  |  |  |
| 17.0E | Amos 17 | Spacecom (Amos) |  |  |  |
| 19.2E | Astra 1KR | SES |  |  |  |
| 19.2E | Astra 1M | SES |  |  |  |
| 19.2E | Astra 1N | SES |  |  |  |
| 19.2E | Astra 1P | SES |  |  |  |
| 20.0E | Arabsat 5C | Arabsat |  |  |  |
| 21.5E | Eutelsat 21B | Eutelsat |  |  |  |
| 23.5E | Astra 3B | SES |  | inclined orbit 1.93° (CelesTrak 2026‑12‑13) |  |
| 23.5E | Astra 3C | SES |  |  | Astra 5B |
| 26.0E | Badr-7 | Arabsat |  |  |  |
| 26.0E | Badr-8 | Arabsat |  |  |  |
| 28.2E | Astra 2F | SES |  |  |  |
| 28.2E | Astra 2G | SES |  |  |  |
| 28.5E | Astra 2E | SES |  |  |  |
| 30.5E | Arabsat 5A | Arabsat |  |  |  |
| 30.5E | Arabsat 6A | Arabsat |  |  |  |
| 30.5E | Badr-5 | Arabsat |  |  |  |
| 31.0E | Türksat 5A | Türksat |  |  |  |
| 33.0E | Eutelsat 33F | Eutelsat |  | inclined orbit 2.12° (CelesTrak 2026‑12‑13) |  |
| 34.5E | Badr-4 | Arabsat | *uncertain*<br>on the fleet page at 26.0E, listed at 34.5E (fleet list, 2026‑12‑14) | inclined orbit 2.46° (CelesTrak 2026‑12‑13) |  |
| 36.0E | Eutelsat 36C | Eutelsat |  |  | Express AMU1 |
| 36.0E | Eutelsat 36D | Eutelsat |  |  |  |
| 36.0E | Express AMU1 | RSCC |  |  |  |
| 39.0E | Hellas Sat 3 | Hellas Sat |  |  |  |
| 39.0E | Hellas Sat 4 | Hellas Sat |  |  |  |
| 40.0E | Express AM7 | RSCC |  |  |  |
| 42.0E | Türksat 3A | Türksat |  |  |  |
| 42.0E | Türksat 4A | Türksat |  |  |  |
| 42.0E | Türksat 5B | Türksat |  |  |  |
| 42.0E | Türksat 6A | Türksat |  |  |  |
| 47.5E | Al Yah 2 | Yahsat |  |  | Yahsat 1B |
| 49.0E | Yamal 601 | Gazprom Space Systems |  |  |  |
| 50.0E | Türksat 4B | Türksat |  |  |  |
| 50.5E | Eutelsat 36B | Eutelsat | *uncertain*<br>added from CelesTrak (2026‑12‑13)<br>not on the operator's fleet page (2026‑12‑13) |  |  |
| 52.5E | Al Yah 1 | Yahsat |  |  | Yahsat 1A |
| 53.0E | Eutelsat 53A | Eutelsat |  |  |  |
| 55.0E | Yamal 402 | Gazprom Space Systems |  | inclined orbit 1.72° (CelesTrak 2026‑12‑13) |  |
| 56.0E | Express AT2 | RSCC |  |  |  |
| 57.0E | NSS-12 | SES |  |  |  |
| 62.0E | Intelsat 39 | Intelsat (part of SES since 2025) |  |  |  |
| 65.0E | Amos 4 | Spacecom (Amos) |  |  |  |
| 66.0E | Intelsat 17 | Intelsat (part of SES since 2025) |  |  |  |
| 68.5E | Intelsat 20 | Intelsat (part of SES since 2025) |  |  |  |
| 68.5E | Intelsat 36 | Intelsat (part of SES since 2025) | *uncertain*<br>on the fleet page (2026‑12‑17)<br>possibly out of service: not in place at CelesTrak, drifting or in an eccentric orbit (INTELSAT 36 (IS-36), elements 2026‑12‑17) |  |  |
| 70.5E | Eutelsat 70B | Eutelsat |  |  |  |
| 72.1E | Intelsat 22 | Intelsat (part of SES since 2025) |  |  |  |
| 75.0E | ABS-2 | ABS |  |  |  |
| 75.0E | ABS-2A | ABS |  |  |  |
| 78.0E | Amos 3 | Spacecom (Amos) |  |  |  |
| 78.5E | Thaicom 6 | Thaicom (Gulf Space Technology since 2026) |  |  |  |
| 78.5E | Thaicom 8 | Thaicom (Gulf Space Technology since 2026) |  |  |  |
| 80.0E | Express 80 | RSCC |  |  |  |
| 90.0E | Yamal 401 | Gazprom Space Systems |  |  |  |
| 91.5E | Measat 3b | Measat |  |  |  |
| 91.5E | Measat 3d | Measat |  |  |  |
| 95.0E | SES-12 | SES |  |  |  |
| 95.0E | SES-8 | SES |  |  |  |
| 96.5E | Express 103 | RSCC |  |  |  |
| 100.5E | AsiaSat 5 | AsiaSat |  |  |  |
| 103.0E | Express AMU3 | RSCC |  |  |  |
| 105.5E | AsiaSat 7 | AsiaSat |  |  |  |
| 105.5E | AsiaSat 8 | AsiaSat |  |  |  |
| 108.2E | SES-9 | SES |  |  |  |
| 108.3E | SES-7 | SES |  |  | ProtoStar 2 |
| 120.0E | AsiaSat 6 | AsiaSat |  |  |  |
| 122.0E | AsiaSat 9 | AsiaSat |  |  |  |
| 138.0E | Telstar 18 Vantage | Telesat |  |  |  |
| 140.0E | Express AM5 | RSCC |  |  |  |
| 145.0E | Express AMU7 | RSCC |  |  |  |
| 159.0E | ABS-6 | ABS |  |  |  |
| 160.0E | Measat 3a | Measat |  |  |  |
| 166.0E | Intelsat 19 | Intelsat (part of SES since 2025) |  |  |  |
| 169.0E | Horizons 3e | Intelsat (part of SES since 2025) |  |  | H-3E |
| 172.0E | Eutelsat 172B | Eutelsat |  |  |  |
| 174.0E | Eutelsat 174A | Eutelsat |  | inclined orbit 4.67° (CelesTrak 2026‑12‑13) |  |

Position status: empty = confirmed; *uncertain* with the reason (`uncertain_reason`). Orbit: "inclined orbit 2.46°" when the inclination is above 1 degree (`inclination`, with the date of the CelesTrak elements); information only, no reason for *uncertain*: the longitude holds, and operators often let a satellite swing north-south on purpose (inclined-orbit operation) to save fuel.

## ABS

- Country: not set
- Fleet page: https://www.absatellite.com/ (access: ok)
- Checked: 2026-12-13 (fleet page and CelesTrak GP data of the active geosynchronous objects, 2026-12-13 (sub-satellite longitude))
- Names at CelesTrak start with: ABS-

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 3.0W | ABS-3A |  |  |  |
| 75.0E | ABS-2 |  |  |  |
| 75.0E | ABS-2A |  |  |  |
| 159.0E | ABS-6 |  |  |  |

## Arabsat

- Country: SA
- Fleet page: https://www.arabsat.com/the-fleet/ (access: Cloudflare, by hand)
- Checked: 2026-12-13 (fleet page refuses automated requests (403); Wikipedia "Arabsat" (fleet of January 2023) and CelesTrak GP data of the active geosynchronous objects, 2026-12-13 (sub-satellite longitude))
- Names at CelesTrak start with: ARABSAT, BADR

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 20.0E | Arabsat 5C |  |  |  |
| 26.0E | Badr-7 |  |  |  |
| 26.0E | Badr-8 |  |  |  |
| 30.5E | Arabsat 5A |  |  |  |
| 30.5E | Arabsat 6A |  |  |  |
| 30.5E | Badr-5 |  |  |  |
| 34.5E | Badr-4 | *uncertain*<br>on the fleet page at 26.0E, listed at 34.5E (fleet list, 2026‑12‑14) | inclined orbit 2.46° (CelesTrak 2026‑12‑13) |  |

## AsiaSat

- Country: HK
- Fleet page: https://www.asiasat.com/ (access: ok)
- Checked: 2026-12-13 (fleet page and CelesTrak GP data of the active geosynchronous objects, 2026-12-13 (sub-satellite longitude))
- Names at CelesTrak start with: ASIASAT

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 100.5E | AsiaSat 5 |  |  |  |
| 105.5E | AsiaSat 7 |  |  |  |
| 105.5E | AsiaSat 8 |  |  |  |
| 120.0E | AsiaSat 6 |  |  |  |
| 122.0E | AsiaSat 9 |  |  |  |

## EchoStar

- Country: US
- Fleet page: https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0001415404&type=10-Q&dateb=&owner=include&count=40 (access: SEC filing, in the action)
- Checked: 2026-12-13 (Form 10-Q of EchoStar Corporation at the SEC for the quarter ended 2026-09-30 (satellite table of the Pay-TV segment, inputs/fleets/echostar.json); CelesTrak GP data of the active geosynchronous objects, 2026-12-13 (sub-satellite longitude))
- Names at CelesTrak start with: ECHOSTAR

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 119.0W | EchoStar 14 |  |  |  |
| 118.8W | EchoStar 15 |  |  |  |
| 110.0W | EchoStar 11 |  | inclined orbit 1.46° (CelesTrak 2026‑12‑13) |  |
| 110.0W | EchoStar 25 |  |  |  |
| 109.9W | EchoStar 23 |  |  |  |
| 61.5W | EchoStar 16 |  |  |  |
| 61.4W | EchoStar 18 |  |  |  |

## Eutelsat

- Country: FR
- Fleet page: https://www.eutelsat.com/en/satellites.html (access: ok)
- Checked: 2026-12-13 (fleet page shows no positions (coverage map only); CelesTrak GP data of the active geosynchronous objects, 2026-12-13 (sub-satellite longitude))
- Names at CelesTrak start with: EUTELSAT

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 117.0W | Eutelsat 117 West B |  |  |  |
| 116.8W | Eutelsat 117 West A |  |  |  |
| 114.9W | Eutelsat 115 West B |  |  |  |
| 65.2W | Eutelsat 65 West A |  |  |  |
| 8.0W | Eutelsat 8 West B |  |  |  |
| 7.3W | Eutelsat 7 West A |  |  |  |
| 5.0W | Eutelsat 5 West B |  |  |  |
| 3.1E | Eutelsat 3B |  |  |  |
| 7.0E | Eutelsat 7C |  |  |  |
| 9.0E | Eutelsat 9B |  |  |  |
| 10.0E | Eutelsat 10B |  |  |  |
| 13.0E | Eutelsat Hotbird 13F |  |  |  |
| 13.0E | Eutelsat Hotbird 13G |  |  |  |
| 16.0E | Eutelsat 7B |  |  |  |
| 21.5E | Eutelsat 21B |  |  |  |
| 33.0E | Eutelsat 33F |  | inclined orbit 2.12° (CelesTrak 2026‑12‑13) |  |
| 36.0E | Eutelsat 36C |  |  | Express AMU1 |
| 36.0E | Eutelsat 36D |  |  |  |
| 50.5E | Eutelsat 36B | *uncertain*<br>added from CelesTrak (2026‑12‑13)<br>not on the operator's fleet page (2026‑12‑13) |  |  |
| 53.0E | Eutelsat 53A |  |  |  |
| 70.5E | Eutelsat 70B |  |  |  |
| 172.0E | Eutelsat 172B |  |  |  |
| 174.0E | Eutelsat 174A |  | inclined orbit 4.67° (CelesTrak 2026‑12‑13) |  |

## Gazprom Space Systems

- Country: RU
- Fleet page: https://www.gazprom-spacesystems.ru/en/infrastructure/ (access: ok)
- Checked: 2026-12-13 (fleet page shows no positions; CelesTrak GP data of the active geosynchronous objects, 2026-12-13 (sub-satellite longitude))
- Names at CelesTrak start with: YAMAL

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 177.0W | Yamal 300K |  |  |  |
| 49.0E | Yamal 601 |  |  |  |
| 55.0E | Yamal 402 |  | inclined orbit 1.72° (CelesTrak 2026‑12‑13) |  |
| 90.0E | Yamal 401 |  |  |  |

## Hellas Sat

- Country: not set
- Fleet page: https://www.hellas-sat.net/ (access: ok)
- Checked: 2026-12-13 (fleet page (Hellas Sat 3 and 4 at 39 degrees East) and CelesTrak GP data of the active geosynchronous objects, 2026-12-13 (sub-satellite longitude))
- Names at CelesTrak start with: HELLAS

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 39.0E | Hellas Sat 3 |  |  |  |
| 39.0E | Hellas Sat 4 |  |  |  |

## Hispasat

- Country: ES
- Fleet page: https://www.hispasat.com/en/satellite-fleet (access: ok)
- Checked: 2026-12-13 (fleet page)
- Names at CelesTrak start with: HISPASAT, AMAZONAS

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 74.0W | Hispasat 74W-1 |  |  | Amazonas 4A |
| 72.0W | Hispasat 72W-1 |  | inclined orbit 2.27° (CelesTrak 2026‑12‑13) | Amazonas 2 |
| 61.0W | Amazonas 3 |  |  |  |
| 61.0W | Amazonas 5 |  |  |  |
| 61.0W | Amazonas Nexus |  |  |  |
| 36.0W | Hispasat 36W-1 |  |  |  |
| 30.0W | Hispasat 30W-5 |  |  |  |
| 30.0W | Hispasat 30W-6 |  |  |  |

## Intelsat (part of SES since 2025)

- Country: not set
- Fleet page: https://my.intelsat.com/ephemeris/public (access: ok)
- Checked: 2026-12-13 (intelsat.com redirects to SES without a fleet list; Wikipedia "List of Intelsat satellites" and CelesTrak GP data of the active geosynchronous objects, 2026-12-13 (sub-satellite longitude))
- Names at CelesTrak start with: INTELSAT, IS-, GALAXY, HORIZONS

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 180.0W | Intelsat 18 |  |  |  |
| 133.0W | Galaxy 33 |  |  | G-33 |
| 127.0W | Galaxy 37 |  |  | G-37 |
| 125.0W | Galaxy 30 |  |  | G-30 |
| 123.0W | Galaxy 18 |  |  | G-18 |
| 121.0W | Galaxy 31 |  |  | G-31 |
| 99.0W | Galaxy 16 |  |  | G-16 |
| 97.0W | Galaxy 19 |  |  | G-19 |
| 93.1W | Galaxy 35 |  |  | G-35 |
| 91.0W | Galaxy 32 |  |  | G-32 |
| 91.0W | Intelsat 40e |  |  |  |
| 89.0W | Galaxy 36 |  |  | G-36 |
| 58.0W | Intelsat 21 |  |  |  |
| 55.5W | Intelsat 34 |  |  |  |
| 53.0W | Intelsat 23 |  |  |  |
| 45.0W | Intelsat 14 |  |  |  |
| 43.2W | Intelsat 32e |  |  | SKYB-1 |
| 34.5W | Intelsat 35e |  |  |  |
| 31.7W | Intelsat 28 |  | inclined orbit 2.26° (CelesTrak 2026‑12‑13) |  |
| 27.5W | Intelsat 901 | *uncertain*<br>not among CelesTrak's active objects, still in service according to other sources |  |  |
| 18.0W | Intelsat 37e |  |  |  |
| 1.0W | Intelsat 10-02 |  |  | IS-1002 |
| 62.0E | Intelsat 39 |  |  |  |
| 66.0E | Intelsat 17 |  |  |  |
| 68.5E | Intelsat 20 |  |  |  |
| 68.5E | Intelsat 36 | *uncertain*<br>on the fleet page (2026‑12‑17)<br>possibly out of service: not in place at CelesTrak, drifting or in an eccentric orbit (INTELSAT 36 (IS-36), elements 2026‑12‑17) |  |  |
| 72.1E | Intelsat 22 |  |  |  |
| 166.0E | Intelsat 19 |  |  |  |
| 169.0E | Horizons 3e |  |  | H-3E |

## Measat

- Country: MY
- Fleet page: https://www.measat.com/our-coverage/measat-fleet/ (access: robots.txt, by hand)
- Checked: 2026-12-13 (fleet page shows no positions; CelesTrak GP data of the active geosynchronous objects, 2026-12-13 (sub-satellite longitude))
- Names at CelesTrak start with: MEASAT

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 91.5E | Measat 3b |  |  |  |
| 91.5E | Measat 3d |  |  |  |
| 160.0E | Measat 3a |  |  |  |

## Nilesat

- Country: EG
- Fleet page: https://nilesat.org/ (access: ok)
- Checked: 2026-12-13 (fleet page (nilesat.org) names Nilesat 201 and 301 without positions; CelesTrak GP data of the active geosynchronous objects, 2026-12-13 (sub-satellite longitude))
- Names at CelesTrak start with: NILESAT

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 7.0W | Nilesat 201 |  |  |  |
| 7.0W | Nilesat 301 |  |  |  |

## RSCC

- Country: RU
- Fleet page: https://eng.rscc.ru/ (access: untrusted certificate)
- Checked: 2026-12-13 (fleet page has a certificate problem; CelesTrak GP data of the active geosynchronous objects, 2026-12-13 (sub-satellite longitude))
- Names at CelesTrak start with: EXPRESS

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 14.0W | Express AM8 |  |  |  |
| 36.0E | Express AMU1 |  |  |  |
| 40.0E | Express AM7 |  |  |  |
| 56.0E | Express AT2 |  |  |  |
| 80.0E | Express 80 |  |  |  |
| 96.5E | Express 103 |  |  |  |
| 103.0E | Express AMU3 |  |  |  |
| 140.0E | Express AM5 |  |  |  |
| 145.0E | Express AMU7 |  |  |  |

## SES

- Country: LU
- Fleet page: https://www.ses.com/network-and-technology/technical-data-and-tools/satellite-orbital-data (access: ok)
- Checked: 2026-12-13 (fleet page shows no positions (script-driven); Wikipedia "List of SES satellites" and CelesTrak GP data of the active geosynchronous objects, 2026-12-13 (sub-satellite longitude))
- Names at CelesTrak start with: ASTRA, SES-, NSS-

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 176.9W | NSS-9 |  | inclined orbit 1.72° (CelesTrak 2026‑12‑13) |  |
| 139.0W | SES-22 |  |  |  |
| 134.9W | SES-19 |  |  |  |
| 131.0W | SES-21 |  |  |  |
| 105.0W | SES-11 |  |  | EchoStar 105 |
| 103.1W | SES-18 |  |  |  |
| 103.1W | SES-20 |  |  |  |
| 103.0W | SES-3 |  | inclined orbit 1.78° (CelesTrak 2026‑12‑13) |  |
| 101.0W | SES-1 |  |  |  |
| 87.0W | SES-2 |  |  |  |
| 67.1W | SES-17 |  |  |  |
| 67.0W | SES-10 |  |  |  |
| 47.5W | SES-14 |  |  |  |
| 40.5W | SES-6 |  |  |  |
| 24.5W | Astra 1L |  | inclined orbit 1.78° (CelesTrak 2026‑12‑13) |  |
| 22.0W | SES-4 |  |  |  |
| 4.8E | Astra 4A |  |  |  |
| 4.8E | SES-5 |  |  |  |
| 19.2E | Astra 1KR |  |  |  |
| 19.2E | Astra 1M |  |  |  |
| 19.2E | Astra 1N |  |  |  |
| 19.2E | Astra 1P |  |  |  |
| 23.5E | Astra 3B |  | inclined orbit 1.93° (CelesTrak 2026‑12‑13) |  |
| 23.5E | Astra 3C |  |  | Astra 5B |
| 28.2E | Astra 2F |  |  |  |
| 28.2E | Astra 2G |  |  |  |
| 28.5E | Astra 2E |  |  |  |
| 57.0E | NSS-12 |  |  |  |
| 95.0E | SES-12 |  |  |  |
| 95.0E | SES-8 |  |  |  |
| 108.2E | SES-9 |  |  |  |
| 108.3E | SES-7 |  |  | ProtoStar 2 |

## Space Norway (Telenor Satellite)

- Country: NO
- Fleet page: https://spacenorway.com/ (access: ok)
- Checked: 2026-12-13 (fleet page names THOR 5, 6 and 7 without positions; CelesTrak GP data of the active geosynchronous objects, 2026-12-13 (sub-satellite longitude))
- Names at CelesTrak start with: THOR

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 0.8W | Thor 5 |  |  |  |
| 0.8W | Thor 6 |  |  |  |
| 0.8W | Thor 7 |  |  |  |

## Spacecom (Amos)

- Country: IL
- Fleet page: https://amos-spacecom.com/ (access: Cloudflare, by hand)
- Checked: 2026-12-13 (fleet page refuses automated requests (403); AsiaSat fleet page (AsiaSat 8, formerly leased as Amos 7, back at 105.5 East) and CelesTrak GP data of the active geosynchronous objects, 2026-12-13 (sub-satellite longitude))
- Names at CelesTrak start with: AMOS

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 17.0E | Amos 17 |  |  |  |
| 65.0E | Amos 4 |  |  |  |
| 78.0E | Amos 3 |  |  |  |

## Star One

- Country: BR
- Fleet page: https://www.starone.com.br/ (access: legacy TLS)
- Checked: 2026-12-13 (fleet page has a certificate problem; CelesTrak GP data of the active geosynchronous objects, 2026-12-13 (sub-satellite longitude))
- Names at CelesTrak start with: STAR ONE

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 84.0W | Star One D1 | *uncertain*<br>added from CelesTrak (2026‑12‑13)<br>not yet compared with the operator's fleet page |  |  |
| 75.0W | Star One C3 | *uncertain*<br>added from CelesTrak (2026‑12‑13)<br>not yet compared with the operator's fleet page |  |  |
| 70.0W | Star One C4 |  |  |  |
| 70.0W | Star One D2 |  |  |  |
| 65.0W | Star One C2 |  | inclined orbit 1.69° (CelesTrak 2026‑12‑13) |  |

## Telesat

- Country: CA
- Fleet page: https://www.telesat.com/geo-satellites/ (access: ok)
- Checked: 2026-12-13 (fleet page (GEO satellites table) and CelesTrak GP data of the active geosynchronous objects, 2026-12-13 (sub-satellite longitude))
- Names at CelesTrak start with: ANIK, NIMIQ, TELSTAR

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 118.7W | Anik F3 |  | inclined orbit 1.66° (CelesTrak 2026‑12‑13) |  |
| 111.1W | Anik F2 |  | inclined orbit 3.74° (CelesTrak 2026‑12‑13) |  |
| 107.3W | Anik F1R |  | inclined orbit 4.77° (CelesTrak 2026‑12‑13) |  |
| 107.3W | Anik G1 |  |  |  |
| 91.1W | Nimiq 6 |  |  |  |
| 72.7W | Nimiq 5 |  |  |  |
| 63.0W | Telstar 19 Vantage |  |  |  |
| 37.5W | Telstar 11N |  |  |  |
| 15.0W | Telstar 12 Vantage |  |  |  |
| 138.0E | Telstar 18 Vantage |  |  |  |

## Thaicom (Gulf Space Technology since 2026)

- Country: TH
- Fleet page: https://www.gulfspacetech.com/satellites/satellites (access: ok)
- Checked: 2026-12-13 (the fleet page of Gulf Space Technology (formerly Thaicom, renamed in 2026) names the satellites but shows no positions; CelesTrak GP data of the active geosynchronous objects, 2026-12-13 (sub-satellite longitude))
- Names at CelesTrak start with: THAICOM

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 78.5E | Thaicom 6 |  |  |  |
| 78.5E | Thaicom 8 |  |  |  |

## Türksat

- Country: TR
- Fleet page: https://www.turksat.com.tr/en/satellite/satellite-fleet (access: ok)
- Checked: 2026-12-13 (fleet page)
- Names at CelesTrak start with: TURKSAT

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 31.0E | Türksat 5A |  |  |  |
| 42.0E | Türksat 3A |  |  |  |
| 42.0E | Türksat 4A |  |  |  |
| 42.0E | Türksat 5B |  |  |  |
| 42.0E | Türksat 6A |  |  |  |
| 50.0E | Türksat 4B |  |  |  |

## Yahsat

- Country: AE
- Fleet page: https://www.yahsat.com/ (access: timeout, by hand)
- Checked: 2026-12-13 (fleet page times out; Wikipedia "Yahsat" and CelesTrak GP data of the active geosynchronous objects, 2026-12-13 (sub-satellite longitude))
- Names at CelesTrak start with: AL YAH, YAHSAT

| Position | Satellite | Position status | Orbit | Other names |
|---:|---|---|---|---|
| 47.5E | Al Yah 2 |  |  | Yahsat 1B |
| 52.5E | Al Yah 1 |  |  | Yahsat 1A |
