# Cable and terrestrial: feeds

Every feed of an official source: what a list of it is, and whether it is complete. The source, its terms and attribution are in the
generated tables for [cable](attribution-cable.md), [terrestrial](attribution-terrestrial.md) and [ATSC](attribution-atsc.md). What is
special about a source is in the notes: [cable](cables-notes.md), [terrestrial](terrestrial-notes.md),
[by hand](cables-terrestrial-by-hand.md), [outside Europe](cables-terrestrial-overseas.md) and [ATSC](atsc-notes.md).

For the state of today:

- The numbers of lines and networks: `reports/sources.md` of the results branch.
- **Which countries are complete?** The column "Status" in
  [`reports/completeness.md`](https://github.com/kevinrossnl/dvb-tuning/blob/results/reports/completeness.md).
- **Which lists did the last run use as complete?** The table "Terrestrial: complete official lists" in
  [`reports/terrestrial.md`](https://github.com/kevinrossnl/dvb-tuning/blob/results/reports/terrestrial.md), with the lines each one takes away.

The code decides what is complete, with `complete=True` in the module; a test keeps these tables equal to it. What that means:
[Complete lists](cables-terrestrial-official.md#complete-lists).

The first two letters of a feed are the country. The files are `cables/<feed>.json`, `terrestrial/<feed>.json` and `atsc/<feed>.json`.

## Cable

One list per provider, unless the second column says something else. No cable feed is complete.

| Feed | What it has | Why it is not complete |
|---|---|---|
| `at-kufnet`, `be-telenet`, `be-telenetcompact`, `be-voo`, `bg-vivacomcable`, `ch-breitband`, `dk-aura`, `dk-glenten`, `dk-jordrup`, `hu-one`, `hu-tarr`, `lt-balticum`, `lt-balticumregion`, `mc-monacotelecom`, `nl-harderwijk`, `nl-kabelnoord`, `nl-skp`, `nl-skv`, `nl-trined`, `nl-ziggo`, `pl-toya`, `ro-digi`, `se-koping`, `si-telemach` | one start frequency | the values for a network scan, not a list |
| `at-magenta` | one start frequency per Magenta region | as the row above it |
| `ch-leucom` | one start frequency for each of two networks | the same |
| `nl-delta` | one start frequency for each of 21 networks | the same |
| `nl-ziggoinuse` | the 27 frequencies in use in July 2025 | a post on a forum, not confirmed by Ziggo |
| `at-kufnet`, `be-telenet`, `be-telenetcompact`, `be-voo`, `bg-vivacomcable`, `ch-breitband`, `dk-aura`, `dk-glenten`, `dk-jordrup`, `hu-one`, `hu-tarr`, `lt-balticum`, `lt-balticumregion`, `mc-monacotelecom`, `nl-ziggo`, `pl-intelly`, `pl-koba`, `pl-petrus`, `pl-promax`, `pl-rtk`, `pl-telpol`, `pl-toya`, `ro-digi`, `se-koping`, `si-telemach` | one start frequency | the values for a network scan, not a list |
| `at-magenta` | one start frequency per Magenta region | as the row above it |
| `ch-leucom` | one start frequency for each of two networks | the same |
| `pl-play` | one start frequency per voivodeship, 14 of the 16 | the same; the symbol rate is from another document of Play |
| `at-ainet` | every frequency, also of radio and Sky | first a sample of the lines that would leave |
| `at-hiway` | the frequencies of the listed programmes | only Kapfenberg and Frohnleiten, not Fölz and Vordernberg |
| `at-kabelplus` | the television transponders | none with radio only; the open lists have more lines |
| `at-karrernet` | the frequencies of the listed programmes | first a sample of the lines that would leave: the open lists have other frequencies and modulations |
| `at-rkm`, `de-dachau` | the frequencies of the listed programmes | the frequencies with only programmes of Sky are not in it |
| `at-salzburgag` | the frequencies of the listed programmes | only for Tennengau and the city of Salzburg |
| `ax-alcom`, `de-barmstedt`, `de-engen`, `de-oschatz`, `fi-mpy`, `pl-grodzisk`, `pl-stella`, `pl-zwmedia` | every frequency | not in the open lists, so there is nothing to remove |
| `de-dittersdorf` | every digital channel in use | the same; kept by hand |
| `de-wilhelmtel` | every frequency | the open lists have it as WTNET, on another raster |
| `de-mdcc` | every television frequency, one list per channel raster (new and old) | not in the open lists; radio has a list of its own, which is not read |
| `de-rkom` | every channel in use, one list for each of three areas | not in the open lists |
| `de-burgstaedt` | every channel with programmes, only of Lunzenau | not in the open lists; Burgstädt has a list of its own |
| `de-herzo`, `de-hohenmoelsen`, `de-servicekabel` | every frequency in use | not in the open lists |
| `de-satkabel` | every channel with programmes, one list for each of seven places | not in the open lists |
| `ch-quickline` | every frequency, one list for each of 22 partner networks | the open lists have three of them: first a sample of the lines that would leave |
| `de-netcologne` | every frequency | the symbol rate is from oe-alliance |
| `de-komro` | the frequencies of the listed programmes | the open lists have an older raster; candidate |
| `de-telekom` | every frequency, one list for each of five regions | the symbol rate of four regions is from the list of the fifth |
| `de-vodafone` | every television channel after the change of 2025/2026 | a page of volunteers, and the symbol rate is from another page of theirs |
| `de-pyur`, `ee-elisa`, `li-dorfnetz` | every frequency (PŸUR: of its backbone network) | candidate, without effect: the open lists have no other line |
| `de-rftkabel`, `fi-elisa`, `fi-telia` | every frequency | candidate: first a sample of the lines that would leave |
| `mk-telekabel` | every frequency, one list per town | candidate, as the row above it |
| `fi-lounea` | every frequency, one list per Lounea area | its areas are no networks of the open lists |
| `fi-kaisanet` | the frequencies with a known symbol rate | the symbol rate is not confirmed by Kaisanet, so the ones above 458 MHz are missing |
| `md-idc` | every row of the table | a document of 2015 |
| `tr-turksat` | every frequency, one list for the whole country | the symbol rate is not confirmed by Türksat |
| `ua-maxnet` | the frequencies for manual tuning | not in the open lists |

## Terrestrial

In the output most sites are joined into a list of the country and lists per area:
[Regions per country](../how-it-works/cables-terrestrial-regions.md#regions-per-country). "A plan" says what is assigned or planned; a
channel in it need not be on air.

| Feed | A network is | Complete | What it covers, and why it is complete or not |
|---|---|---|---|
| `at-rtr` | site | no | every digital television licence; its sites are no regions of the open lists, so no effect |
| `au-acma` | area served | no | every licensed transmitter; not compared with the open lists yet |
| `ax-artv` | country | no | the two multiplexes on the page of the broadcaster; kept by hand |
| `be-rtbf` | country | no | the one channel of RTBF; kept by hand, one official page, as of 2023 |
| `bg-vivacom` | single-frequency zone | no | one channel per zone and a second one in Sofia; kept by hand, a guide of January 2021 |
| `by-beltelecom` | site | no | every multiplex in the table of Beltelecom; kept by hand, the table has no date |
| `ch-bakom` | site | no | every transmitter of digital television; the open lists have only channels of before 2019 |
| `co-ane` | municipality | no | the assigned channels; a plan |
| `cy-cybc` | country | no | the public broadcaster only |
| `cy-dvbt2` | country and Famagusta | no | the private platform and a scan list; kept by hand |
| `cz-ctu` | site | no | one licence per row: two thirds of the sites have a single channel, and large sites miss multiplexes the open lists have |
| `de-dvbt2hd` | site | no | ARD, ZDF and freenet TV; no local stations |
| `dk-digst` | site | no | DR and the four commercial multiplexes, from annexes of licences of 2020; first a comparison with a receiver |
| `ee-levira` | site | no | every Digilevi multiplex. MUX4 stopped for the time being: its lines stay until it is back in the list or ended for good |
| `es-mtdfp` | province | no | the national multiplexes only |
| `es-mtdfpregional` | province | no | the regional multiplexes only |
| `fi-traficom` | station (municipality and name) | no | every licensed station; first a sample of the lines that would leave. A third of the stations are small relays with one channel |
| `fr-arcom` | group of neighbouring sites | no | seven networks at 135 sites; a plan of 2024. R9 is off air at a part of them |
| `fr-jorf` | site in the overseas territories, each with its own country code | no | OM1, ROMU and a local network; a plan (assignments) |
| `gb-ofcom` | site | **yes** | every site, with the national, commercial and local multiplexes |
| `ge-comcom` | broadcasting zone | no | the three commercial multiplexes and a scan list; a plan (licences) |
| `gi-freeview` | country | no | one channel, from an announcement of 2020; kept by hand |
| `gr-ert` | site | no | the two multiplexes of ERT, not those of Digea; its sites go into a list per prefecture |
| `gr-fek` | allotment area | no | the frequency map of 2020, with ERT and Digea; a plan |
| `hr-hakom` | digital region | no | M1, M2 and two local networks, no pay multiplexes; a plan of 2019, compared every month with the overview of the network operator |
| `hu-nmhh` | site | **yes** | the national and local networks. What it removes is above 694 MHz, from before that band was cleared |
| `id-komdigi` | service area | no | the master plan of 2019; a plan |
| `ie-2rn` | site | **yes** | MUX 1 and MUX 2 at each of the 66 sites |
| `ir-ostaniha` | town | no | the list of volunteers of November and December 2026, not confirmed by IRIB; not every town of the country |
| `is-fjarskiptastofa` | region | no | every UHF transmitter; the open lists have other regions, so no effect |
| `it-agcom` | group of provinces | no | the national networks and the local ones of the first level, the second level in three areas; a plan |
| `ls-lca` | site on air | no | one broadcaster in July 2022, and a scan list; kept by hand |
| `lt-rrt` | site | no | every network on the page of the regulator; the open lists have no sites, so no effect |
| `lu-ilr` | country | no | the one transmitter in the list of ILR; kept by hand |
| `lv-lvrtc` | station | no | the six networks of LVRTC; first a sample of the lines that would leave. Other regions of the open lists combine several stations |
| `ma-haca` | site | no | the three multiplexes; a plan (assigned frequencies) |
| `mt-mca` | country | no | the one free multiplex, from a decision of the regulator of March 2023; kept by hand |
| `na-cran` | site | no | the channelling plan of 2025; a plan |
| `nl-rdi` | town | **yes** | every DVB-T2 multiplex at every site, 5 or 6 channels each |
| `no-ntv` | transmitter or gap filler | no | the coverage map: four channels at a transmitter, one at a gap filler |
| `nz-rsm` | region of the open lists | **yes** | every licence of channels 25 to 39. What it removes has no licence at any site of the region, mostly the channel of the Crown |
| `pl-uke` | town | **yes** | every licence in force, national and local. Its local stations have one channel (`local_sites`) |
| `pt-meo` | country | no | the one national multiplex; the data are of 2022 |
| `ro-radiocom` | site | no | the national multiplex MUX 1 only, an edition of January 2021 |
| `rs-ratel` | allotment area | no | the six national multiplexes; a plan of 2024 |
| `ru-rtrs` | site | no | the two national multiplexes, not those of other operators |
| `se-teracom` | site | **yes** | the one multiplex at every site ([declared](cables-terrestrial-official.md#when-one-channel-per-site-is-right)). What it removes ended in January 2026 |
| `si-rtvslo` | programme area | no | multiplex A; kept by hand, no local multiplexes |
| `sk-teleoff` | town | no | the national multiplexes at every site, and local ones; first a sample of the lines that would leave |
| `th-nbtc` | main station with its relays | no | five of the six multiplexes; never read yet, it waits for its key |
| `tn-ont` | governorate | no | the stations on the search page; no delivery yet |
| `tw-moda` | country | no | the six channels of the frequency supply plan; a plan, kept by hand |
| `uz-uzdtv` | region of the table | no | the social and two commercial packages; a list without a date, and one region is missing |
| `vn-mst` | zone | no | the national channels and those of the zone, and a scan list; a plan of 2026 |
| `xk-ratel` | country | no | seven channels from three rows; a plan of 2024 that nothing else confirms |
| `za-icasa` | province | no | multiplexes 1 and 2, and a scan list; a plan of 2020 |
| `zw-baz` | site | no | the public and the private channel, and a scan list; a plan of 2025 |

Regions of the open lists that a complete list does not know stay as they are. That is also so when only the
name differs: "Alphen a/d Rijn" of RDI and "AlphenAanDeRijn" of dtv-scan-tables, for example.

## ATSC

No ATSC feed is complete: the open lists have no lists per state or province, so there is nothing to remove.

| Feed | A list is | What it has |
|---|---|---|
| `ca-ised` | province or territory | every digital station in operation |
| `mx-ine` | state | every digital station of the catalogue that is received there |
| `us-fcc` | state or territory | the full-power and Class A stations |
| `us-fcctvq` | state or territory | every licensed station. Its mark for ATSC 3.0 takes a channel out of a list ([atsc.md](../how-it-works/atsc.md#the-lists-per-state)) |

## Feeds of the maintainers

GitHub Actions can not read these sources, or a person has to enter them. Their module has `maintainers=True` and the workflow never asks
their host. The maintainers deliver the feed in `inputs/feeds/`, one commit per feed (`feeds: <name>: <date>`). From there everything is the
same as for the other feeds.

| How often | Feeds | Why not the workflow |
|---|---|---|
| monthly | `cz-ctu`, `gb-ofcom`, `mx-ine`, `ru-rtrs` | HTTP 403 for GitHub Actions |
| monthly | `fi-mpy` | the site shows a bot check |
| monthly | `au-acma`, `md-idc` | the site breaks off the connection |
| monthly | `tn-ont` | robots.txt itself answers with HTTP 403 |
| monthly | `nl-ziggo` | robots.txt disallows automated requests |
| monthly | `ch-bakom`, `de-oschatz`, `de-rkom`, `de-vodafone`, `fi-kaisanet` | every edition has another address |
| monthly | `at-karrernet` | robots.txt answers with an error page |
| monthly | `be-telenetcompact`, `ch-leucom`, `cy-cybc`, `de-barmstedt`, `de-komro`, `hu-one`, `no-ntv`, `ro-digi`, `si-telemach` | a page, a map or a document that the maintainers read |
| monthly, a comparison with the overview of OIV | `hr-hakom` | no list a program may read |
| by hand | `us-fcctvq` | HTTP 403 for automated requests, also for robots.txt |
| when the page has a new document | `id-komdigi`, `vn-mst` | HTTP 403 for a program |
| when a new plan or edition comes | `zw-baz` | the site shows a bot check |
| when a new plan, guide, licence or edition comes | `bg-vivacom`, `co-ane`, `de-dittersdorf`, `fr-arcom`, `ge-comcom`, `gr-fek`, `it-agcom`, `na-cran`, `rs-ratel`, `tw-moda`, `xk-ratel`, `za-icasa` | tables in documents, entered by hand |
| by hand | `ax-artv`, `be-rtbf`, `by-beltelecom`, `cy-dvbt2`, `gi-freeview`, `ls-lca`, `lu-ilr`, `si-rtvslo` | a few channels, or no list a program can read, entered by hand |
| by hand | `nl-ziggoinuse` | a post on a forum, in `curated/cables/nl-ziggo-in-use.json` |
| by hand | `at-kufnet`, `bg-vivacomcable`, `ch-breitband`, `dk-aura`, `dk-glenten`, `dk-jordrup`, `lt-balticum`, `lt-balticumregion`, `mc-monacotelecom`, `nl-delta`, `nl-harderwijk`, `nl-kabelnoord`, `nl-skp`, `nl-skv`, `nl-trined`, `pl-toya`, `se-koping` | one line per network, in `curated/cables/start-values.json` |
| by hand | `at-kufnet`, `bg-vivacomcable`, `ch-breitband`, `dk-aura`, `dk-glenten`, `dk-jordrup`, `lt-balticum`, `lt-balticumregion`, `mc-monacotelecom`, `pl-intelly`, `pl-koba`, `pl-petrus`, `pl-promax`, `pl-rtk`, `pl-telpol`, `pl-toya`, `se-koping` | one line each, in `curated/cables/start-values.json` |
| by hand | `ax-artv`, `be-rtbf`, `by-beltelecom`, `cy-dvbt2`, `gi-freeview`, `ir-ostaniha`, `ls-lca`, `lu-ilr`, `mt-mca`, `si-rtvslo` | a few channels, or no list a program can read, entered by hand |
| by hand | `at-kufnet`, `bg-vivacomcable`, `ch-breitband`, `dk-aura`, `dk-glenten`, `dk-jordrup`, `lt-balticum`, `lt-balticumregion`, `mc-monacotelecom`, `pl-toya`, `se-koping` | one line each, in `curated/cables/start-values.json` |

## The format

`dvbgen/official/network_feed.py`. The header is the one of the [satellite feeds](satellites.md#the-header), with `delivery`, `attribution`
and `terms`. There is one line per transponder:

| Field | Meaning |
|---|---|
| `delivery`, `network`, `name` | cable, terrestrial or ATSC; the [key of the network](../how-it-works/cables-terrestrial.md#networks), so a line meets the one of the open lists; the name |
| the attributes of the list | those of `cables.xml` or `terrestrial.xml` that the source states. The others are auto |
| `tsid`, `nid` | only when the source gives them |
| `area` | the county, province or other area of a site, when the source gives it |
| `status`, `note` | [a line that is not for the lists](satellites.md#lines-that-are-not-for-the-lists) |

The header can also have `changed`: per network the day of [the last change](../data/list-ages.md) that the source gives.

`schema_version` is 3. It is 4 with a `status`, 5 with the status `planned` and 6 with `changed`. An older feed is still read. The satellite reader (`dvbgen/feed.py`) does not take these feeds.
