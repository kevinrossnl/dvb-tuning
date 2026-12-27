# Satellite data

| File | What | Readable | Schema | Who edits |
|---|---|---|---|---|
| `operators.json` | the fleets of the operators that carry TV, for the position check; its `about` explains every field | [`operators.md`](operators.md) | [satellite-operators](../../schemas/satellite-operators.schema.json) | a maintainer, and the [weekly pull request](../../docs/maintainers/operators-pr.md) |
| `operators-ignore.json` | what the weekly pull request [must not propose](../../docs/maintainers/operators-pr.md#rejecting-a-proposal) | | [operators-ignore](../../schemas/operators-ignore.schema.json) | a maintainer |
| `positions-allowlist.json` | [approved positions](../../docs/maintainers/by-hand.md#approving-a-position) that pass the [position gate](../../docs/how-it-works/position-check.md#the-position-gate) | | [positions-allowlist](../../schemas/positions-allowlist.schema.json) | a maintainer |
| `names.json` | the satellite names, their order and flags in `satellites.xml` | | [names](../../schemas/names.schema.json) | [a maintainer](../../docs/maintainers/by-hand.md#names) |
| `corrections.json` | corrections of `satellites.xml` made by hand, each with a reason and evidence | | [corrections](../../schemas/corrections.schema.json) | [a maintainer](../../docs/maintainers/by-hand.md#corrections) |

Edit the JSON, never a page (`.md`): after a change run `python3 scripts/docs/curated_md.py`. Pages, schemas and a new channel plan:
[Readable pages and schemas of the data](../../docs/maintainers/readable-data.md).

How they are used: [the position check](../../docs/how-it-works/position-check.md).
