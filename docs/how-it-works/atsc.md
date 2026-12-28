# ATSC (atsc.xml)

Every run also writes `atsc.xml`, the list enigma2 uses for two kinds of tuners:

- **ATSC**: United States, Canada, Bahamas, Dominican Republic, Mexico and South Korea;
- **cable with QAM-B** (DVB-C Annex B) in North America.

On the box the user chooses one list per tuner. The scan finds what is there.

Code: `dvbgen/sources/atsc.py`, and `AtscRules` in `dvbgen/combine.py`. Tests: `tests/generator/test_atsc.py`.

## What is in it

The file has lists of channels to scan. Only the lists per state of the US and Mexico and per province of Canada come from a list of stations.

| List | Channels | Source |
|---|---|---|
| "`<Country>`: all channels, scan list" | every channel terrestrial television may use in the country, 8VSB | `curated/atsc/plan.json`, each country with its reference; for the US also dtv-scan-tables |
| "North America: cable Standard / HRC / IRC, scan list (QAM256)" | the three channel rasters of cable (EIA-542) | dtv-scan-tables |
| "South Korea: cable, scan list (8VSB)" | cable networks that pass 8VSB on | dtv-scan-tables |
| "United States: `<State>`, stations" | the channels with a licensed station in the state, also of low power stations and translators | the FCC, see [The lists per state](#the-lists-per-state) |
| "Canada: `<Province>`, stations" | the channels with a licensed digital station in the province | ISED, see [Canada](#canada-the-lists-per-province) |
| "Mexico: `<State>`, receivable channels" | the physical channels of the digital stations received in the state | INE, see [Mexico](#mexico-the-lists-per-state) |

### The channels of the plan

| Country | Channels |
|---|---|
| US, Canada, Mexico | 2 to 36 |
| South Korea | 14 to 51 |
| Dominican Republic | 2 to 51 ([why](../sources/atsc-notes.md#do-indotel)) |
| Bahamas | 2 to 51 without 37 ([why](../sources/atsc-notes.md#bs-urca)) |

- **Channel 37** is reserved for radio astronomy. When another list of all channels has a line on it, that line is left out.
- **South Korea.** The reference is a report on the regulator's committee, not the regulator's own plan.

### City files of dtv-scan-tables

They have no list of their own. The list of the state or province has their channels and comes from the regulator. The report names them.

Five were in `atsc.xml` before. Choose the list of the state instead:

| List of before | List of now |
|---|---|
| "United States: Boise (ID)" | "United States: Idaho, stations" |
| "United States: Mountain View (CA)", "United States: San Jose (CA)", "United States: SF Bay Area (CA)" | "United States: California, stations" |
| "United States: Seattle (WA)" | "United States: Washington, stations" |

On a box where one of the five is set in a tuner, a new `atsc.xml` is not installed until another list is chosen ([On the box](#on-the-box)).

### ATSC 3.0

It is not in the file: enigma2 has no value for it. The report says so, and names the channels that are left out of the lists per state for it.

### Votes and removal

These are the same as [for cable and terrestrial](cables-terrestrial.md): an open list is enough for a line, the values are voted, and a line that
leaves stays for `REMOVE_AFTER_DAYS` days.

There are no lists per country in `index.json`, because the file is only about 150 KB. Receivers do not upload ATSC.

## The format

enigma2 reads `/etc/enigma2/atsc.xml`, else `/etc/tuxbox/atsc.xml`. The code is `eDVBDB::readATSC` in `lib/dvb/db.cpp`, the same in OpenATV and
OpenPLi. The port of it is `read_atsc` in `dvbgen/formats/enigma2.py`.

```xml
<locations>
	<atsc name="United States: all channels, scan list" flags="1">
		<transponder frequency="57000000" modulation="6" />
	</atsc>
	<atsc name="North America: cable HRC, scan list (QAM256)" flags="1">
		<transponder frequency="55752700" modulation="5" system="1" />
	</atsc>
</locations>
```

| Attribute | Values |
|---|---|
| `frequency` | Hz, the centre of the channel |
| `modulation` | 0 auto, 1 QAM16, 2 QAM32, 3 QAM64, 4 QAM128, 5 QAM256, 6 8VSB, 7 16VSB; always written |
| `system` | 0 ATSC (left out), 1 DVB-C Annex B. enigma2 only gives a line to a tuner that has its system |
| `inversion` | 2 unknown (left out) |

- The root is `<locations>`, as in `terrestrial.xml`; the elements `<atsc>` tell them apart (`networkxml.delivery_of`).
- enigma2 reads no `countrycode` here, so none is written. The country of a list is the start of its name, up to the
  colon.

## On the box

The plugin, `channel-lists-update.sh` and the lite plugin install `atsc.xml` only on a box with a tuner for it; every other
box does not download it and never hears of it.

- **Which tuner:** a `Type:` or `Mode n:` line in `/proc/bus/nim_sockets` with `ATSC` (8VSB), or with QAM-B cable in one of the ways a driver may
  write it (`J83B`, `DVB-C ANNEX B`, `QAM-B`).
- **A cable tuner whose driver can do both** says only `DVB-C` there. It counts once ATSC is switched on for it in the tuner setup of enigma2, which leaves
  it off by itself.
- **Always the whole file:** there are no lists per country to choose. The user picks the list per tuner in the tuner
  setup of enigma2.
- **The list set in a tuner stays:** enigma2 keeps it by name and would silently take the first list of the file when that
  name is gone. A new file without it is not installed.
- The checks against `SHA256SUMS`, the backup, restore, "what's new" and the one GUI restart are those of `terrestrial.xml`
  ([updating-the-lists.md](../plugin/updating-the-lists.md#atscxml)). The clients for Neutrino, VDR and TVHeadend do not
  handle it.

**Not tested with a real tuner:** the test farm has none for ATSC or QAM-B. The tuner lines come from the code of enigma2,
and the clients ran with made-up ones.

## The lists per state

"United States: `<State>`, stations" has the channels on which a state has a licensed station. Low power stations and translators count too. A
translator is a small transmitter that repeats another station.

There are 56 lists: the states, the federal district, Puerto Rico, the Virgin Islands, Guam, American Samoa and the Northern Mariana Islands. The last
two have only low power stations, which the second feed gives. The first feed may have no station there, without an error.

Code: `dvbgen/official/stationlists.py` (`usstates.py`) and `dvbgen/official/parsers/atsc_us_fcc.py`. Tests: `tests/official/test_us_fcc.py`.

Two feeds fill the same lists, each channel once:

| Feed | From | Has | Read |
|---|---|---|---|
| `atsc/us-fcc.json` | the [API of the public inspection files](https://publicfiles.fcc.gov/developer) of the FCC | full-power and Class A stations | weekly by the workflow, 57 requests |
| `atsc/us-fcctvq.json` | the [TV Query](https://www.fcc.gov/media/television/tv-query) of the FCC | also low power stations and translators, and which stations send ATSC 3.0 | delivered by the maintainers; read on 2026-12-26: 1534 channels in 56 lists |

The first feed alone gives 1184 channels; the second one has these too, without the seven with only ATSC 3.0, and adds 357.

**A list is for a whole state**, and a box receives a part of it. The small transmitters fill the band: 11 lists have all 35 channels, and 23 have 33 or
more. In such a state the list is hardly shorter than "United States: all channels, scan list", which stays the choice for a complete scan. The
shortest lists have one channel (Northern Mariana Islands) and two (American Samoa).

- **ATSC 3.0.** The TV Query marks the stations that send ATSC 3.0, the API does not. A channel is not in the list when every licensed station of the
  state on it has the mark, although the API gives it as any other channel. With one station without the mark it stays.
- **The channels left out for ATSC 3.0** on 2026-12-26: Connecticut 33, District of Columbia 33, Illinois 6 and 11, Kentucky 8 and 22,
  Massachusetts 27 and Virginia 8. A line that was in the list leaves after `REMOVE_AFTER_DAYS` days, like any other.
- **The channel in use.** The first answer of the API (all stations) has a frequency, but for more than a quarter of the
  stations it is an old one or none. The channel comes from the search per state; the first answer checks that no station is missing.
- **Not in the lists:** silent stations and radio stations the API lists as television. They stay in the feed with a status when they
  have a channel (`left-out.json`).
- **Channel 6.** The API names 14 low power stations with analogue radio there, which
  [must send ATSC 3.0](https://www.govinfo.gov/content/pkg/FR-2023-08-29/html/2023-17414.htm). It does not know the other low power stations on
  that channel, so it does not decide. The channel is in a list when the TV Query has a station without the mark. A scan can find nothing there.
- **No personal data:** the answers have contact persons; only the call sign, state, service, status and channel are kept.
- **A feed counts from its first whole delivery on.** Without a lower limit in `dvbgen/official/guard-baseline.json` a feed of these
  lists is only reported, and its ATSC 3.0 marks do not count.
- **A missing or half feed takes nothing away.** A round of the API that is not whole is refused, and the feed of before stays.

No line of a state leaves in the run that makes the lists while a feed with an entry in `dvbgen/official/guard-baseline.json`:

- is missing;
- has fewer states than that entry, or more than 15 % fewer lines;
- or did not vote.

The report says so.

**The second feed** is in the format of `dvbgen/official/network_feed.py`, with `delivery` `atsc`. One line per channel per state:

```json
{"delivery": "atsc", "network": "US-ohiostations", "name": "United States: Ohio, stations", "frequency_hz": 575000000, "modulation": 6, "system": 0}
```

`usstates.line(state, channel)` makes such a line and `usstates.problems(lines)` checks a feed. A channel with only ATSC 3.0
stations gets `"status": "unsupported"`, one with only silent stations `"status": "inactive"`.

**Sources a program may not read** (robots.txt of every host read on 2026-12-22): the
[LMS database files](https://catalog.data.gov/dataset/lms-public-database-files) (`enterpriseefiling.fcc.gov`: the whole host is
disallowed), the TV Query on `www.fcc.gov` (HTTP 403) and on `transition.fcc.gov` (`/fcc-bin/` is disallowed).

## Canada: the lists per province

"Canada: `<Province>`, stations" has the channels on which a province has a digital station in operation: 143 channels in 11 lists.

- **The feed** is `atsc/ca-ised.json`, from the open data of the regulator ISED. The workflow asks for it at most once a week: one file, that is made
  anew every month.
- **What is read, and why Yukon and Nunavut have no list:** [notes about ISED](../sources/atsc-notes.md#ca-ised).
- **The rules are those of the US.** Low power stations and relays are in it. A feed that is missing or half takes nothing away; only the lists of its
  own country are held.
- **ATSC 3.0:** the extract does not say which stations send it.

Code: `dvbgen/official/stationlists.py` and `dvbgen/official/parsers/atsc_ca_ised.py`. Tests: `tests/official/test_ca_ised.py`.

## Mexico: the lists per state

"Mexico: `<State>`, receivable channels" has the channels of the digital stations that are received in a state, also those of its neighbours. It has
another name than the lists of the US and Canada because it is something else: those have the stations that are in the state.

- **The feed** is `atsc/mx-ine.json`, from the national catalogue of the electoral institute INE. The maintainers deliver it: 816 channels in 32 lists
  (edition of 14 November 2026).
- **What is read, and why two metropolitan areas have no list:** [notes about INE](../sources/atsc-notes.md#mx-ine).
- **Further the rules are those of the US.**

Code: `dvbgen/official/stationlists.py` and `dvbgen/official/parsers/atsc_mx_ine.py`. Tests: `tests/official/test_mx_ine.py`.

## The menu on the box

enigma2 shows the lists of the file in one setting, "ATSC provider". The left and right keys go through
them one by one; OK opens them as a list with pages (`keyMenu` in OpenATV, `keySelection` in OpenPLi). The states stand
together, in alphabetical order, and so do the provinces. Read in the code, not tried on a box.
