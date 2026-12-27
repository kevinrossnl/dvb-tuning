# Feeds

Transponder data that the maintainers deliver. The generator reads it like any other source. Do not change these files in
a pull request; the check refuses that.

- **Satellite:** the files directly in this folder, in the [feed format](../../docs/sources/satellites.md) of
  `dvbgen/feed.py`. They hold data of LyngSat and KingOfSat.
- `sat-si.json`: the lists that satellite operators broadcast in their own signal. It only confirms what other sources say.
  See [Sources and weights](../../docs/how-it-works/sources-and-weights.md).
- `terrestrial/`, `cables/` and `atsc/`: data of official sources, in the format of
  `dvbgen/official/network_feed.py`. See [Feeds of the
  maintainers](../../docs/sources/cables-terrestrial-feeds.md#feeds-of-the-maintainers).

The data keeps the terms of its source. See [Sources and attribution](../../docs/sources/attribution.md).
