# Readable pages and schemas of the data

The data in `curated/` is JSON, for the programs. Next to it are pages for people (`.md`), and `schemas/` says how every file is
built. You edit only the JSON: a script makes the pages, and the tests check both.

## After a change

```
python3 scripts/docs/curated_md.py            # writes every page
python3 -m pytest tests/results/test_schemas.py tests/results/test_curated_md.py
```

The second line needs the packages of `requirements-dev.txt`. Commit the JSON and the pages together: a page that is not up to date
is a red test (`curated_md.py --check` names it).

## Which pages there are

| Page | Made from | Answers |
|---|---|---|
| [channel-plans.md](../../curated/terrestrial/channel-plans.md), one page per country, and [plan.md](../../curated/atsc/plan.md) (ATSC) | `<cc>-channel-plan.json`, `plan.json` | why do I not find this channel? |
| region-map.md ([terrestrial](../../curated/terrestrial/region-map.md), [cable](../../curated/cables/region-map.md)) | `region-map.json`, `region-ids.json` | my tuner has an old name, which one is it now? |
| [band-limits.md](../../curated/terrestrial/band-limits.md) | `band-limits.json` | why is this frequency gone? |
| operators.md ([satellite](../../curated/satellites/operators.md), [cable](../../curated/cables/operators.md), [terrestrial](../../curated/terrestrial/operators.md)) | `operators.json` | who sends here, and where is its official list? |

A page adds nothing to its JSON. A channel plan is read by the parser of its feed (`dvbgen/official/parsers/`), so its page has the
channels, frequencies and status that the feed has. Text of the data is escaped, so it can not become a link or HTML.

The other files have no page: they are lists of settings, or so long that a search in the JSON is quicker.

## A new channel plan

1. Write `curated/terrestrial/<cc>-channel-plan.json`. Use the common structure: `channels` for the whole country, or `areas`.
   The comment at the top of `dvbgen/official/parsers/_nationalplan.py` has an example, `schemas/channel-plan.schema.json` every field.
2. Start `about` with the name of the country and a colon. The text up to `(dvbgen/` is the first sentence of the page and the
   row in the overview, so say there what the list is, whose it is and from when.
3. Check that the country has a line in `PLANS` of `dvbgen/official/channelplan.py`: without one there is no frequency.
4. Add the parser and write the feed: [Cable and terrestrial: adding a source](../sources/cables-terrestrial-official.md#adding-a-source).
5. Run the [two commands](#after-a-change). The page and its row in the overview come by themselves.
6. Name the JSON and the page in [the README of the folder](../../curated/terrestrial/README.md).

A field the page does not know, or a channel that would not be on it, is an error with the name of the file, never left out in
silence. For a new field, add it to the schema and to `scripts/docs/channel_plans_md.py`.

## The schemas

Every `.json` in `curated/` and `inputs/` has a schema ([JSON Schema](https://json-schema.org/), draft 2020-12): the field `x-files`
of a schema says for which files it is. A file without one is a red test, and so is an unknown field, a missing one or a value that
is not possible. Every field has a short description, so a schema is also the explanation of its file.

A schema with `x-published` is for files of the `results` branch, and `tuning-list` and `tuning-list-sources` for those of the website. Every fixed JSON file has one
([What is fixed](../data/what-is-fixed.md)); a test makes the files with a small run and compares them.

- **A new kind of file:** add `schemas/<kind>.schema.json` with its `x-files`.
- **The reader decides.** The generator does not use the schemas and needs no package for them: the code that reads a file checks it
  itself, also what a schema can not say (a channel twice, a province in two groups). A schema must not refuse what its reader takes.
- **In an editor:** connect a schema to its files in the settings of the editor (in VS Code `json.schemas`) and it checks and
  explains the fields while you type.
