# Cable and terrestrial operators

Two lists name, per country, who runs the cable networks and the terrestrial multiplexes, with the official pages that give frequencies
or channels. They are information only: the generator, the receiver check and the workflows do not read them.

| | Edit | Read (generated) |
|---|---|---|
| cable providers | [`operators.json`](../../curated/cables/operators.json) | [`operators.md`](../../curated/cables/operators.md) |
| terrestrial network operators, platforms and regulators | [`operators.json`](../../curated/terrestrial/operators.json) | [`operators.md`](../../curated/terrestrial/operators.md) |

## Adding or changing an entry

1. Find an official page that gives frequencies, scan settings or a channel list. Without one there is no entry; never guess.
2. Edit the JSON: [the fields of an entry](#fields-of-an-entry) and [of a page](#fields-of-a-page).
3. Run `python3 scripts/cables-terrestrial/operators.py` to check the JSON.
4. Run `python3 scripts/docs/curated_md.py`. It writes `operators.md`.

Check the terms of a page before it is used as a source.

## Fields of an entry

`countries` has a list of entries per country (ISO 3166-1 alpha-2):

| Field | Meaning |
|---|---|
| `name` | the provider or operator as it calls itself |
| `key` | the [network key](../how-it-works/cables-terrestrial.md#networks): `network_key(country, name)` of `dvbgen/networks.py` |
| `other_keys` | cable, optional: other keys of `cables.xml` that are the same provider, such as a former name |
| `role` | terrestrial: `multiplex operator`, `platform` or `regulator` |
| `note` | optional, in English |
| `pages` | one or more official pages |

The key has no accents and no name of the country: "Großenbroderfähre" in DE is `DE-grossenbroderfahre`.

## Fields of a page

| Field | Meaning |
|---|---|
| `url` | https only |
| `content` | what the page gives |
| `terms` | the licence or terms; "not stated" when the page has none, "not checked" when nobody looked |
| `access` | how the page answers: a value of the next table |
| `reachable_from_actions` | `yes`, `no` or `unknown` (not tested) |
| `checked` | the last day a script saw the page answer, or null |
| `browser` | optional: for the maintainers, who deliver the feed of a page a workflow can not read. Only with `reachable_from_actions` `no`; the keys are in [the schema](../../schemas/operators.schema.json) |

| `access` | Meaning |
|---|---|
| `ok` | the page answers |
| `js-only` | the data loads by script |
| `robots.txt` | robots.txt does not allow automated requests; no workflow asks the page |
| `bot protection` | a bot check answers; it is never worked around |
| `timeout` | the page does not answer in time |

## Networks without an entry

`not_listed` names what was looked up and has no entry, with the reason: network keys for cable, country codes for terrestrial. When a
provider is found later, move its key into the entry.

A cable provider is recognised by its `key` or `other_keys`. A terrestrial region is recognised when its country has an entry.

The report of every results run names what is not recognised, in the sections "Cable: not in the list of operators" and "Terrestrial: not in
the list of operators". It also names the keys that can leave `not_listed` or `other_keys`. For one run by hand, with a file from `metadata/`
of the results branch:

```
python3 scripts/cables-terrestrial/operators.py --coverage cable cables-regions.json
```
