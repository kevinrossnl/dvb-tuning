# Cable and terrestrial: values and band limits

The rules for single values in `cables.xml` and `terrestrial.xml`, and the lines that leave because the channel is no longer in
use. The start page is [Cable and terrestrial](cables-terrestrial.md).

## DVB-T or DVB-T2

Many countries changed to DVB-T2, but the open lists are often years old. A scan with the wrong system finds nothing. With
"DVB-T or T2" enigma2 tries both.

So in a list of a whole country a line says DVB-T or DVB-T2 only when one of these confirms it (`dvbgen/list_systems.py`):

- an official feed gives that system for the channel in that country;
- a receiver has a lock with that system;
- a maintainer corrected it.

Otherwise the line becomes "DVB-T or T2", with the bandwidth and without modulation, code rates, guard interval, transmission
mode and hierarchy. Lines that are then the same become one line. No frequency is lost.

**A PLP other than 0 stays.** "DVB-T or T2" asks for PLP 0. So a DVB-T2 line with another PLP stays next to it, one line per
PLP. enigma2 scans them apart.

**Not changed:** a single region keeps the values of its sources, except in Greece, which is changing to DVB-T2, and in Iran,
which has both next to each other. Countries with another standard are not touched. Other formats have no value "DVB-T or T2" and write a
line for each system.

## A line without a PLP

A line of dtv-scan-tables often gives no PLP. That is no vote for PLP 0. Such a line joins the line of another source on the
same channel, when the other sources give exactly one PLP there (`join_plp` in `dvbgen/networks.py`). "506 MHz PLP 1" and
"506 MHz" then become one line with PLP 1.

It stays apart when the other sources give two PLPs, or when its own source gives a PLP on that channel. Two stated PLPs on one
frequency are always two lines. In the enigma2 lists every line has a PLP, because enigma2 reads a missing one as 0.

## Cable FEC

The output has `fec_inner="0"` (auto) where the lists of the images have 9 and dtv-scan-tables has `NONE`.

- DVB-C has no inner code rate (EN 300 429). enigma2 tunes "auto" and "none" in the same way.
- The 9 in the oe-alliance and OpenPLi lists means auto. It is `FEC_AUTO` in the Linux DVB API, with which those lists were made.
  In enigma2 of today 9 means 9/10, a rate that DVB-C does not have.

So both are read as auto (`cable_fec` in `dvbgen/model.py`), and the reports show no false conflicts. Every other value stays. A 9
in a receiver scan stays too: there it is what the network information said.

## Band limits

The band above 694 MHz went to mobile networks in the EU/EEA, the United Kingdom and Switzerland
([Decision (EU) 2017/899](https://eur-lex.europa.eu/eli/dec/2017/899/oj)). A scan of an old line there finds nothing.

After the vote a terrestrial line above the limit of its country is left out. A line of the previous list leaves through the
[retention](retention.md). A line stays when an official feed of that country has it in the same region, within 1 MHz. The feed
does not need to vote for that.

The limits are in `curated/terrestrial/band-limits.json` (`dvbgen/bandlimits.py`):

- `groups` has one limit for several countries, with the date and the reference;
- `countries` has the limit of one country, with its own reference, also instead of that of a group. Outside Europe these are Australia, Kenya,
  South Africa, Uganda and Vietnam. `"limit_mhz": null` means no limit.

The page of the country in `reports/terrestrial/` has the lines that left, under "Not in the list". `reports/terrestrial.md` counts them and
names the ones a feed keeps. In a country without a limit, such as Ukraine, the lines above 694 MHz are only counted.

## Channels no longer in use

Some countries ended nearly all of their terrestrial television, or every channel in use is known. The open lists still have the
old channels. `in_use` in the same file has the frequencies such a country still uses, with the reference. Belgium, for example, has only 642 MHz,
and Switzerland 554 and 578 MHz. Every country: [the readable page](../../curated/terrestrial/band-limits.md).

**What leaves:** a line that only the open lists give, on another frequency or in a region where an official feed does not have it.
It leaves through the retention and can not come back from an open list.

**What stays:** a line of a receiver, an official feed or a correction, because that is newer. Cable is not touched.

The scan list of such a country leaves too when an official feed has its channels. A tuner set to a region that is gone gets the
list of the whole country from the plugin. Without such a list the plugin changes nothing and says so
([Region choice](../plugin/region-choice.md)).

The page of the country in `reports/terrestrial/` has the lines, under "Not in the list".

## Channel plan

A line that only an open list gives leaves the same way when no TV channel of the country has its frequency
(`dvbgen/official/channelplan.py`). Such a line is often from a cable network, or a typing error. Examples: 306 MHz in
Slovakia, 709.25 MHz in Australia, and 122 to 466 MHz in Spain. A line of a receiver, an official feed or a correction stays.
Scan lists are not touched.

## Countries with another television system

enigma2 has only DVB-T and DVB-T2 for an aerial (`system` in `terrestrial.xml`). A DVB-T tuner receives nothing from another system. So a
country with such a system has no list, also not in the other formats:

| Country | System | Source |
|---|---|---|
| Brazil | ISDB-T, 6 MHz channels | [Decree 5.820 of 2006](https://www2.camara.leg.br/legin/fed/decret/2006/decreto-5820-29-junho-2006-544100-normaatualizada-pe.pdf), articles 5 and 7 |
| China | DTMB | standard GB 20600-2006, [as the DVB Project reported](https://dvb.org/?p=16094) |
| Hong Kong | DTMB | [decision of the Telecommunications Authority of 4 June 2007](https://www.info.gov.hk/gia/general/200706/04/P200706040186.htm) |

These countries have a `system` under `in_use` in `band-limits.json`. The lines of the open lists leave through the retention. A line a
receiver has a lock on would stay. The old names are in the [table of old and new names](cables-terrestrial-regions.md#old-and-new-names)
as `dropped`, without a list to go to, so a client changes nothing. The cable list of Brazil stays: that is DVB-C.
