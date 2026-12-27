# Sources and weights

Which sources count for `satellites.xml`, and how much. How the weights are used: [Matching and voting](voting.md). The
weights are set in `scripts/results/compare.sh`, never by a source itself.

| Source | Weight | What it is |
|---|---|---|
| Receiver scans | at most 3 together | [scans of contributors](receiver-scans.md#how-scans-count), by pull request |
| LyngSat feed (`lyngsat`) | 1.5, and enough alone | processed data the maintainers contribute, with the T2MI values |
| Channel list HansSettings (`settings-openpli-community`) | 1.5 | the transponders of a [channel list](#channel-lists), downloaded |
| KingOfSat feed (`kingofsat`) | 1 | processed data the maintainers contribute |
| Text from the signal (`sat-si`, `receiver-si`) | 1.5 together | [only confirms](#the-operators-lists-only-confirm) |
| Maintainers' corrections | 10 | [a line a maintainer entered by hand](#maintainers-corrections) |

Cable and terrestrial have [sources of their own](cables-terrestrial.md#sources). Every source with its URL and terms:
[Sources and attribution](../sources/attribution.md). The format of the feeds: [Feeds](../sources/satellites.md).

## LyngSat is enough alone

Most transponders have no other source than LyngSat. So a line that only LyngSat lists is in the list, also an old one
(`dvbgen combine --enough-alone lyngsat`). Its weight in the vote on a value stays 1.5, so KingOfSat and HansSettings
together can still correct it. KingOfSat, HansSettings and the operators are not enough alone.

This is about transponders. A channel in [`services/`](../data/services.md) still needs sources that weigh 2 or more together.

## The operators' lists only confirm

Operators broadcast their own transponder lists: the NIT, and the FastScan tables of M7 Group. Most of it is right. But old
versions stay on the air, and a list can name a transponder that is off. So these texts only support another source:

- a transponder that only they list stays out, whatever the weight;
- next to another source their weight counts, except when it would add a transponder that is already in the list with
  another rounding of the frequency;
- a value that only they give has weight 0 and is named on the page of its position in `reports/satellites/`;
- a transponder they do not list loses nothing, and they give no satellite names.

There are two of these sources, with one vote together (`--joint signal-text=sat-si,receiver-si`):

**`sat-si`** is a feed of the maintainers (`inputs/feeds/sat-si.json`). Which rows it takes is described in
[Transponder lists in the signal](../sources/signal-tables.md).

**`receiver-si`** is the same text, read by receivers during a scan (`si` in the description of the scan,
`dvbgen/receiver_si.py`). It counts for 90 days, and only for satellite:

- Ten receivers that read the same text are one text. When texts differ, the text of a trusted account
  counts first, then the one most accounts read, then the newest.
- A text counts when a trusted account sent it, or at least two accounts.
- A text of accounts that are not trusted needs a source outside the receivers for the transponder and for the value. Until
  then it has weight 0. The scans of the same accounts are no other source.

## Channel lists

A channel list holds the transponders its maker keeps up to date with his own receivers. Only transponders with channels are
in it, mostly for Europe. The generator reads the transponders of the `lamedb`, and uses the variant with the most positions.
A channel list is no receiver scan, so it does not vote in the group of receivers.

Used: [HansSettings](https://gitlab.openpli.org/openpli/hanssettings), list
`e2_hanssettings_9e_13e_19e_23e_28e_AND_rotating`, licence CC BY-NC 4.0 with attribution. It is downloaded by
`scripts/satellites/fetch_settings.py`. The repository variable `SETTINGS_WEIGHT_OPENPLI_COMMUNITY` sets its weight; 0 leaves
it out. A list that can not be fetched is under "Needs attention" on the front page of the results and does not stop the run.

## Downloads

The results workflow downloads the open lists at most once per 24 hours. The rules for every download (`dvbgen/download.py`):

- https only, also after a redirect, with a limit on the time and the size, also of what is unpacked;
- XML with a DOCTYPE or ENTITY is refused before it is parsed;
- a file enigma2 can not read, such as an error page, counts as a failed download.

**After a failed download** the older copy stays in use, and the source is not asked again within 24 hours. `SOURCES.md` of
the results shows the date of the copy. Without an older copy the source is left out of that run.

**dtv-scan-tables is no satellite source.** Its `dvb-s` files are copies of LyngSat and KingOfSat pages, so they would count
the feeds twice. Its cable and terrestrial files are used.

## Names and metadata

The names, the order and the flags in the output are the generator's own (`dvbgen/names.py`):

| File | Per | Holds |
|---|---|---|
| `curated/satellites/names.json` | position | `name`, `flags`; the order of the file is the order of `satellites.xml` |
| `curated/cables/names.json`, `curated/terrestrial/names.json` | network key | `name`, `countrycode`, `flags` |

A maintainer changes them by hand: [Names](../maintainers/by-hand.md#names). A position or network that is not listed still
works, and `reports/<kind>.md` names it:

- a position in `satellites.xml` gets the name of the previous output, else of the heaviest source, with flags 1. It is placed before the first
  listed position that is larger;
- a cable provider or region gets the values of its heaviest source. Networks are always sorted by country and name.

In a country with an official terrestrial feed the regions have the names of that feed:
[Regions per country](cables-terrestrial-regions.md#regions-per-country).

## Maintainers' corrections

A maintainer corrects a line by hand in `curated/satellites/corrections.json`, `curated/cables/corrections.json`,
`curated/terrestrial/corrections.json` or `curated/atsc/corrections.json`. How: [Corrections](../maintainers/by-hand.md#corrections).

- **`add`**: the line as it should be. It is a vote with weight 10, more than all other sources together. So it wins every
  field and is in the list on its own.
- **`remove`**: every line that matches the given fields is left out (frequency within 1 MHz). It leaves after
  `REMOVE_AFTER_DAYS` days, like [any other line](retention.md).

A correction is a vote and not an overwrite. So enigma2's reader checks it like every line, and `reports/<kind>.md` shows its effect. When
the sources later say the same, the correction can go.

The position gate and a polarization conflict do not take an added line out. When several sources give the other polarization, both
lines stay: use a `remove` for the wrong one.
