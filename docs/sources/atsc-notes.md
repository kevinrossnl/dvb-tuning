# ATSC: notes per source

What is read for `atsc.xml`, and what was found in other countries. How the lists are made: [ATSC](../how-it-works/atsc.md), also for the
United States. Every feed: [Feeds](cables-terrestrial-feeds.md#atsc). URL, terms and attribution: [Attribution](attribution-atsc.md).

## CA: ISED

The regulator publishes its licences as a data extract, one zip per service, made anew every month. Only the one of the broadcast service is
read: a CSV file without a header line. The columns are in the field description on the same host. `www.ic.gc.ca` allows it in its robots.txt.

- **Taken:** television stations (class BT) with the digital emission 6M00C7W that are operational, on the channel they transmit on, as one
  list per province or territory. Names and addresses of licensees are not stored.
- **Only in the feed, with a status:** analogue stations (NTSC) and auxiliary transmitters.
- **No list:** Yukon has only an analogue station and Nunavut none.
- The [technical data files](https://ised-isde.canada.ca/site/spectrum-management-system/en/node/38) of ISED have the same channels. They are
  not used: that site allows reproduction only for non-commercial purposes, and the data set has an open licence.

## MX: INE

The electoral institute INE keeps the national catalogue of radio and television stations, because every station must broadcast the time of
the State. Its page links an XLSX file per year, and changes are approved every month. robots.txt allows the page and the files, but the file
answers HTTP 403 to a program, so the maintainers deliver the feed.

- **Taken:** the file has a sheet per state with the stations that are received there: those of the state and those of its neighbours that
  reach it. The list is that sheet, every channel of a digital station (call sign with -TDT) once. No place receives all of it.
- **Only in the feed, with a status:** analogue stations (-TV) and channels above 36, which television has left.
- **Two sheets are not of a state:** the metropolitan areas of La Laguna and the Valley of Mexico. Every station on them is on the sheets of
  the states too. The parser checks that: a station that is only on such a sheet refuses the file.
- Some programmes have no virtual channel yet ("S/D"). Such a station may not be on the air; the file does not say so, so it is in the list.

## BS: URCA

`curated/atsc/plan.json` has "Bahamas: all possible channels", 2 to 36 and 38 to 51. **A weak source: bands, no transmitters.** The regulator
has no list of stations with their channels, so the list has every channel of the bands for broadcasting in its
[National Spectrum Plan 2026-2029](https://urcabahamas.bs/wp-content/uploads/2026/05/National-Spectrum-Plan-2026-2029-ECS-04-2026-6May2026.pdf):

| Band | Channels |
|---|---|
| 54 to 72 and 76 to 88 MHz | 2 to 4 and 5 to 6 |
| 174 to 216 MHz | 7 to 13 |
| 470 to 608 MHz | 14 to 36 |
| 614 to 698 MHz | 38 to 51 |

- **ATSC:** section 4.6 of the plan, and the
  [guidelines on the digital transition](https://urcabahamas.bs/wp-content/uploads/2019/12/Guidelines-for-Digital-TRANSITION_FINAL.pdf) of 2019,
  which give the same bands. That a band is used in the 6 MHz channels of North America follows from the standard; the documents do not say
  it. They name no version of ATSC, and enigma2 can not receive ATSC 3.0.
- **Left out:** channel 37 (radio astronomy) and 806 to 890 MHz, which is above the television channels of North America.
- The [register of licensees](https://urcabahamas.bs/wp-content/uploads/2026/06/Public-Register-of-Individual-and-Registered-Class-Licensees-3-June-2026.pdf)
  has one television frequency, in channel 13. No feed is made of it: the site says "All Rights Reserved", and one line does not say that no
  other channel is on air.

## DO: INDOTEL

`curated/atsc/plan.json` has "Dominican Republic: all possible channels", 2 to 51. The
[transition plan](https://indotel.gob.do/wp-content/uploads/2024/09/PLAN-DE-TRANSICION-A-LA-TELEVISION-TERRESTRE-DIGITAL-MODIFICADO-RES.-NUM.-008-2024-Y-087-2024-Y-133-2024.pdf)
of the regulator uses ATSC 1.0 on channels 2 to 13 and 14 to 51 (article 4.3.3).

Its annex A gives every station a final channel. They are no list of their own yet: they count from the end of analogue television, and until
then a station can send on a test channel. That end was moved to
[a day in 2026](https://zolfm.com/noticia/indotel-confirma-television-analogica-llegara-a-su-fin-en-2026-con-el-apagon-tecnologico), and no report
that it came was found on 2026-12-23. When it has, the list can become the channels of annex A.

## Other countries

Countries with ATSC 1.0 that have no list, looked for on 2026-12-26. None has an official list of stations with their channels that says the
system too.

| Country | Found |
|---|---|
| Haiti | the [plan of CONATEL](https://conatel.gouv.ht/sites/default/files/Transition%20tnt_plan%20strategique_v_17_aout_2016.pdf.pdf) (a draft of August 2016): ATSC, numbers of channels per zone, no channel per station |
| Cayman Islands | [OfReg, TV broadcasting stations](https://www.ofreg.ky/ict/tv-broadcasting-stations): channels 21, 24, 27 and 30, without a system, so ATSC or still analogue is not known. The page is not current: it has channels of a station that [closed in 2019](https://www.caymancompass.com/2019/08/29/updated-final-broadcast-for-cayman-27/) |
| Suriname | the [table of the ITU](https://www.itu.int/net4/ITU-D/CDS/DSO2019/iframe_Summary.asp) (2019) gives both ATSC and DVB-T2; the page of the regulator names no system and no channel |
| Caribbean | the [coordination agreement](https://ctu.int/wp-content/uploads/2025/09/CAC_multilateral_agreement-Final.pdf) of September 2018 has channels per site: assignable ones, no stations on air, and it does not name the system |
| Jamaica, Trinidad and Tobago | ATSC 3.0, which enigma2 does not know |
| South Korea | [data.go.kr](https://www.data.go.kr/data/15164116/fileData.do) has lists of radio stations and [numbers of stations per region](https://www.data.go.kr/data/15173342/fileData.do); no list of television transmitters with a channel found |
