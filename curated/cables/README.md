# Cable data

| File | What | Readable | Schema | Who edits |
|---|---|---|---|---|
| `operators.json` | the cable (DVB-C) providers per country with their official pages; the generator does not read it | [`operators.md`](operators.md) | [operators](../../schemas/operators.schema.json) | [a maintainer](../../docs/sources/operators.md) |
| `corrections.json` | corrections of `cables.xml` made by hand, each with a reason and evidence | | [corrections](../../schemas/corrections.schema.json) | [a maintainer](../../docs/maintainers/by-hand.md#corrections) |
| `names.json` | the name, country and flags of every provider in `cables.xml` | | [names](../../schemas/names.schema.json) | [a maintainer](../../docs/maintainers/by-hand.md#names) |
| `start-values.json` | the start frequency of networks whose provider publishes only that | | [cable-start-values](../../schemas/cable-start-values.schema.json) | [a maintainer](../../docs/sources/cables-notes.md#entered-by-hand) |
| `de-dittersdorf.json` | the channels of Antennengemeinschaft Dittersdorf, from its PDF | | [cable-channel-list](../../schemas/cable-channel-list.schema.json) | [a maintainer](../../docs/sources/cables-terrestrial-by-hand.md#writing-a-feed) |
| `be-voo-namur.json` | the frequencies of VOO near Namur in January 2020, from a post on a forum | | [cable-channel-list](../../schemas/cable-channel-list.schema.json) | [a maintainer](../../docs/sources/cables-terrestrial-by-hand.md#writing-a-feed) |
| `es-vodafone-valencia.json` | the frequencies of Vodafone Spain near Valencia, from a post on a forum | | [cable-channel-list](../../schemas/cable-channel-list.schema.json) | [a maintainer](../../docs/sources/cables-terrestrial-by-hand.md#writing-a-feed) |
| `nl-ziggo-in-use.json` | the frequencies of Ziggo in use in July 2025, from a post on a forum | | [cable-channel-list](../../schemas/cable-channel-list.schema.json) | [a maintainer](../../docs/sources/cables-terrestrial-by-hand.md#writing-a-feed) |
| `scan-lists.json` | what the [lists to search every channel](../../docs/how-it-works/scan-lists.md) are calculated from | | [scan-lists](../../schemas/scan-lists.schema.json) | [a maintainer](../../docs/how-it-works/scan-lists.md#changing-one) |
| `region-map.json` | the [old names and the provider they are now](../../docs/how-it-works/cables-terrestrial-regions.md#old-and-new-names); a copy of `cables-region-map.json` of a run | [`region-map.md`](region-map.md) | [region-map](../../schemas/region-map.schema.json) | made by `scripts/results/region_ids.py` |
| `joined-networks.json` | the old networks that [went into another one](../../docs/how-it-works/cables-terrestrial-regions.md#joined-providers), each with a reason and evidence | | [joined-networks](../../schemas/joined-networks.schema.json) | [a maintainer](../../docs/maintainers/by-hand.md#joined-providers) |
| `region-ids.json` | the [stable ID](../../docs/how-it-works/cables-terrestrial-regions.md#region-ids) of every provider | in `region-map.md` | [region-ids](../../schemas/region-ids.schema.json) | made by `scripts/results/region_ids.py`; an ID never changes |

Edit the JSON, never a page (`.md`): after a change run `python3 scripts/docs/curated_md.py`. Pages, schemas and a new channel plan:
[Readable pages and schemas of the data](../../docs/maintainers/readable-data.md).
