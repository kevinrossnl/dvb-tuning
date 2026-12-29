# Terrestrial: notes per source in Europe

What is read from the official lists of Europe, and how their sites are grouped. Channel plans that a maintainer enters:
[By hand](cables-terrestrial-by-hand.md). Other parts of the world: [Outside Europe](cables-terrestrial-overseas.md). Every feed:
[Feeds](cables-terrestrial-feeds.md#terrestrial). URL, terms and attribution of each source:
[Attribution](attribution-terrestrial.md). The reader is `dvbgen/official/parsers/terrestrial_<country>_<name>.py`.

For all of them, unless a note says something else:

- One network per transmitter site, with its channels, each 8 MHz wide.
- A list that does not say DVB-T or DVB-T2 gives "DVB-T or T2" (auto).
- Names of programmes, licence holders, addresses, coordinates and power are not taken.

## Notes

### AT: RTR open data

RTR is the office of the regulator KommAustria. The feed has the rows of the "Frequenzbuch" with `programm_typ` "Digitales Fernsehen": the
site (`funkst_standort`, else `funkst_name`), its Bundesland as the area, and the frequency and channel, which must fit each other. The
[terms](https://www.rtr.at/rtr/service/opendata/OD_Nutzungsbedingungen.de.html) ask to name "KommAustria – data.rtr.at".

Asked [never more than once in 7 days](cables-terrestrial-rules.md#how-often-a-source-is-asked), with one request to
`https://data.rtr.at/api/v2/tables/m-freqbuch?unpaged=true&mediaType=json&lang=de`.

### CH: BAKOM

The regulator links the PDF "Digitales Fernsehen" on its page, with a new address for every edition. SRG ended its national network in June
2019; what is left are three local multiplexes at Altstätten (Hoher Kasten), Gingins (La Barillette) and Genève (Monnetier-Mornex, a site in
France).

- A channel with a row per polarization is one line. "DVB-T" is only in the title, so the system stays open.
- A site is known by its coordinates. A new site refuses the whole list until it has a name in the reader.

### CZ: ČTÚ

GitHub Actions gets HTTP 403, so the maintainers deliver the feed, made from the CSV export. robots.txt allows the page and the export, with
a Crawl-delay of 10. Taken: site (`Jméno`), channel (`Kanál`), `N_ID` and `TS_ID`. The column `Typ` says DVB-T for every line, also for the
networks that changed to DVB-T2, so it is not used.

### DE: DVB-T2 HD

The PDF of the newest year that the page links. DVB-T2, with the Bundesland as the area.

### DK: Digitaliseringsstyrelsen

The annexes of two licences, PDFs with a page per transmitter and channel: DR's multiplex (27 May 2020) and
[the four of Boxer](https://digst.dk/media/kvwd0ner/bilag1_boxer_20200616.pdf), now Norlys (1 June 2020). robots.txt allows both files.

- **Licences of 2020, no measurement:** a later change is only seen when the files change.
- The annexes write names in capitals with ae and oe; the feed has the Danish letters.

### EE: Levira

The only network operator, with its sites in a PDF. The feed reads the file on levira.com itself, as
`levira.com/saatejaamad` redirects to another host.

- DVB-T2 where the remark says so (MUX7). Rows marked "edastus ajutiselt peatatud" (stopped for the time being) are left out.
- The parts of a name are joined ("Tallinn Teletorn"), as the open lists do. There is no area.

### ES: MTDFP

Two feeds: the national multiplexes and the regional ones. **One network per province:** the lists have about 4000 sites, most of them small
relays. Names with an article get the usual order ("Coruña (A)": "A Coruña"). The multiplexes per community (local ones) are not read: their
PDFs have the planned channels of the concessions, not what is on air.

### FI: Traficom

The network is the municipality with the name of the station. The [terms](https://tieto.traficom.fi/en/open-data) allow free use with
attribution.

### GB: Ofcom

The maintainers deliver the feed, made from the workbook with the frequencies and the transmission modes on the page. Jersey, Guernsey (with
Alderney) and the Isle of Man are in it, each with an area list of its own.

### GR: ERT

A table with the 173 transmitter sites of the public broadcaster: prefecture, channel and MHz of MUX 1 and, at 94 sites, MUX 2. Digea, the
network of the private programmes, is not in it.

- **It goes together with the [frequency map](cables-terrestrial-by-hand.md#gr-the-frequency-map)**, which has both networks per allotment
  area. Those 31 areas stay the regions to choose for a short scan. A site of ERT is no region of its own.
- **A list per prefecture** ("Greece: Attica, all sites") is for who does not know the area. It has the channels of the sites of ERT there and of
  the areas the prefecture lies in, so also those of Digea. `areas` of `curated/terrestrial/regions.json` has the prefectures of every area: those where
  ERT has a site on the channels it has in that area. Where two neighbouring areas fit, both count.
- **No region twice:** a prefecture that would have the same name and channels as an area, such as Cyclades, has no list of its own.
- A prefecture where ERT has no site (Boeotia, Kavala and others) has no list: use the area or the list of the country.
- **The page names no system**, so "DVB-T or T2", as in the frequency map. All its channels are in the map; four sites are on a channel that no
  neighbouring area has for ERT: Vasilaki (Arta) 22, Aidonia (Corinthia) 23 and 35, Pappadiana (Chania) 21 and Erateini (Phocis) 42.
- **Evros:** ERT has 32 and 35 there, and 24 and 31 at Plaka. So the list does not say whether Digea uses 39 and 43 or 36 and 47.

### HU: NMHH

Two pages: the national networks and the [local and regional
ones](https://english.nmhh.hu/article/185569/Local_and_regional_DVBT_in_operations). The caption of each table says the system: A and B are
DVB-T; C, D and E are DVB-T2.

### IE: 2RN

A PDF "From September 2019" (Rev. 1.2) with main and relay stations, still the one the page links. robots.txt asks for a Crawl-delay of 20
seconds, which is kept. A main station has the name of its site ("Three Rock"), a relay that of the county and the site ("Cork Bantry"), as
in the open lists. The county is the area.

### IS: Fjarskiptastofa

A matrix of sites and channels per region; one network per region. The list has no multiplexes.

### LT: RRT

Every site of the tables of the digital networks. robots.txt disallows `/upload/`, which is never asked.

### LV: LVRTC

A table of stations and networks. The name is without "RTS". The table has no county, so there is no area.

### NL: RDI

The DVB-T2 rows of a text file; the DAB+ rows are left out. A site with a number or the name of a mast ("Den Haag 1", "Amsterdam_Hemweg") is
one network per town. The column "Provincie" is the area.

### NO: NTV

The network operator has a coverage map with its transmitters and gap fillers. The maintainers deliver the feed.

- **An area is a county** (fylke, the 15 of 2024). The map names none, so `areas` of `curated/terrestrial/regions.json` has it for every
  station: its place on the map against the [borders of Kartverket](https://www.kartverket.no/api-og-data/vilkar-for-bruk) (© Kartverket, CC
  BY 4.0, read 2026-12-26). Three stations are less than 300 m from a border: Borgaren (Vestfold), Åna Sira (Rogaland) and Viktjernåsen
  (Østfold).
- **Main stations** keep a region of their own, with four channels: a county has up to 28, so this scan is much shorter. They are the
  best-known station of every group of four or more on the same channels, and some of large towns.
- **Gap fillers** have one channel. They are in the list of their county too, as some use channels no transmitter there has.
- A new station is only in "Norway: channels in use" until its county is in `regions.json`; the report names it. The places are not in the
  feed.

### PL: UKE

The regulator has two CSV files of radio licences. Only the one with the licences in force is read, through its link on the page. robots.txt
disallows `/gfx/`, where the legend is, but not `/download/gfx/`.

- Left out: experimental licences, 5G Broadcast, and any status other than a licence or its change.
- Sites are grouped by town, with the voivodeship as the area. A town with both systems on one frequency stays "DVB-T or T2".
- **Terms:** re-use is allowed when the source, the date the information was made (in the file name) and the date it was fetched
  (`source_fetched`) are named, and that the data are processed. It is no
  Creative Commons licence.

### PT: MEO

One network for the country, with the channel of each station. **The data are dated 2022-05-31**; whether they are still current is not
confirmed.

### RO: Radiocom

A PDF with the transmitters of the national multiplex MUX 1. **It was made in January 2021**, and the page still gives it as the current
list. DVB-T2 is from the title. The county is the area. The [terms of the site](https://www.radiocom.ro/termeni-si-conditii/) do not mention
re-use.

### RU: RTRS

The operator of the two national multiplexes (РТРС-1 and РТРС-2, DVB-T2) has a site per region, `https://<region>.rtrs.ru`, with the tables on
`/tv/efirnoe-televeshchanie/`. They answer only addresses of some countries, which is not worked around: the maintainers deliver the feed.
robots.txt of these sites allows `/tv/`; that of the map karta.rtrs.ru disallows automated access, so it is not used.

- **Taken:** the rows of the two multiplexes. The other stations in the tables are left out and counted.
- UHF channel N is 306 + 8N MHz. When a cell gives the MHz of another channel, the MHz counts. A MHz that is no
  channel at all is a typing error: then the channel counts.
- The area is the region the page names. A site name that is in two districts gets its district. The key has Latin letters, the name stays
  in Cyrillic.
- A page for two regions (Moscow, Saint Petersburg) is read once, with both names. krasnodar has its table under `/prof/live-broadcasting/`.
- crimea and sevastopol: listed as published by the source; territory disputed.

### SE: Teracom

One page per county; the index page links them. robots.txt disallows `/api/`, which is never asked. Every network column of a row is read. A
channel whose frequency does not fit is left out. The county is the area.

### SK: teleoff.gov.sk

A transmitter has the name of its town. DVB-T2 where the list says 256-QAM or a 16k or 32k FFT mode; the local multiplexes stay open.

## Areas kept by hand

The sources of these countries give no area. `areas` of `curated/terrestrial/regions.json` has one for every site, so there are lists per
area too. A new station is in the report under "sites without an area" until it is added.

| Country | Area | From |
|---|---|---|
| CZ | region (kraj) | the coordinates of the register against the borders of Eurostat GISCO (NUTS 2024) |
| FI | region (maakunta) | the municipality |
| HU, SK | county and Budapest; region (kraj) | the municipality the site is named after (Eurostat, NUTS 2024) |
| LT | county (apskritis) | the site; three small ones (Juzinos k., Karužiškių vs., Venta) have none yet |
| NO | county (fylke) | [the place on the map](#no-ntv) |

- **CZ:** Jeseník (Praděd) and Valašské Meziříčí (Radhošť) are mountain tops closer to a border than these borders are exact. They have the
  region of the town in the register. "Praha" is the site Cukrák in Středočeský kraj; "Praha Mesto" is in the city.
- **HU, by the hill or the town they belong to:** Budapest HHH, OMK and Száva, Miskolc Diósgyőr, Miskolctapolca, Pécs Diána, Sopron belváros,
  Gerecse, Kab-hegy, Karancs, Kékes, Nagy-Hideg-hegy, and Úzd (a part of Sárszentlőrinc, Tolna).
- **SK:** a mountain site is in the area of the town it is named after, also where the mountain is not: Poprad (Kráľova hoľa) in Prešovský
  kraj and Košice in Košický kraj. By hand: Bratislava, Košice, Dolný Kubín I., Stará Ľubovňa - Mesto, Žilina - Zástranie, Korytnica (a part
  of Liptovská Osada) and Bralová Skala (coordinates in the agreement between Slovakia and Hungary on digital radio of 2023).

## Not used

Looked at in December 2026, and not read.

| Country | Source | Why not |
|---|---|---|
| AD, FO, GI | the regulators and public broadcasters | no public list with channels found; for Gibraltar an announcement is [entered by hand](cables-terrestrial-by-hand.md#gi-gibraltar-freeview) |
| AL | ITU workshop paper on the assignment plan (2021) | a proposal, no list of what is in use |
| AX | Traficom | lists no transmitters on Åland; the page of the broadcaster is used |
| CH | BAKOM GE06 transmitter data | planning data, not the channels in use |
| CY | Department of Electronic Communications, move to DVB-T2 (2026) | the announcement has no channels |
| CY, the north | [announcement of the broadcasting authority there](https://haberkibris.com/yayincilikta-dvb-t-donemi-basladi-2019-04-01.html) (news article, April 2019) | DVB-T on channels 41 and 44, without a site, and nothing newer that confirms it |
| FR | data.gouv.fr: frequency plans; ANFR installations above 5 W | the plans are gone (HTTP 410) and were of 2011 and 2012; the installations have only the band |
| GR | [Digea, frequencies per site](https://www.digea.gr/el/tileoptikoi-stathmoi/syhnotites-ekpompis-tileoptikon-stathmon) | its [terms](https://www.digea.gr/el/oroi-hrisis) forbid copying and republishing |
| IT | [RAS](https://www.ras.bz.it/de/fernsehen/sendernetz/), the local multiplexes of South Tyrol | the plan of AGCOM has its channels 21, 34 and 42. They are DVB-T today, and a move to DVB-T2 is to come, so the system stays open |
| IT | AGCOM Catasto | a search application behind a firewall, no bulk export |
| ME | EKIP, allotment plan | of 2011, with channels above 694 MHz |
| MK | AEK, coverage report of 2017 | no channels |
| MT | MCA, decision on the band below 700 MHz (2020) | the channels that were offered, not those in use |
| NO | Nkom Finnsenderen; Norkring | no list of television transmitters; no answer |
| PL | gov.pl DVB-T2 search; Emitel EmiMaps | no channels; a map application with only the multiplexes of Emitel, not tested |
| RS | ETV coverage maps | an embedded map, no list of channels |
| SE | PTS | behind a bot protection; Teracom is used |
| SI | RTV Slovenija, DVB-T | terms: no automated reading without consent; its list is [entered by hand](cables-terrestrial-by-hand.md) |
| TR | RTÜK, national DVB-T2 plan ([2023](https://www.rtuk.gov.tr/Media/FM/Birimler/iztah/brific_plan_revizyonu_10kasim2023.pdf)) | a plan per mast; on the air is only a trial, first in Istanbul, and no official page names its channels |
