# Cable: notes per source

What is special about the cable sources. Every feed: [Feeds](cables-terrestrial-feeds.md#cable). URL, terms and attribution of each source:
[Attribution](attribution-cable.md). The reader is `dvbgen/official/parsers/cables_<country>_<name>.py`.

For all of them: only frequency, symbol rate, modulation and IDs are taken. A value the provider does not give is never guessed, and one that
looks like a slip is not put right.

## Start frequencies

Many providers publish only what a television asks for before a network scan: one frequency, the symbol rate, the modulation and sometimes
the network ID. The feed then has **one line per network, not a list of its frequencies**. The name in `cables.xml` says so: "Glenten (start
frequency)". A provider with several networks has a line for each. The network scan of the receiver finds the other frequencies. The note is no part of the key, so the network stays the same
when a full list comes. A provider that gives no symbol rate is left out.

| Feed | Note |
|---|---|
| `at-magenta` | a start frequency per region; the guide is of 2019, so the values may be old |
| `be-telenet`, `be-telenetcompact` | two documents with two frequencies: 322 MHz in the PDF for one brand of television, 290 MHz on the page for every television. When both give the same one, the page is refused, so one provider never counts twice |
| `be-telenet`, `be-voo` | the network ID depends on the region or postcode, so it is not written |
| `ch-breitband` | a page about the change of September 2023 |
| `ch-leucom` | two networks: the Stafag area and Eschlikon |
| `dk-jordrup` | a page without a date |
| `hu-one` | the guide has a network ID per town, so none is written |
| `hu-tarr` | one set for the whole network; the page has no date. The imprint says "all rights reserved" |
| `lt-balticum`, `lt-balticumregion` | two networks: in the city and outside it. The document for outside the city repeats its own values under a question about the city; there the document for the city counts |
| `mc-monacotelecom` | 64-QAM in every section but one, which gives 64 and 256 |
| `nl-delta` | 21 networks, one per place or group of places ([below](#netherlands)) |
| `nl-harderwijk` | network ID 3355; the page also gives 2244 |
| `nl-kabelnoord` | news of November 2018. Network ID 9102 is for a television without a smartcard |
| `nl-skp` | a page of January 2024 |
| `nl-skv` | the channel list of January 2026 |
| `nl-trined` | the network ID without a smartcard, 1000; with one it is 2000. The page writes the symbol rate as "6.875 kbps" |
| `nl-ziggo` | the network ID depends on the kind of customer, so it is not written. An older guide (2015, 164 MHz) is out of date and not used. robots.txt disallows the page for automated requests, so no workflow reads it |
| `pl-intelly` | the values are those of Toya |
| `pl-koba` | the page asks for a scan with NIT on this frequency and gives no network ID. The symbol rate is 6952 |
| `pl-play` | the former UPC networks, one per voivodeship; Podlaskie and Warmińsko-Mazurskie are not on the page. It gives the frequency and the network ID. **The symbol rate 6900 and 256-QAM are not on it:** they are from the manual of the same module of 1 July 2024, which the page links. Another document of that day, for the free channels, has other frequencies (114 to 210 MHz) with the same network IDs; it is not used |
| `pl-promax` | 128-QAM on the start frequency |
| `pl-rtk` | the page of February 2013 also has a list of 14 frequencies. A newer page has another first frequency, so the list is old; only 682 MHz, the "middle frequency" for a scan, is used |
| `pl-telpol` | a notice of September 2026, about a change of frequencies |
| `pl-toya` | a document of 2017 that is still on the site |
| `ro-digi` | **an old guide:** the PDF is of March 2016, and the provider still links it |
| `si-telemach` | a guide of 2020 |

### Entered by hand

Seventeen of these feeds are in `curated/cables/start-values.json`, with the page of the provider. After a comparison set `checked` of the entry and
Seventeen of these are in `curated/cables/start-values.json`, with the page of the provider. After a comparison set `checked` of the entry and
write the feed. Without a name at the end the command writes all of them:

```
python3 -c "import json, sys; from collections import Counter; from dvbgen.official import network_feed, registry
text = open('curated/cables/start-values.json', encoding='utf-8').read(); days = {e['feed']: e['checked'] for e in json.loads(text)['networks']}
for name in sys.argv[1:] or days:
  s, day = registry.BY_NAME[name], days[name]
  network_feed.write('inputs/feeds/' + s.feed, s.parse(text, Counter()), s.name, s.delivery, day, source_fetched=day + 'T00:00:00Z', attribution=s.attribution, terms=s.terms)" dk-glenten
```

## Symbol rate from another source

A cable tuner needs a symbol rate, and these providers publish none. The terms and attribution of the feed say where it is from. For these
lines the symbol rate confirms nothing; the frequencies do.

- **NetCologne** (`de-netcologne`): from oe-alliance. No modulation. The document has one slip (K30 with 564 instead of 546 MHz); such a row
  stays in the feed with a status, not in the list. The imprint says nothing about re-use.
- **Kaisanet** (`fi-kaisanet`): 6875, from [a post on darkball.net](https://darkball.net/plex-fritzbox-6490-cable-ja-kaisanetin-kaapeli-tv) of
  10 December 2020 with the settings of this network up to 458 MHz. The post does not say where they come from, and **Kaisanet does not
  confirm them.** Those lines are read, without a modulation. 466 to 490 MHz are left out.
- **Türksat KabloTV** (Turkey, `tr-turksat`): 6900, from [a newspaper article](https://www.posta.com.tr/yasam/kablotvde-kanal-siralamasi-degisiyor-1375002)
  of 24 January 2018 with the settings for a search. **Türksat does not confirm it.** The frequencies and 256-QAM are on its own page.
- **Telekom Zuhause Kabel** (`de-telekom`), the cable television of housing companies: only the list of West has the values, "256QAM sowie 6,9
  MSymb./s" for all channels. Nord, Ost, Mitte and Süd get 6900 from it, without a modulation, because they are the same signal: of the
  about 400 programmes that West has too, 98.7 to 100 % are on the same frequency. The parser checks that at every run and refuses the feed
  below 95 %.
- **Vodafone** (`de-vodafone`): 6900, from the [page of the town of Waren](https://helpdesk.vodafonekabelforum.de/sendb/belegung-84.html) of 25
  December 2026, for every television channel. It has the same 27 channels, also with 64-QAM on 610 MHz only. A scan with a
  receiver in Hesse, in an [issue of oe-alliance](https://github.com/oe-alliance/oe-alliance-tuxbox-common/issues/138) of October 2026, agrees for 610 MHz.

## Austria and Åland

- **AiNet** (`at-ainet`): the network keeps the name of the open lists, AiNet Telekommunikations-Netzwerk. Three rows of the list of
  September 2026 have the channel of one frequency and the number of another. They are not read; other rows have those frequencies.
- **HiWay** (`at-hiway`): the lists of Kapfenberg and Frohnleiten have the same frequencies and values, so they are one network, with the
  name of the open lists. When they differ, the feed stops: then they need two names. The lists of Fölz and Vordernberg have other
  frequencies and no symbol rate or network ID, so they are not used. The [imprint](https://www.hiway.at/impressum-2.html) calls the
  content free to use.
- **kabelplus** (`at-kabelplus`): the television table. The network keeps the name of the open lists, Kabelsignal Austria.
- **KarrerNet** (`at-karrernet`): the document of January 2025. 554 MHz is reserved, without programmes, so it stays in the feed with a
  status. The imprint asks for written consent before texts and works are reused; only facts are taken.
- **RKM Mölltal** (`at-rkm`): the PDF leaves the programmes of Sky out, so a frequency with only those is not in it. The imprint says nothing
  about re-use.
- **Salzburg AG** (`at-salzburgag`): valid for Tennengau and the city of Salzburg, as the page says.
- **Ålcom** (`ax-alcom`): two multiplexes (346 and 354 MHz) have no programmes on the page.

## Germany

- **Barmstedt** (`de-barmstedt`), **Stadtwerke Engen** (`de-engen`): every frequency, with its values. The [imprint of
  Engen](https://www.stadtwerke-engen.de/impressum) forbids copying the content for commercial purposes.
- **Dachau CityCom** (`de-dachau`): the frequencies of the programmes of Sky are not in it. The
  [imprint](https://www.dachau-citycom.de/impressum) forbids copying the content for commercial purposes.
- **Dittersdorf** (`de-dittersdorf`), entered by hand in `curated/cables/de-dittersdorf.json`. Left out: the channels marked as free, analogue
  television, the test cameras and radio. The address has the month of the edition: look for a newer one on the page
  [Kanäle](https://www.antennengemeinschaft-dittersdorf.de/kanaele.htm). Then
  [write the feed](cables-terrestrial-by-hand.md#writing-a-feed).
- **GAG Burgstädt** (`de-burgstaedt`): only the list for Lunzenau. That of the town of Burgstädt is not read yet. Two channels are marked
  "Testkanal": they have programmes, but the provider does not promise their reception. They are in the list. The
  [imprint](https://gag-burgstaedt.de/impressum) allows copies only for personal, non-commercial use.
- **Herzo Media** (`de-herzo`): a frequency with free and encrypted programmes is there twice, with the same values. The imprint did not
  answer, so the terms are not known.
- **Hohenmölsen** (`de-hohenmoelsen`): the reader was made with the edition of October 2025. The front page now links that of September 2026. A
  frequency that is "reserviert" is left out. The [imprint](https://www.antenne-hohenmoelsen.de/index.php/impressum) allows copies only for
  private use, and other use of its works only with consent.
- **komro** (`de-komro`): the document gives one set of values for the whole network (Rosenheim, Penzberg and Engelsberg). The network keeps
  the name of the open lists, komro Rosenheim, whose lines are of an older raster.
- **MDCC** (`de-mdcc`): the network is changing to another channel raster. The download page links the list of the new one; that of the old
  one is still kept up to date at its own address. So there are two networks, "MDCC Magdeburg" and "MDCC Magdeburg (old channel raster)".
  The lists do not say which streets have which. When MDCC takes the old list away, the feed stops: then take it out of the parser.
- **Oschatz** (`de-oschatz`): the tables are next to each other, so a frequency takes the values at the head of its own column.
- **PŸUR** (`de-pyur`): only the upgraded backbone network. The list of Berlin has the same frequencies and is not read. TSIDs are left out:
  some frequencies carry other regional streams in other places. The [legal notice](https://www.pyur.com/privat/rechtliche-hinweise) says
  that the content is under copyright law.
- **RFT kabel** (`de-rftkabel`): Brandenburg an der Havel, Potsdam and the other towns the document names.
- **R-KOM** (`de-rkom`): Regensburg, Straubing, and Deggendorf with Plattling. A channel marked "frei" is left out, also where it still has a
  modulation.
- **SAT-Kabel** (`de-satkabel`): seven places, each with its own frequencies. Some channels have the symbol rate 6111 or 6875. The channels
  marked "Testkanal" are in the lists, as those of GAG Burgstädt. The lists of Göritzhain, Laußnitz and Ottendorf-Okrilla are not read yet. The
  [imprint](https://sat-kabel.de/impressum/) allows copies only for private use, and other use of its works only with consent.
- **S+K ServiceKabel** (`de-servicekabel`), Halle: not the same company as SAT-Kabel. The frequencies are on more than one raster. The
  [imprint](https://www.servicekabel.de/impressum) forbids the use of its texts and graphics in other publications without consent.
- **Telekom Zuhause Kabel** (`de-telekom`): five networks, because 370 and 386 MHz, with local programmes, are not in every region. The lists of
  December 2026 are of June 2025 (Nord, Süd) and August 2026.
- **Vodafone** (`de-vodafone`): **not from Vodafone.** The Vodafone-Kabel-Helpdesk is a site of volunteers without a connection with the
  company. No page of Vodafone with frequencies was found. The whole network went to one plan from July 2025 to June 2026; this is that plan.
  The [imprint](https://helpdesk.vodafonekabelforum.de/wiki/Impressum) wants consent for the use of texts and pictures.
  - Every year has a page of its own: look for that of the new year and change the address in the parser.
  - The list is called "Vodafone Deutschland", because Czechia has a "Vodafone" too.
  - Older lists of this network, such as Unitymedia and Kabel Deutschland, have frequencies of before the change. They
    [are part of this list now](../how-it-works/cables-terrestrial-regions.md#joined-providers).
- **wilhelm.tel** (`de-wilhelmtel`): says "QAM" without a number, so no modulation. The open lists have the provider under its former name
  WTNET, mostly 1 MHz beside the frequencies of today, so it is a network of its own.

## Finland and Estonia

- **Elisa** (`fi-elisa`): one multiplex (354 MHz) has no programmes on the page. The open list has more frequencies; those stay. The terms of
  the site are about its services.
- **Elisa in Estonia** (`ee-elisa`): the service "Klassik", one of the older television services of the provider.
- **Lounea** (`fi-lounea`): per area, which is a list of towns, every multiplex with its values.
- **MPY** (`fi-mpy`): the last page has empty headings of bundles that are on the first one.
- **Telia** (`fi-telia`): every channel bundle of its own network.

## Netherlands

The values of DELTA, Kabelnoord and Ziggo in use were taken over on 29 December 2026. Compare them once more with the pages, and then set
`checked`.

- **DELTA** (`nl-delta`): also the former networks of Caiway, Cogas (Twente) and REKAM (Gouda). The disclaimer forbids copying, and storing in a
  database, without consent; only facts are taken.
  - "DELTA" without a place is the list with every possible channel.
  - Of the old names, "Caiway 2249/2257/2273/3667/6536/7244" is now five networks, so it leads to the list of the whole country.
    "Caiway 2000" is Hendrik-Ido-Ambacht; Albrandswaard has the same values with another network ID.
  - The network of Oss has ten places. They are in `places`; "Apperter" is how the page writes it.
  - Harderwijk is there twice: as DELTA and as CAI Harderwijk, with the same values.
- **Kabelnoord** (`nl-kabelnoord`): the disclaimer forbids copying any part of the site without consent; only facts are taken.
- **Ziggo, channels in use** (`nl-ziggoinuse`): **not from Ziggo, and not confirmed by it.** A member of a forum wrote these 27 frequencies down
  on 22 and 23 July 2025, during the change of the network. They are in `curated/cables/nl-ziggo-in-use.json`. To write the feed:
  [Writing a feed](cables-terrestrial-by-hand.md#writing-a-feed).
  - 474 MHz is there twice: with 6900 in the former network of UPC and with 6875 in that of Ziggo.
  - The area of Arnhem was not in the planning of the change, so it may have other frequencies.
  - The long list "Ziggo", with every possible channel, stays for who misses a channel.

## Other countries

- **VOO, Namur** (Belgium, `be-voonamur`): **not from VOO, not confirmed by it, and old.** A member of a forum gave these 23 frequencies on
  9 January 2020 for the network near Namur. They are in `curated/cables/be-voo-namur.json`. In February 2022 frequencies changed in the
  area of Brussels; whether Namur changed too is not known. The long list "VOO-Belgium" stays for who misses a channel.
- **Vodafone, Valencia** (Spain, `es-vodafonevalencia`): **not from Vodafone, and not confirmed by it.** A member of a forum scanned the cable
  in Burjassot, near Valencia, with a meter on 26 August 2026: 17 frequencies. They are in `curated/cables/es-vodafone-valencia.json`. To
  write the feed: [Writing a feed](cables-terrestrial-by-hand.md#writing-a-feed). Other cities may have other frequencies.
- **Quickline** (Switzerland, `ch-quickline`): two documents. The lists of the partner networks have every frequency but no symbol rate. The
  [page about television without a box](https://www.quickline.ch/hilfe/tv/tv-ohne-box) links the parameters of every network: start
  frequency, symbol rate and network ID, in an edition of March 2022. The two are joined by the
  network ID and the name, because several networks share the IDs 555 and 556. Energie Seeland is now Evolon Region Lyss, and GA Buchsi is
  GA Herzogenbuchsee. The site has no terms of use; the general terms are about its services.
- **IDC** (Moldova, `md-idc`): the table for a television with its own tuner, partly in MHz and partly in kHz. **An old document:** the PDF
  is of January 2015. The provider still links it, for homes on its fibre network.
- **Dorfnetz** (Liechtenstein, `li-dorfnetz`): the frequency of every channel; the network ID, modulation and symbol rate are given once.
- **Maxnet** (Kharkiv, `ua-maxnet`): the six frequencies for manual tuning. The page also gives 514 MHz as the first frequency of a scan; it
  is not in that list, so it is no line.
- **Telekabel** (North Macedonia, `mk-telekabel`): per town the multiplexes between "ДИГИТАЛНИ" and "АНАЛОГНИ", with the values and the Arena
  frequencies of the [page of the premium channels](https://telekabel.com.mk/premium-kanali/). That page writes kHz as "Hz". Prilep and
  Negotino are only there.
- **Stella** (Poland, `pl-stella`): the list has a number "TS" per frequency. The document does not say that it is the transport stream ID, so it
  is not taken as one.
- **Grodziska Spółdzielnia Mieszkaniowa** (Poland, `pl-grodzisk`): a housing cooperative with its own cable network. The page has no network
  ID and does not name the town.
- **ZW Media** (Zduńska Wola, `pl-zwmedia`): the site asks to name ZW Media, Zduńska Wola. The network also has DVB-T channels on its cable;
  they are no lines of `cables.xml`.

## Not used

Looked at in December 2026, and not read.

| Country | Provider | Why not |
|---|---|---|
| AT | LIWEST | no symbol rate |
| CH | GGA Pratteln | terms: no passing on of data without consent |
| CH | WWZ (Zug) | only a start frequency, in the parameters of Quickline of 2022, and no list of its frequencies |
| DE | [M-net](https://www.m-net.de/fileadmin/0_Allgemein/9_Hilfe_Service/Dokumente/Aktuell/M-net_Senderliste_Muenchen.pdf) (Munich) | no symbol rate: the fields "QAM" and "Symbol Rate" of the PDF are empty |
| DE | [Stadtwerke Eutin](https://www.stadtwerke-eutin.de/de/Downloads/Frequenzbelegungstabelle-Fernsehen.pdf) | no symbol rate or modulation |
| DE | [WOBCOM](https://www.wobcom.de/wp-content/uploads/WOBCOM-Kabel-TV-Senderliste.pdf) (Wolfsburg) | no symbol rate or modulation |
| FR | Vialis (Colmar, Rosace, Val d'Argent) | no official page with the scan settings found |
| HU | Vonyarcabel (Vonyarcvashegy) | the page with its scan settings is gone (HTTP 404) |
| MT | [Melita](https://www.melita.com/help/television/cam-card/cam-card-general-information/) | the only symbol rate it gives is 6857, no usual value and possibly a slip |
| BE | IN.DI (Integan) | part of Telenet; its list in dtv-scan-tables is of 2007 |
| BE | Telenet, VOO | no page of the provider with all frequencies found; the start frequencies are used, and for VOO also a list of a forum |
| NL | Breedband Helmond | probably old: 474 MHz, while TriNed is now in Helmond, on 304 MHz |
| NL | [KPN](https://mediamagazine.nl/geen-analoge-televisie-en-dvb-c-meer-via-kpns-glasvezel/) (Glashart) | KPN planned the end of DVB-C on this fibre network for 2019 (article of October 2018) |
| NL | Kabeltex (Texel) | ended on 1 December 2026 |
| NL | Recreatieoord Hoek van Holland | no modulation |
| NL | holiday parks and camp sites | a network of one park, or old values of Ziggo |
| PL | TVKG | no official page found |
| PL | Bart-Sat, Echostar, GVT, ISKO, Tel-Kab, Telsat.tv, TK Chopin, TTUKST, TVK Toruń, TVK-NET, TVKG, Vectra in Toruń | only the first and last frequency of a full scan. Nothing says that the first one is in use or has the network information |
| PL | Eltronik | a first frequency, as the row above it |
| PL | Inea | a frequency and network ID, but no symbol rate or modulation |
| PL | Multimedia Polska, Vectra | no start frequency, except the range for Toruń |
| PL | Netia | no sign of a DVB-C network found |
| PL | Ostrowski (Zielona Góra) | its [guide](http://www.ostrowski.pl/upload/dokumenty/instrukcja_wyszukiwania_kanalow_cyfrowych.pdf) has a start frequency; not read yet |
| PL | TVK SM Lubartów | the page gives two different sets of frequencies |
| PL | WTVK (Poznań) | every frequency for two areas, but no symbol rate, modulation or network ID |
| SE | Sappa | the site answers a script with HTTP 403, also for robots.txt |
| SK | [Slovanet](https://www.slovanet.net/pomoc-a-podpora/navody-a-postupy/), channel grid per town | the [terms of the site](https://www.slovanet.net/pravne-informacie/): personal, non-commercial use only, no copying without written consent. The ten DVB-C towns have no symbol rate; the other nine use DVB-T on the cable |
