# Lists to search every channel

A scan list has every channel that is possible, not the channels that are in use. A box that searches with it needs more
time, but it needs no list of its provider or region.

## Which lists there are

| List | For whom |
|---|---|
| `<Country>: all possible channels` in `cables.xml` | a cable provider that is not in the list |
| `<Country>: all possible channels` in `terrestrial.xml` | a country of which we do not know every channel in use |
| `CableBruteforce ...` in `cables.xml` | any country; `CableBruteforce Kurz` is the shortest |
| `Europe: DVB-T/T2 ...` and two more in `terrestrial.xml` | any country in that part of the world |

## Where they come from

We calculate them ourselves, from two small files:

- `curated/cables/scan-lists.json`: per list the frequencies, symbol rates and modulations. Every combination is a line.
- `curated/terrestrial/scan-lists.json`: per list the channels or frequencies. A country with a [channel plan](channel-plans.md) is not
  in it: its list is every channel of the plan.

Each list has a `note` that says why it has these values. For cable these are the symbol rates and modulations the networks
of that country use. `dvbgen/sources/scan_lists.py` makes the lines. A list has at most 1000 of them.

**Providers with only a start frequency:** Ziggo, DELTA and VOO publish one or two frequencies, and a box finds the rest only with
"Network scan" on. So their own lists also get every possible channel of the country (`also_for` in the cable file). Take a
provider out there when a source gives all its frequencies.

For some countries [dtv-scan-tables](https://github.com/tvheadend/dtv-scan-tables) or an
[official source](cables-terrestrial-inputs.md) gives the terrestrial scan list.

A scan list says nothing about what is on the air, so it never confirms a channel.

## When a provider or region leaves the list

The box still has the old name in its settings. The table of [old and new names](cables-terrestrial-regions.md#old-and-new-names)
then names the list to use:

1. the list of the channels in use in that country, when there is one;
2. else the scan list of that country.

## Changing one

Edit the JSON file and run the tests. Only add a country when a source or a scan shows the values. A country of 6 MHz
channels needs its own frequencies.

There is no scan list for [television systems that a DVB-T tuner can not receive](cables-terrestrial-values.md#countries-with-another-television-system),
such as ISDB-T in Brazil and DTMB in China and Hong Kong.
