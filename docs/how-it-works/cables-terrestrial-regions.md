# Cable and terrestrial: regions and their names

How `terrestrial.xml` is divided into regions, and how a box finds its region again when a name changes. The start page is
[Cable and terrestrial](cables-terrestrial.md).

## Regions per country

An official source often lists every transmitter site; for the United Kingdom about 1170, most of them small. That is too many
to choose from. So a country with an official feed gets up to three kinds of regions (`dvbgen/regions.py`):

| Kind | Name in the list | What is in it |
|---|---|---|
| country list | `<Country>: channels in use` | every line of the sites, one per frequency and PLP |
| area list | `<Country>: <area>, all sites` | the same for the sites of one area, such as a county or province |
| main station | the name the source gives | one large site |

- **A blind scan from the country list** finds every multiplex of the country.
- **A small site** has no region of its own. Its lines are in the lists above.
- **A value the sites do not agree on** is "auto" in a country or area list. DVB-T and DVB-T2 on one frequency become
  "DVB-T or T2".
- For Italy and France the source is a frequency plan, so "in use" means planned there.

The per-site lines stay in `sources/terrestrial/<feed>.xml`. In `provenance/terrestrial/<country>.json` a line of a country or area list
names its sites.

### The settings

`curated/terrestrial/regions.json` has every country with an official feed:

| Key | Meaning |
|---|---|
| `fold` | `true`: small sites go into the area and country lists. `false`: every site or region of the feed stays, next to the country list |
| `main_channels` | a site with at least this many channels in the feed is a main station; `null`: none by count |
| `areas` (per country) | `feed`: the source gives the area. `map`: only the maintainers give it. `null`: the source has no areas |
| `main`, `relay` | sites that are, or are not, a main station whatever their number of channels |
| `areas` (of the file) | the area of a site, by hand. A list of areas is for a region that is an area itself: its channels are in the list of each of them |
| `same` | a region that is the same site as another region under another name; its lines go to that region |

An area list with nothing more than a region of the same name that has such a list of areas is not made: that region is the list. Greece has both kinds
([ERT and the frequency map](../sources/terrestrial-notes.md#gr-ert)).

A site without an area is only in the country list. `reports/terrestrial.md` names it, and warns above 60 regions in one country
(`limit`). How to change the settings: [Regions](../maintainers/by-hand.md#terrestrial-regions).

### The regions follow the source

In these countries:

- the names and the grouping are those of the source, and `curated/terrestrial/names.json` is not used;
- a region that no feed has, for example one of dtv-scan-tables, is folded into the country list. So no channel is lost;
- with a [complete list](../sources/cables-terrestrial-official.md#complete-lists), a line of such a region that the list has
  nowhere does not go into the country list. It leaves through the [retention](retention.md).

A folded region leaves at once, because its lines are in another list. Countries without an official source keep the regions of
the open lists.

**The consequence for a box:** a tuner that was set to a region of the image's own list must choose its region again. The
[table of old and new names](#old-and-new-names) helps with that.

## Scan lists

A scan list has every channel of a country, in use or not: `<Country>: all possible channels`. A country with a [channel plan](scan-lists.md) gets it
by calculation, another one from an `All` or `auto-` file of dtv-scan-tables. It is a choice for a scan and
**no proof** that a channel is in use. So it does not count when a complete list is compared.

A feed can give the scan list itself, when not every channel in use is known. Cyprus is such a country. It then has no list
"channels in use".

Lists of dtv-scan-tables for no country (`auto-Default`, `auto-With167kHzOffsets`) are left out.

## Region IDs

Every region and provider has an ID that never changes, also when the shown name changes (`dvbgen/region_ids.py`):

| What | ID | Example |
|---|---|---|
| country list | `<cc>:in-use` | `nl:in-use` |
| scan list | `<cc>:possible` | `cy:possible` |
| area with an official code | `<cc>:area:<ISO 3166-2>` | `pl:area:PL-30` |
| site of an official feed | `<cc>:<feed>:<code>` | `gb:ofcom:winterhill` |
| another region | `<cc>:<name>` | |
| cable provider | `<cc>:cable:<name>` | |

An ID is made once and recorded in `curated/terrestrial/region-ids.json` or `curated/cables/region-ids.json`. It is never
computed again. The code of a site is the one of the source, or is made once from the name.

Each run writes `terrestrial-regions.json` and `cables-regions.json`: the ID, key, name and country of every region, and which
regions are folded into a list. `kept` marks a region that only waits for the retention. The report names the regions whose ID is
not recorded yet: [Recording the IDs](../maintainers/by-hand.md#region-ids).

The dvbv5 and VDR files of a region have the ID as their file name (`uk-ofcom-winterhill`), so a file keeps its name.

## Old and new names

`terrestrial-region-map.json` and `cables-region-map.json` say where every old name went, by ID (`dvbgen/region_map.py`). The
plugin uses them to move a tuner to its new region ([Region choice](../plugin/region-choice.md)). A copy is in
`curated/terrestrial/` and `curated/cables/`.

| Relation | Meaning |
|---|---|
| `1:1` | one old name, one new region |
| `n:1` | several old regions became one |
| `1:n` | one old region became several; `likely` is the best one |
| `dropped` | no region left: use the list of the whole country, else its [scan list](scan-lists.md). A country [without DVB-T](cables-terrestrial-values.md#countries-with-another-television-system) has neither: the ID is one no list has, and a client changes nothing |

**Which old names:** those the lists of oe-alliance and OpenPLi had in December 2026, and the former names of this project. `sources` says which. A former name
of this project comes in the table once it is out of the list.

**From run to run:** the names of the image lists are fixed: we no longer read those lists. A run takes them from the run before,
or from `curated/<kind>/region-map.json` when there is none.

**How the new region is found:** by the name of a site or area in the old name, else by the channels both have. "All regions,
<country>" goes to the country list or scan list. `curated/terrestrial/region-overrides.json` corrects a row by hand.

**Cable:** a provider goes to the provider with the same key. A provider that is gone goes to the [scan list](scan-lists.md)
of its country, and one that [went into another one](#joined-providers) goes there. When the list has the provider again, also under a new
name, its old name leads to it again.

## Joined providers

A provider can be taken over and get the channels of the new network, while the open lists keep its old list.
`curated/cables/joined-networks.json` names such networks, each with a reason and evidence (`dvbgen/joined_networks.py`). In
Germany eleven old names, such as Unitymedia and Kabel BW, are "Vodafone Deutschland" now. In the
Netherlands "REKAM CAIW Gouda" is "DELTA Midden-Holland (Gouda)".

- **An entry counts only while an official feed gives the new network** and votes. Without that feed the old lists stay, or come back in the
  next run. So a box never loses its list.
- **The old lists** are no longer made. Their lines do not count for the new network either, whatever source gives them.
- **They leave through the [retention](retention.md):** whole, by default in the run of the third day. In `cables-regions.json` they then have `kept`,
  and `goes_to` with the ID of the new network.
- **The old names** go to the new network in the [table of names](#old-and-new-names), as soon as the old list is out. The plugin then changes the tuner by itself.
- **The IDs stay.** The ID of an old network stays recorded and no other network gets it. If the old list comes back, it has the same ID.
