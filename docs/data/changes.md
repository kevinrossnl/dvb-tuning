# What changed

Every run compares the new lists with the previous ones. You find the changes in these files:

| File | Branch | What |
|---|---|---|
| `CHANGES.md` | `results` | The newest change, to read |
| `CHANGELOG.md` | `history` | The last 100 runs that changed something, one line each, newest first |
| `changelog/<year>-<month>.md` | `history` | The `CHANGES.md` of every run of that month that changed something |
| `metadata/<type>-changes-full.json` | `results` | The newest change with every line, for programs |
| `metadata/<type>-changes.json` | `results` | A small part of it, for receivers |

`<type>` is `satellites`, `cables`, `terrestrial` or `atsc`.

These files describe **the last change, not the last run**. When a run changes nothing, they stay as they are.

## CHANGES.md

The first line says when the last change was. Then there is a section per list, with at most 100 satellites, providers or
regions. The rest is counted in one line. It is in the full JSON file, and in `changelog/` on the `history` branch.

```
New: 12188 H (DVB-S2, 29900)
Changed: 11914 H symbol rate 27500 → 29900
```

- A transponder that moved 2 MHz or less is "changed", not removed and new. The symbol rates are then at most 1.5 times
  apart. Several lines on one frequency are each compared on their own.
- FEC, modulation, MIS, PLS and T2MI are only named when they changed.
- A block "Sources" says which sources gave the new and changed transponders. Receivers are only a number.
- Behind a removed line stands why it left, and who listed it.
- A region that is gone says where its channels are now, when that is known.

```
Removed: 11492 V (DVB-S2, 1080). Too few sources: only kingofsat still lists it (weight 1, needed 2). lyngsat stopped.
```

## The JSON files

```json
{
 "format": 1,
 "generated": "2026-12-13 14:35 UTC",
 "old_created": "Friday, 11th of December 2026 20:00:00 [UTC]",
 "new_created": "Saturday, 12th of December 2026 20:00:00 [UTC]",
 "summary": "1 satellite changed: 1 new, 1 changed transponders on Astra 1KR/1L/1M/1N 19.2E.",
 "first_version": false,
 "counts": {"satellites": 1, "new_transponders": 1, "removed_transponders": 0, "changed_transponders": 1,
  "new_satellites": 0, "removed_satellites": 0, "renamed_satellites": 0},
 "satellites": [
  {"position": 192, "name": "Astra 1KR/1L/1M/1N 19.2E", "status": "changed", "new": 1, "removed": 0, "changed": 1,
   "lines": ["New: 12188 H (DVB-S2, 29900)", "Changed: 11914 H symbol rate 27500 → 29900"],
   "sources": ["lyngsat", "receiver scans"]}
 ],
 "not_listed": 0,
 "full_file": "metadata/satellites-changes-full.json"
}
```

| Key | Meaning |
|---|---|
| `format` | Only goes up when a field changes its meaning or goes away. New fields can come at any time |
| `generated` | When the change was made |
| `checked` | When a run last compared. Later than `generated`: nothing changed since |
| `old_created`, `new_created` | The line "File created on" of the two lists |
| `first_version` | `true` when there was no previous list |
| `counts` | The numbers of the whole change, also of what is not listed |
| `status` | `new`, `removed` or `changed` |
| `renamed_from` | The old name, when the satellite got another one |
| `sources` | Optional: who gave the lines |
| `why` | Only in the full file: [why each removed line left](#why-a-line-left) |
| `now_in` | Where the channels of a region that is gone are now: the IDs of those regions. An ATSC list has no ID, so there it is the key |
| `kept`, `remove_after_days` | Only satellites: how many transponders that no source lists any more stay for a few days. See [When a transponder leaves](../how-it-works/retention.md) |

**The small file** is at most 128 KB: at most 200 satellites or networks, 20 lines each and 1000 lines in all. It has three
extra keys. `not_listed` counts what was left out, `more_lines` counts the lines left out of one satellite, and `full_file`
names the full file. The plugin stops reading at 256 KB.

Schema of both files: [changes.schema.json](../../schemas/changes.schema.json).

## Why a line left

Every removed line has an entry in `why`:

```json
{"line": "562 MHz", "reason": "complete_list", "source": "gb-ofcom", "read": "2026-12-21",
 "last_sources": ["dtv-scan-tables"]}
```

| `reason` | The line left because |
|---|---|
| `too_few_sources` | Not enough sources list it any more. `listed_by` names the ones that still do; without it nobody does |
| `complete_list` | The [complete official list](../how-it-works/cables-terrestrial-inputs.md#complete-lists) in `source` does not have it |
| `above_band` | It is outside the [TV band](../how-it-works/cables-terrestrial-values.md#band-limits) of its country |
| `not_in_use` | The channel is [no longer in use](../how-it-works/cables-terrestrial-values.md#channels-no-longer-in-use) there, or the country [has no DVB-T](../how-it-works/cables-terrestrial-values.md#countries-with-another-television-system) (`note` names the system) |
| `correction` | The [maintainers](../how-it-works/sources-and-weights.md#maintainers-corrections) took it out; `note` says why |
| `region_moved` | Its region went to another one, which has the line |
| `same_line` | It is one line with another one now |
| `list_put_back` | The maintainers put a list of before back, which does not have it |

`last_sources` has who listed the line when it still had enough sources. An empty list means: not known. Receivers are only
"receiver scans".

## Cable, terrestrial and ATSC

These files have the same form, with `networks` in place of `satellites`. A network is a cable provider, a terrestrial
region or an ATSC list. It is known by its name in the file.

- Two lines are the same transponder when they have the same PLP and their frequencies are within 1 MHz.
- Another value, also another frequency, is "changed". "Removed" means that no line is left within 1 MHz.
- Lines of one frequency that were joined are one change: `177.5 MHz system DVB-T → DVB-T/T2, lines 2 → 1`.

## Which source gave which value

The files in `provenance/` have one entry per line of the lists as they are now: [Provenance](metadata.md#provenance).

## Make them yourself

```
python3 -m dvbgen changes --old OLD.xml --new NEW.xml --out CHANGES.md --json satellites-changes.json
```

This JSON has every line. `python3 -m dvbgen keep-changes OUT_DIR` makes the full file and the small one from it. The code
is in `dvbgen/changes.py` and `dvbgen/network_changes.py`.
