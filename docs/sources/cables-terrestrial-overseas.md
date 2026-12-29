# Terrestrial: notes per source outside Europe

What is read for `terrestrial.xml` outside Europe, and what is not sure. Taiwan is with the
[lists for a whole country](cables-terrestrial-by-hand.md#ax-be-lu-tw-one-list-for-the-whole-country), ATSC on
[its own page](atsc-notes.md). Every feed: [Feeds](cables-terrestrial-feeds.md#terrestrial). URL, terms and attribution:
[Attribution](attribution-terrestrial.md).

**Most of these are plans, licences or assignments, no measurement:** a channel in them need not be on air, also in a list "channels in use".
Where not every channel is known there is a scan list, "all possible channels", instead of "channels in use". A document that names no system
gives "DVB-T or T2".

| How it is kept | Countries |
|---|---|
| read by the workflow | MA, NZ, TH, UZ, the French overseas territories |
| read by the maintainers | AU, TN, ZW |
| from the PDF: a newer edition of the same form changes the feed, another form is refused and the last feed stays | ID, VN |
| in a file of `curated/terrestrial/`, with [the steps to write the feed](cables-terrestrial-by-hand.md#writing-a-feed) | CO, DZ, GE, IR, LS, NA, ZA |

The channels per area of ID, VN and the last row are on the [readable pages](../../curated/terrestrial/channel-plans.md).

## AU: ACMA

The maintainers read `BroadcastTransmitterExcel.zip` (sheet DTV), which ACMA updates about every quarter. One network per area served, with
channels of 7 MHz.

## CO: the television plan of ANE

Appendix F of [Resolution 399 of 2026](https://normograma.mintic.gov.co/mintic/compilacion/docs/resolucion_ane_0399_2026.htm)
([PDF](https://normograma.com/documentospdf/PDF/R_ANE_0399_2026_ANEXO.pdf), official gazette 53.518, pages 47 to 87) has a row per
municipality, channel and transmitter: "assigned or planned".

- The rows for a future private national network are `planned`: in the feed, in no list. Left out: the rows without a channel.
- Every channel of a municipality counts once. Two rows spell a name in another way (Gámbita, San Sebastián de Mariquita).
- Channels 14 to 50 without 37, each 6 MHz wide (channel 14: 473 MHz).
- A list per department and one for the country. The scan list of the open lists had only six channels and leaves
  ([Channels still in use](../how-it-works/cables-terrestrial.md#channels-still-in-use)).
- Administrative acts may be reproduced in Colombia (Law 23 of 1982, article 41). Nothing is taken of the notes or the layout of the collection
  the document is in.
- After a change read the table twice, with `pdftotext -layout` and `pdftotext -raw`, and compare the two.

## GE: the licences of the commercial multiplexes

The regulator GNCC publishes the licences with an annex: channel and frequency per site, the same 69 sites in each.

| Multiplex | Document |
|---|---|
| MUX B | [decision of 3 September 2020](https://comcom.ge/uploads/other/6/6219.pdf), the annex as changed (from page 10) |
| MUX D | [decision of 8 July 2021](https://comcom.ge/uploads/other/8/8075.pdf), the annex as changed, with the zone of every site |
| MUX E | [annex 2 of the licence](https://matsne.gov.ge/ka/document/view/6532667/0) that runs from 17 June 2025 to 17 June 2035 |

- [MUX B](https://matsne.gov.ge/ka/document/view/6532641/0) was renewed in 2025 too; that annex was not read, so its channels can have changed.
- The sites 43 to 50 (Sokhumi, Gudauta, Gagra, Gali, Ochamchire, Tkvarcheli, Tskhinvali and Java) are to be built later. Their channels are
  `planned`: in the feed, in no list.
- One region per zone. The annexes only number the zones; the names are ours. Zone 15 has no site that is built, so it is no region.
- **The public multiplex is not in these licences**, so there is a scan list. A technical document of 2014 has its channels; it is from before
  the switchover and not used.

## ID: the frequency master plan

Annex II of [Regulation 6 of 2019](https://peraturan.bpk.go.id/Details/255669/permenkominfo-no-6-tahun-2019) has 225 service areas in 34
provinces, each with its municipalities and channels. The page says that it is in force ("Berlaku"). DVB-T2 is from article 9.

- **Channels 22 to 26 are kept for future digital television** (article 6), and yet annex II has five of them. They are `planned`: in the
  feed, in no list.
- The regulation leaves the channels for the transition from analogue to decisions of the minister, which were not read.
- One list per province and one for the country: 225 areas is far above the limit of `regions.json`.
- The area of Jakarta also covers municipalities in other provinces. Provinces made after 2019 are under their old one (article 7).
- A document with other areas or without DVB-T2, or a page that says the regulation is no longer in force, is refused.

## DZ: two lists of the ministry

The Ministry of Communication has a list of the digital stations of [medium and high
power](https://www.ministerecommunication.gov.dz/fr/node/216) (28 rows) and one of the [relay
stations](https://www.ministerecommunication.gov.dz/fr/node/217) (49 rows), with the wilaya, the power, the channel and the date.

- One region per wilaya, 41 in all, with the channels of its stations.
- **The lists are old:** the last station is of August 2014, and the operator has built more since. So a channel can be missing, or a relay
  station can have another channel now, above all from 49 to 60. Channels 22 (Skikda), 27 (Jijel), 28 (Constantine) and 24 (Algiers) are
  also in sources of 2024 and 2026.
- The lists do not say DVB-T or DVB-T2, so the lines are "DVB-T or T2".
- Left out: Bouzaréah on channel 24, "à transférer"; it has channel 32 since May 2014.

## IR: a list of volunteers

**Not confirmed by IRIB**, the broadcaster: none of its pages could be read. The channels are from [ostaniha](https://t.me/s/ostaniha/11090), a
Telegram channel of volunteers who follow its provincial programmes: a list of Azar 1405 (November and December 2026), with a message per town.

- 50 regions with the channels of 66 transmitters. The list only numbers the transmitters of a town, so a town is one region. Parchin and
  Chitgar, east and west of Tehran, have a name of their own.
- **It is not every town of the country**, so "Iran: channels in use" can miss a channel. The list of all possible channels has them all.
- **DVB-T or DVB-T2:** there are five packages. [The message about Tehran](https://t.me/s/ostaniha/19066) (May and June 2026) says that 3, 4 and 5
  need DVB-T2, so Tehran has 482, 506 and 602 MHz as DVB-T and 530, 554 and 674 MHz as DVB-T2. That it is the same elsewhere is
  derived, so there the lines are "DVB-T or T2".
- A DVB-T of the open lists does not count (`CHANGING` in `dvbgen/list_systems.py`): they had every line of Tehran and Kermanshah as DVB-T.
- Left out: Isfahan 59, off since a message of October and November 2026, and Damavand, off since the start of 2026.
- The list has channel numbers; the frequency is 306 + 8 x channel MHz.

## LS: the sites of Lesotho Television

The [licence of Lesotho Television of 19 July 2022](https://lca.org.ls/wp-content/uploads/2022/07/lesotho-television-final-LICENSE-DOCUMENT-2022-19-July-2022-Public.pdf)
has its sites with frequency and status (pages 3 and 4). Only the ten sites that are "ON AIR" are taken.

- **The status is of 2022**, and a site may have been repaired since. So there is a scan list, with channels 21 to 58.
- Qacha's Nek is on 770 MHz, above the band limit of Europe; no such limit is known for Lesotho.

## MA: HACA

A PDF of March 2026 with two tables: MUX 1 and MUX 2 (DVB-T), and MUX 3 (DVB-T2) in Casablanca and Rabat. The link of the page is followed.
robots.txt allows both, with ten seconds between two requests.

- **Terms:** the [site](https://www.haca.ma/fr/mentions-l%C3%A9gales) allows electronic reproduction when the source and "droits réservés" are
  named, and no commercial use.
- In three cells channel and frequency do not agree (Ain Chair, Moulay Bouazza, Oukaimeden) and nothing says which is right: they are
  `implausible` in the feed.
- The document names no region, so there are no area lists. The sites named after the seat of a province or prefecture are regions (`main` of
  `curated/terrestrial/regions.json`). Marrakech and Meknes are not in it under their own name.
- It also lists sites in Western Sahara (Laayoune, Dakhla, Smara, Boujdour); they are in the list as the source has them.

## NA: the channelling plan of CRAN

General Notice 808 in [Government Gazette 8771 of 31 October 2025](https://www.cran.na/wp-content/uploads/2025/11/8771-Gen-N808-31-Oct-2025.pdf)
replaces the plan of 2013.

- Channels 5 to 9 are in VHF band III and 8 MHz wide (`NAMIBIA` in `dvbgen/official/channelplan.py`).
- A site with one channel is only in the country list, except five towns (`main` in `regions.json`), to stay within the limit of regions.
- The table writes "Katima Mulio"; the region is Katima Mulilo.

## NZ: RSM

The Digital Television Channel Usage Table: one PDF page with, per transmitter site, the licence manager under each channel from DTV25 to DTV39.

- The channel of a cell is the column it stands under, and its frequency the middle of the band in the head of the table (DTV25 is 506 MHz, as
  channel 25 of Europe). A table with other bands is refused. Channels 40 to 48 are not assigned.
- Cells "Crown" have no broadcaster and are left out.
- **A site that serves a region of the open lists is no new region** (`SITES` in the parser): the infill sites of Auckland and Wellington and
  the two sites of Gisborne are one region each. Only Cape Wanbrow is a network of its own.
- **Terms:** Crown copyright; the source and its copyright status are acknowledged ([rsm.govt.nz/copyright](https://www.rsm.govt.nz/copyright)).

## French overseas territories: the Official Journal

The regulator (Arcom, before 2022 CSA) assigns the channels by decisions in the Official Journal, which the DILA publishes as
[open data](https://echanges.dila.gouv.fr/OPENDATA/JORF/) under the [Licence
Ouverte 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence/): the source and the date are named. The host has no robots.txt. There are
eleven lists: GP, MQ, GF, RE, YT, PM, BL, MF, WF, PF and NC.

- **What it has:** the network OM1, ROMU (DVB-T2, decision 2024-41) and one broadcaster of Martinique (DVB-T, decision 2020-264). The decisions on
  OM1 name no system.
- **Only in the feed:** a local multiplex of Guadeloupe whose licence ended in August 2025 (`inactive`), and the ROMU channel of La Trinité,
  which has no start day (`planned`).
- **A gap:** decision 2020-813 renewed OM1 for ten years, but its table is only an image. The channels are those of the last readable table per
  territory with every change since, and later decisions agree with them. A site that only that image closed or moved is not known.
- **The offset** is not in the decisions: the frequency is the middle of the channel.
- **How it stays up to date:** `curated/terrestrial/fr-overseas-assignments.json` has the state of one day. Every week the workflow reads the
  new daily files, each once (`dvbgen/official/journal.py`), five seconds apart and at most 45 a run. What it found stays in `requests.json` of
  the cache branch ("kept").
- **A decision that is not understood** refuses the feed: the last list stays and the run fails with the number of the decision. Repair the
  reader, or put the decision with its channels in the plan file (`decisions` and `stations`).

## TH: the open data of NBTC

A [data set](https://datacatalog.nbtc.go.th/dataset/cb3ba0c5-29b9-4189-a35c-632680c31526) with every digital television station, behind an
interface that wants a key. NBTC gives one in the manual of the data set, for its public data.

- **Not read yet.** The reader is made from the manual and has only seen a made-up answer. On 2026-12-26 the host of the interface had no
  address. The first real answer needs a look, and then a lower limit in `guard-baseline.json`.
- **The key** is the secret [`NBTC_API_TOKEN`](../maintainers/configuration.md#repository-variables-and-secrets).
- **Taken:** per station its number, English name and the channels of multiplexes 1 to 5. A region per main station ("1.00") with the channels of
  its supplementary stations ("1.02").
- The interface names no system;
  [Thailand chose DVB-T2](https://www.itu.int/en/ITU-D/Spectrum-Broadcasting/Documents/Publications/DTT_Thailand.pdf). Channels are 8 MHz wide,
  in the raster of Europe.

## TN: ONT

The network operator has a [search page](https://www.telediffusion.net.tn/rech_freq2.php). The kind "MUX TNT" with every place gives one table of
the digital stations. The maintainers deliver the feed; there is no delivery yet.

- One region per governorate, with the channels of the stations that serve its places. Kebili, Medenine, Tataouine and Tozeur are not in it.
- Another heading, another programme or a cell that is no UHF channel refuses the whole file.
- **Terms:** none for the content were found; the site says that its data is open under law 2016-22.

## UZ: Uzdigital TV

The network operator has a [table](https://uzdtv.uz/ru/instructions/spisok-chastot-dlya-skanirovanie-telekanalov) with the places per region
and the channel, frequency and system of three packages. robots.txt allows everything; the footer says "all rights reserved" and no terms of
use were found.

- **The list has no date.** The oldest copy in the
  [Internet Archive](https://web.archive.org/web/20210302105335/https://uzdtv.uz/ru/instructions/spisok-chastot-dlya-skanirovanie-telekanalov), of
  March 2021, has the same values.
- In nine cells channel and frequency do not agree and nothing says which is right: they are `implausible` in the feed.
- Only "DVB-T" and "DVB-T2" in full count as the system. "Т" alone says little: some places with it
  [were to change to DVB-T2 in 2019](https://kun.uz/news/2019/08/06/toshkent-va-sirdaryo-viloyatlaridagi-dvb-t-standartida-efirga-tarqatilayotgan-teleeshittirishlar-15-avgustdan-toxtatilib-dvb-t2-standartida-uzatiladi).
- Fifteen cells have two asterisks that the page does not explain; their channels are taken as the others.
- The regions keep the names and IDs of the open lists. Surkhandarya is not in the table: its channels are in the list of the country.

## VN: the channel plan of 2026

[Circular 27/2026/TT-BKHCN](https://congbao.chinhphu.vn/van-ban/thong-tu-so-27-2026-tt-bkhcn-469693.htm) (Official Gazette 333) is the plan for
470 to 694 MHz, in force since 16 July 2026. Channels 21 to 32 are for the whole country, the others for a zone (article 3.2). A region per zone
has both.

- **Channels of before are still possible:** a network on another channel must have moved by 31 December 2028 (article 5), and licences for
  channels 38 to 48 can run longer (articles 3.3 and 3.4). So there is a scan list.
- The regions of the open lists stay. Some of their channels are not in the plan of their zone. Only the ones above the
  [band of television](../how-it-works/cables-terrestrial-values.md#band-limits) leave.
- **Terms:** name congbao.chinhphu.vn when it is published again.

## ZA: the assignment plan of ICASA

[Government Gazette 43341 of 22 May 2020](https://www.gov.za/sites/default/files/gcis_document/202005/43341gen284s.pdf) has the channels per
transmitter of multiplexes 1 and 2 (annexures A and B, pages 79 to 83). The
[regulations of April 2026](https://www.gov.za/sites/default/files/gcis_document/202604/54474gen3878.pdf) still refer to it.

- The text layer of the tables is unusable: read every row from the page, and compare it with a second reading by OCR. On page 83 the last two
  columns are the other way round from row 63 on.
- A transmitter has a channel of the first phase and a final one. The plan does not say how far a site is, so a province has both.
- Multiplexes 3 to 7 have no table, so there is a scan list. DVB-T2 is from the column "DTT" and regulation 3(1) of 2026.
- **Terms:** use for non-commercial informational or reference purposes ([gov.za](https://www.gov.za/terms-and-conditions-use)).

## ZW: the plan in the Government Gazette

The [Government Gazette of 23 May 2025](https://www.zbcnews.co.zw/wp-content/uploads/2025/05/Government-Gazette-Vol.-23-5-2025-FINAL.pdf) has the
plan of the regulator BAZ twice: General Notice 1009 has the use of every channel, General Notice 1008 the technical values and DVB-T2. The
maintainers deliver the feed, because the site shows a bot check.

- One region per site with its "Public" and its "Private" channel. "Reserved 1" and "Reserved 2" have no use yet: they are `planned` in the feed
  and in no list. Which sites are built is not in the plan, so there is a scan list.
- **Two public channels are in no list**, because nothing says which number is the misprint: Bulawayo (34 or 24) and Marondera (channel 30 with
  576 MHz).
- The reader refuses any other edition, so a new plan needs a look first.

## Not used

| Country | Source | Why not |
|---|---|---|
| CO | RTVC, channels per region | analogue channels |
| EG | posts on forums of May and June 2019 | no official list; they repeat each other, with mistakes |
| HK | [OFCA, frequency table](https://data.gov.hk/en-data/dataset/hk-ofca-ofca-ofca-dataset-20/resource/397961a0-67cb-4531-b13b-0415b8563cd8) | DTMB: `terrestrial.xml` has no value for it, so Hong Kong [has no list](../how-it-works/cables-terrestrial-values.md#countries-with-another-television-system) |
| IL | [Second Authority, Idan+](https://www.rashut2.org.il/%D7%97%D7%93%D7%A9%D7%95%D7%AA-%D7%95%D7%A2%D7%93%D7%9B%D7%95%D7%A0%D7%99%D7%9D/%D7%97%D7%93%D7%A9%D7%95%D7%AA-%D7%95%D7%94%D7%95%D7%93%D7%A2%D7%95%D7%AA-%D7%93%D7%95%D7%91%D7%A8%D7%95%D7%AA/%D7%91%D7%A7%D7%A8%D7%95%D7%91-%D7%9E%D7%A2%D7%A8%D7%9A-%D7%A2%D7%99%D7%93%D7%9F-%D7%A4%D7%9C%D7%95%D7%A1-%D7%9E%D7%AA%D7%A7%D7%93%D7%9D-%D7%99%D7%95%D7%AA%D7%A8) (February 2025) | not needed: only DVB-T2 now, channels 28 and 32, and the scan list has them as DVB-T2. "Israel/Palestine" of the open lists keeps "DVB-T or T2": it is also for transmitters this source does not cover |
| MY | [MYTV, frequencies](https://mytvbroadcasting.my/faq-type/frequency/) | a PDF about the move of 2020; all rights reserved |
| PK | [trial at Murree](https://cpec.gov.pk/project-details/41) | DTMB, no DVB-T; a decision for the whole country was not found |
| TH | [NBTC, frequency plans](https://broadcast.nbtc.go.th/) | the terms of that site forbid copying and automatic reading; the [open data](#th-the-open-data-of-nbtc) are read instead |
| TN | [L'Italia in Digitale](https://www.litaliaindigitale.it/africa-in-digitale/mux-ont-tunisia/) | a list of volunteers with other channels than ONT in some governorates |
| TW | [NCC, digital television transmitters](https://data.gov.tw/dataset/95107) | open licence, but no channel; robots.txt of its host answers HTTP 403 |
