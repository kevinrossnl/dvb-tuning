# Cable and terrestrial

Every run also writes `cables.xml` (DVB-C) and `terrestrial.xml` (DVB-T and DVB-T2) for enigma2. They hold start frequencies:
per cable provider or terrestrial region the frequencies a scan starts from. The scan finds the rest itself through the network
information in the signal (NIT).

What a box gets:

- **Cable:** one list per provider.
- **Terrestrial, a country with an official source:** a list of the whole country, lists per area and the main stations.
- **Terrestrial, another country:** the regions of the open lists.

More detail: [regions and their names](cables-terrestrial-regions.md), [values and band limits](cables-terrestrial-values.md),
[official lists, feeds and receivers](cables-terrestrial-inputs.md). ATSC has [its own page](atsc.md).

## Sources

| Source | What it gives | Weight |
|---|---|---|
| [dtv-scan-tables](https://github.com/tvheadend/dtv-scan-tables) | the lists in `dvb-c/` and `dvb-t/`, one per provider or region | 1 |
| [scan lists](scan-lists.md) | every channel that is possible, by calculation | 1, but they confirm no channel |
| receiver scans | the cable and terrestrial lines of scans [with the opt-in](cables-terrestrial-inputs.md#receiver-scans) | 3 together |
| official feeds | frequency lists of regulators, network operators and providers | [2 or 1.5, only when they vote](../sources/cables-terrestrial-official.md#voting) |
| maintainers' corrections | [lines entered by hand](sources-and-weights.md#maintainers-corrections) | 10 |

The licences are in [Sources and attribution](../sources/attribution.md). The open lists are
[downloaded at most once per 24 hours](sources-and-weights.md#downloads).

A line of dtv-scan-tables outside the broadcasting bands is left out, for example a unit error such as 6.18 MHz. The report
counts these lines.

## Networks

A network is a cable provider or a terrestrial region. Its key is `<country>-<name>` (`dvbgen/networks.py`): the two-letter ISO
code and the name in small letters and digits. `uk-WinterHill` of dtv-scan-tables and the site "Winter Hill" of an official
feed are both `GB-winterhill`, so their lines are compared.

Lists for any country get the code `XX`, such as the brute-force cable scans.

### Countries

A country code only says under which country a list is found. It is no statement about the status of an area. The codes are those of
ISO 3166-1. An area with a code of its own has that code, such as Western Sahara (`EH`); one without a code is under the country that
ISO 3166 has it under. Kosovo has no code there and gets `XK`, as in the lists of the European Commission.

## Matching and vote

The vote is the one of [satellite](voting.md), with these rules per type (`DELIVERY_RULES` in `dvbgen/combine.py`):

| | Cable | Terrestrial |
|---|---|---|
| network | provider | region |
| same line | frequency within 1 MHz | centre frequency within 1 MHz and the same PLP |
| voted | frequency, symbol rate, modulation, FEC, inversion, system | centre frequency, bandwidth, constellation, code rates, guard interval, transmission mode, hierarchy, inversion, system |

A line without a PLP can still join another source: [A line without a PLP](cables-terrestrial-values.md#a-line-without-a-plp).

**One open list is enough for a line.** This differs from satellite. The open lists mostly cover different providers and
regions, so a second source is rare. A line that only receivers give needs receivers of 2 accounts.

**A line that leaves** stays until it was missing on 3 different days in a row: [When a transponder leaves](retention.md).

## Regions per country

In a country with an official source the regions follow that source, not the open lists:
[Regions and their names](cables-terrestrial-regions.md#regions-per-country).

## Band limits

A terrestrial line above the broadcasting band of its country leaves:
[Band limits](cables-terrestrial-values.md#band-limits).

## Channels still in use

Of some countries every channel in use is known. There the other lines of the open lists leave:
[Channels no longer in use](cables-terrestrial-values.md#channels-no-longer-in-use).

## Writing the files

`dvbgen/formats/networkxml.py` writes both files in the layout enigma2 images use:

- **Attributes:** those enigma2 reads, and [three of our own](list-format.md) that it skips. A value that is enigma2's default is left out. The most important values are always
  there: frequency, symbol rate, FEC and modulation for cable; frequency, bandwidth and constellation for terrestrial.
- **Order:** first the lists for any country, then by country and name. A country list comes first in its country.
- **Names:** enigma2 finds a list by its name. A name that two networks share gets the country behind it.
- **Flags:** those of [`names.json`](sources-and-weights.md#names-and-metadata), else of the heaviest source, else 9 (cable) or
  5 (terrestrial).

[Enigma2's own reading rules](checks.md#enigma2s-reader) check both files before they are published.

## In the results

- **The lists**, and the [files per source](per-source-files.md).
- **A page per country** in `reports/cables/` and `reports/terrestrial/`: every region with its places, where the sources disagree, the lines
  that are not in the list and why, and the lines that wait to be removed. Values have names there, for example `QAM256` or `8 MHz`.
- **A page per list**, `reports/cables.md` and `reports/terrestrial.md`: the numbers per country and how the list was made.

A line that only receivers have is counted, not shown: its region would tell where a receiver is.

`RESULTS_CABLE_TERRESTRIAL` = `off` (repository variable) switches both lists off. The satellite output is the same with or
without them.
