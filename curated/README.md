# Data

What the maintainers keep by hand, for the generator, the checks and the weekly proposals. One folder per delivery system; what all of
them share is here.

- **Looking something up?** The readable pages: [television channels per country](terrestrial/channel-plans.md) ([ATSC](atsc/plan.md)),
  old and new names ([terrestrial](terrestrial/region-map.md), [cable](cables/region-map.md)), the
  [highest frequency per country](terrestrial/band-limits.md), and the operators ([satellite](satellites/operators.md),
  [cable](cables/operators.md), [terrestrial](terrestrial/operators.md)).
- **Changing something?** See [by hand](../docs/maintainers/by-hand.md) for what each file does. Edit the JSON, run `python3 scripts/docs/curated_md.py` for the pages, and see
  [Readable pages and schemas of the data](../docs/maintainers/readable-data.md).

| File or folder | What | Schema | Who edits |
|---|---|---|---|
| [`satellites/`](satellites/README.md) | operator fleets, approved positions, satellite names | | |
| [`cables/`](cables/README.md) | cable providers, their official pages and names | | |
| [`terrestrial/`](terrestrial/README.md) | channel plans, operators, regions, band limits | | |
| [`atsc/`](atsc/README.md) | the television channels per country with ATSC | | |
| `launch.json` | `pre_launch`: true until the project is public; a list that lost many entries is then published with a warning | [launch](../schemas/launch.schema.json) | a maintainer, [at the launch](../docs/maintainers/when-public.md) |
| `trusted-receivers.json` | the accounts whose scans [count in full](../docs/how-it-works/receiver-scans.md#how-scans-count) on their own | [trusted-receivers](../schemas/trusted-receivers.schema.json) | a maintainer |

In every folder: `corrections.json`, lines the maintainers correct by hand, each with its reason and evidence
([how they count](../docs/how-it-works/sources-and-weights.md#maintainers-corrections)). In every folder but `atsc/`: `names.json`, the generator's own names and
flags, so the names do not depend on one source.
