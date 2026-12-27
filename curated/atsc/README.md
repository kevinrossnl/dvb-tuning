# ATSC data

| File | What | Readable | Schema | Who edits |
|---|---|---|---|---|
| `plan.json` | the television channels per country with ATSC (US, Canada, Bahamas, Dominican Republic, Mexico, South Korea), with the reference and the day it was checked | [plan.md](plan.md) | [atsc-plan](../../schemas/atsc-plan.schema.json) | a maintainer, when a regulator changes the band |
| `corrections.json` | corrections of `atsc.xml` made by hand, each with a reason and evidence | | [corrections](../../schemas/corrections.schema.json) | [a maintainer](../../docs/maintainers/by-hand.md#corrections) |

Edit the JSON, never a page (`.md`): after a change run `python3 scripts/docs/curated_md.py`. Pages, schemas and a new channel plan:
[Readable pages and schemas of the data](../../docs/maintainers/readable-data.md).

There is no `names.json`: the names come from `dvbgen/sources/atsc.py`, which also reads `plan.json`. How the list is made:
[docs/how-it-works/atsc.md](../../docs/how-it-works/atsc.md).
