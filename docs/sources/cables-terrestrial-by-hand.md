# Channel plans entered by hand

Countries of Europe, and Taiwan, without a list a program may or can read. A maintainer keeps their channels in
`curated/terrestrial/<country>-channel-plan.json` and writes the feed from it. The channels are on the readable pages:
[Television channels per country](../../curated/terrestrial/channel-plans.md). This page says where they are from, and what is not sure.

Other countries: [Outside Europe](cables-terrestrial-overseas.md). Every feed: [Feeds](cables-terrestrial-feeds.md#terrestrial). Terms and
attribution: [Attribution](attribution-terrestrial.md).

**A plan is no measurement:** a channel in it need not be on air, also in a list "channels in use". No feed on this page is
[complete](cables-terrestrial-official.md#complete-lists), so lines of the open lists stay unless a note says something else.

## Writing a feed

1. Compare every value with the document itself, not with a summary of it.
2. Set `checked` in the file to that day.
3. Run `python3 scripts/docs/curated_md.py`: it writes the [readable page](../maintainers/readable-data.md).
4. Write the feed, with its name and the file:

```
python3 -c "import json, sys; from dvbgen.official import common, network_feed, registry
s = registry.BY_NAME[sys.argv[1]]; text = open(sys.argv[2], encoding='utf-8').read(); plan = json.loads(text); stats = common.Stats(); lines = s.parse(text, stats)
day = plan.get('checked') or max(x['checked'] for t in plan['tables'] for x in (t, t.get('second_level', {})) if x.get('checked'))
network_feed.write('inputs/feeds/' + s.feed, lines + stats.rest, s.name, s.delivery, day, source_fetched=day + 'T00:00:00Z', attribution=s.attribution, terms=s.terms)" hr-hakom curated/terrestrial/hr-channel-plan.json
```

`stats.rest` are [the lines that are not for the lists](satellites.md#lines-that-are-not-for-the-lists), such as the channels that are only
planned. When a channel changes in a country with an entry in `curated/terrestrial/band-limits.json`, change `in_use` there too; a test
compares the two ([Channels still in use](../how-it-works/cables-terrestrial.md#channels-still-in-use)).

## AX, BE, LU, TW: one list for the whole country

The channels are the same everywhere in these countries, so each has one region, "`<Country>`: channels in use".

| Country | From | Not sure |
|---|---|---|
| AX | [Ålands Radio och TV](https://alandsradio.ax/om-bolaget/frekvenser), 2026: two multiplexes from the mast of Smedsböle | whether small transmitters use other channels; the page names none |
| BE | [RTBF, TNT](https://www.rtbf.be/tnt), as of 2023: the one multiplex of the French-speaking part | no second official page that names the channel was found. In Flanders [VRT ended DVB-T in 2018](https://www.vrt.be/nl/over-ons/nieuws-over-vrt/vrt-stopt-op-1-december-met-haar-dvb-t-signaal) |
| LU | [ILR](https://www.ilr.lu/publications/liste-des-emetteurs-de-programmes-de-television/), edition of 1 October 2026: one transmitter, Dudelange | |
| TW | the [radio frequency supply plan](https://www-api.moda.gov.tw/File/Get/moda/zh-tw/Mrbx00R7mtGIJje) of MODA, February 2025; channels of 6 MHz | a plan, and it names no system. The scan list of the open lists stays |

**Terms:** Ålands Radio och TV and RTBF state none on those pages. ILR allows reproduction for non-commercial purposes when the source is
named. The plan of MODA is a regulation without terms in the document.

## BG: the zones of Vivacom

The operator of the network has a [guide for viewers](https://vivacom.bg/download/terms/kak-da-priemame-cifrova-efirna-tv/1522) with a map
(page 7) and a table (page 8) with the channel of every single-frequency network. DVB-T is on page 9.

- **The guide is of January 2021**, and no newer list was found.
- Sofia has two channels: 40 for the zone and 27 for the private programmes in the city. Outside the city 27 may give nothing.

## BY: the table of Beltelecom

The operator of the network has a [table of its transmitters](https://beltelecom.by/coverage-maps-table), which shows one multiplex in one
region (oblast) at a time. It has no date, and does not say what is on air today.

- **Not read by the workflow.** The table takes 36 pages. A list of more than fifteen rows has a second page, which repeats rows of the first
  and leaves out others. The number of rows is right: compare it with the number of different names, and look up the missing ones with the name
  field of the page.
- Kolodishchi is in the table three times and Volosovichi twice, with additions to the name: each is one site here. There are two sites
  Dolginovo, with other channels.
- The names are transliterated from Russian (`official`). Three main stations have the city they serve in brackets.
- The six stations of the type "РТПС" keep a region of their own (`main` in `curated/terrestrial/regions.json`). The automatic ones ("АРТПС")
  are in the list of their region.

## CY: the DVB-T2 platform

The private programmes moved to DVB-T2 on 1 July 2026: channels 35 and 48 in the whole island, 23 and 26 in the free area of Famagusta. **The
sources are news articles** ([Dialogos](https://dialogos.com.cy/tileoptikes-sychnotites-ti-allaxe-apo-simera/),
[RIK News](https://news.rik.cy/article/2026/6/29/teleoraseis-suntonisteite-stis-sukhnotetes-35-kai-48-tes-tekhnologias-dvb-t2/)); no page of
the operator or the ministry with the channels was found. The terms of Dialogos were not checked; only facts are taken.

- The public broadcaster is not in them, so there is a scan list with every channel for television and no list "channels in use". Its own
  page is read as `cy-cybc`, which is for personal use, so only facts are taken.
- The old DVB-T platform (channels 21 and 30) was on air again until
  [10 October 2026](https://en.politis.com.cy/news/cy-news/1021187/new-digital-tv-network-what-viewers-must-do-by-10-october). Nothing says
  that it still is, so it is left out.

## FR: Arcom, the plans of 2024

For the start of the UHD network R9 the regulator published seven PDFs, from 23 January to 18 July 2024, with per site the channel of every
network before ("actuel") and after ("futur") the change. The file has the 135 sites with their channels after it.

- **Not every site of France is in it**, only those that got R9. Corsica is missing. Of Lille the PDFs have only the local network and R9, so
  it is no region and its two channels are only in the country list.
- R3 stopped on 6 June 2025 and is left out. **R9 has been taken off air at a part of the sites since**; the plans do not say where.
- The PDFs name no system. That R9 is DVB-T2 and the other networks are DVB-T is not from them.
- A site in two PDFs (Saint-Galmier, Guer) has the values of the last one.
- Doubtful in the PDFs, with a `note` in the file: Manosque has channel 29 for both R6 and R7, and R1 of Rennes changes without being marked.
- The lines have the offset of +166 kHz that the open lists have for every channel of France.

**Regions.** R2, R4, R6 and R7 have one channel in a whole area; R1 and R9 differ from site to site. Neighbouring sites with the same four
channels are one region, named after its main towns, with the channels of all its sites. So a region can have the R1 of another site too; a
scan finds nothing there, or the same programmes. This keeps the list within the limit of `regions.json`. A site moves to another region with
its code in `regions` of the file.

Two exceptions, each with a `note`: Blois is with Tours, and Meaux and Souppes-sur-Loing are not with Paris, so that Paris keeps exactly the
channels of the Eiffel Tower.

## GI: Gibraltar Freeview

Gibraltar has one channel, 30. The network operator [announced in September
2020](https://www.chronicle.gi/gib-freeview-announces-channel-changes/) that channel 56 would shut down and its services would go to channel
30.

- **A weak source: one newspaper article, six years old.** The
  [annual report 2024/2025](https://www.parliament.gi/uploads/contents/papers_laid/2025/gra_annual_report_24-25.pdf) of the regulator names no
  channel, network or system. Nothing newer was found on 2026-12-23.
- Both channels were [coordinated for Gibraltar](https://www.gibraltar.gov.gi/new/sites/default/files/Press%20archives/Press%20Releases/2012/290-2012.pdf)
  in 2012, from one site on the Upper Rock.

## GR: the frequency map

Joint ministerial decision 18/2020
([Government Gazette B 1752 of 7 May 2020](https://search.et.gr/el/simple-search/?selectYear=2020&selectIssue=2&documentNumber=1752)) has the
channels per area in annex A (page 18107). `official` is the name in the map; the regions have common English names.

- Athens has the areas 18 and 19 together. For Evros annex A gives 39 and 43, and annex A3 (page 18110) 36 and 47 in their place, so the
  region has all four. A news article of October 2020 has only 36 and 47; the [list of ERT](terrestrial-notes.md#gr-ert) has none of the four.
- [B 3011 of 8 July 2021](https://search.et.gr/el/simple-search/?selectYear=2021&selectIssue=2&documentNumber=3011) exchanges two channels
  between the networks; the channels per area stay the same.
- "DVB-T or T2": [B 2832 of 20 May 2024](https://search.et.gr/el/simple-search/?selectYear=2024&selectIssue=2&documentNumber=2832) allows
  DVB-T2 from 1 January 2026, without dates per area. So a DVB-T of the open lists does not count either (`CHANGING` in
  `dvbgen/list_systems.py`).
- Athens and Thessaloniki keep their names of the open lists and get the channels of the map; other channels leave there.
- Official texts have no copyright in Greece (Law 2121/1993, article 2 paragraph 5).

## HR: the HAKOM plan

Croatia has nine digital regions (D1 to D9) with one channel each for M1 and M2. They are from the
[HAKOM plan](https://hakom.hr/UserDocsImages/dokumenti/2021/Plan_digitalne_televizije-2019-raspodjela_kanala.pdf) and the coverage table of
EVOtv of February 2021, which agree. There are two local networks: Zagreb, from the plan, and Sveta Nedelja, only in the
[channel overview](https://portal.oiv.hr/reception/dtt.aspx) of the network operator OIV.

- **Every month** a maintainer compares the file with that overview. robots.txt excludes it and its terms allow copying for personal use only,
  so no workflow fetches it.
- Left out: the pay multiplexes (the documents differ) and the planned network of Šibenik.

## IT: the AGCOM frequency plan

The plan has per area and group of provinces the channel of each network: decision 162/20/CONS, with the tables that 43/22/CONS (Liguria,
Lazio) and 253/22/CONS (Friuli-Venezia Giulia, Abruzzo-Molise, Puglia-Basilicata, Calabria) replaced.

- **Taken:** the national networks 1 to 11, the local networks of the first level, and those of the second level in three areas. Network 12 was
  never assigned, and
  [decision 145/25/CONS](https://www.agcom.it/sites/default/files/provvedimenti/delibera/2025/Delibera%20145-25-CONS.pdf) took it out of every
  table.
- **The system stays open.** The networks are planned for DVB-T2, but decision 93/26/CONS says that those in operation still use DVB-T. One is
  DVB-T2, Mux B of RAI
  ([Confindustria Radio TV](https://www.confindustriaradiotv.it/wp-content/uploads/2026/05/Canali-TV-Nazionali-ITALIA.pdf), May 2026), but that
  document does not give its number in the plan, so no network of the file is marked.
- **Second level** (local networks for one or more provinces): Piemonte, Sicilia and Sardegna, from
  [annex 1 of decision 93/26/CONS](https://www.agcom.it/sites/default/files/media/allegato/2026/Allegato%201%20Delibera%2093-26-CONS.pdf). A
  region has the networks of all its provinces, also one planned in a part of them. Four were still to be assigned: they have
  `"planned": true` and are in no list. Those of the other areas are in annex 2 of 162/20/CONS, which was not read.
- Piacenza is in no table, so it is in no region (`not_in_tables`). "Lombardia e Piemonte orientale" names no provinces: the file has those of
  Lombardia without Mantova, which is in the table of Veneto.
- Sardinia has the provinces of the plan (OG, OT, CI, VS), not those of today. Groups with the same channels stay regions of their own.

A table of the file, one per area, with the page of the PDF. Only a table with `checked` counts:

```
{"area": "<area>", "document": "162/20/CONS", "page": 0, "checked": null, "groups": [
 {"provinces": ["PG", "TR"], "national": {"1": 0, "2": 0}, "local": {"1": 0},
  "sites": [{"network": "4", "channel": 0, "site": "<footnote>"}]}],
 "second_level": {"document": "93/26/CONS", "page": 1, "checked": null, "networks": {"1": {"channel": 0, "provinces": ["AT"]}}}}
```

`national` names all of 1 to 11 (`null`: no channel there). A footnote of a local network has "network": "local <its key>".

## MC: Mont Agel

Monaco has two multiplexes, from the transmitter Mont Agel: the channels 30 and 35, DVB-T. **Not from the operator, and not confirmed by it.**
They are from a [post on a forum of 23 November 2023](https://www.regardtv.net/t7980-tvmonaco). It says that channel 30 is sometimes off for weeks.
A [page of 2026](https://www.tv-direct.fr/live/tv-monaco/) names channel 35 only. No list of the operator, Monaco Media Diffusion, was found.

## MT: the free multiplex

Malta has one multiplex, of the public broadcaster PBS: channel 43, DVB-T, unencrypted. It is from
[a decision of the regulator MCA of 3 March 2023](https://www.mca.org.mt/sites/default/files/Review%20of%20Must%20Carry%20Obligations%20-%20Decision%20Notice%20-%203%20March%202023_0.pdf)
(section 4.2 and note 50, page 27). The pay platform of GO ended in February 2023, and nobody had asked for its channels then.

- The document is almost four years old, and states no terms.

## RS: the RATEL allotment plan

The [allotment plan for 470 to 694 MHz](https://www.ratel.rs/storage/upload/2024/12/Pravilnik-plan-raspodele-frekvencija-%281%29.pdf) of the
regulator (Official Gazette of the Republic of Serbia 103/2024) has six national multiplexes with one channel each per area (table 2, pages 439
and 440). DVB-T2 is from section 4.3.

- It does not say which multiplexes are on air.
- The regions have the names of the plan in Latin script. Avala has Belgrade and Čot-Venac has Novi Sad in its name too.
- The plan also has channels for Kosovo. They are in a list of their own ([XK](#xk-rows-of-the-ratel-plan)), not in this one.

## SI: RTV Slovenija, multiplex A

Slovenia has one national multiplex, A, with three programme areas: vzhod, center and zahod. The channels are those of the
[transmitter list](https://www.rtvslo.si/oz/oddajniki/dvbt). The list names no areas: these and their main channels are from dvbt.uporabi.net
and satbroadcasts.com, and the channels of the small transmitters follow from where these are.

- DVB-T: the title of the list, and the regulator AKOS on [a page of January 2020](https://arhiv.akos-rs.si/digital-tv-networks), which also says
  that DVB-T2 is being introduced.
- There are no local multiplexes in it. "Slovenia: channels in use" also has three channels that only an older open list gives; the
  transmitter list does not show whether another multiplex uses them.

## XK: rows of the RATEL plan

Kosovo has one list, from three rows of the plan of [RS](#rs-the-ratel-allotment-plan): the whole area, and two rows for one site each (Goleš
and Cviljen).

- **A weak source.** No list of a regulator, a broadcaster or a network operator in Kosovo was found on 2026-12-23, and nothing that confirms
  that one of these channels is on air.
- ISO 3166-1 has no code for Kosovo. The lists use `XK` and, as `countrycode`, `XKX`, from the ranges the standard leaves to its users. The code
  only says which list the channels are in. A tuner menu that does not know `XKX` shows the code instead of a name.
- The country list of the receiver plugin has only the codes of ISO 3166-1, so `xk` can not be chosen there yet: choose all countries.
