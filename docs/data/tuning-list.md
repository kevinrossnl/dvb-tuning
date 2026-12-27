# JSON lists for receivers (draft)

> **Draft, in development.** Anything may change without notice. Do not build on it yet. Use the [xml lists](formats/enigma2.md).

`dvb-tuning-list` is one readable format for satellite, cable, terrestrial and ATSC. It has the same transponders as the xml lists
and is made from them (`dvbgen/tuning_list.py`). It is only on the website, not on the `results` branch. Every file says `"version": 0` and `"status": "draft"`.
When the format is ready it becomes version 1, in the folder `json/`.

## Files

| File | What |
|---|---|
| `json-draft/index.json` | every list (ID, name, type, file) and every file with its size and SHA-256 |
| `json-draft/terrestrial/<country>.json` | the terrestrial regions of a country |
| `json-draft/cables/<country>.json` | the cable providers of a country |
| `json-draft/atsc/<country>.json` | the ATSC lists of a country |
| `json-draft/satellites/<position>.json` | one orbital position: `19.2e` is 19.2 degrees east |
| `json-draft/channel-plans.json` | the television channel plans |
| `json-draft/sources/<kind>/<country or position>.json` | who lists every line of the file with the same name |
| `json-draft/latest-changes.json` | per kind the newest change: which files and lists, with the lines |

`xx.json` has the search lists that are for any country. Read the index, fetch the files of the countries and positions you use,
and fetch a file again only when its `sha256` is another one.

## Example

```json
{"format": "dvb-tuning-list", "version": 0, "status": "draft", "licence": "GPL-2.0-or-later", "kind": "terrestrial", "country": "gb", "lists": [
{"id": "gb:ofcom:winterhill", "name": "Winter Hill", "type": "site", "channel_plan": "europe", "old_names": ["Winter Hill (Europe DVB-T/T2)"], "transponders": [
{"system": "dvb-t", "frequency": 522000000, "bandwidth": 8000000, "modulation": "16qam", "fec": "3/4", "fft": "8k"}
]}
]}
```

## Rules for a reader

1. Keep the choice of a user by `id`. An ID never changes and is never used for another list. `name` is only to show.
2. A choice that was kept by name: look it up in `name` and `old_names`. When more lists have it, ask the user.
3. Frequencies are in Hz, symbol rates in symbols per second, both whole numbers. A satellite frequency in Hz does not fit in 32 bits.
4. A field that is not there is not known: let the tuner find it out.
5. Skip a field you do not know. Skip a transponder with a `system` or a value you do not know, and keep the rest of the list.
6. The number of a television channel is not in a line. It follows from `channel_plan`: channel n of a band is at
   `frequency` + (n - `first`) x `step`.
7. For enigma2: `enigma2_name` is the name in the xml list when it is another one, and `enigma2_position` the position there.

## When a list last changed

`changed` of a list is the newest day a source gives for a change of its content: `"2026-12-17"`, or `"2026-11"` when the source only names
a month ([where the days come from](list-ages.md#where-the-dates-come-from)).

- It is a calendar date as the source has it, without a time and a time zone. It is not converted to UTC.
- It is not the day we read the source, and not the day of a publication. `generated` in the index is a time of ours, in UTC.
- Not there: no source gives an exact day.
- Of a satellite only the sources count that give a day for every line they have there. It can also be the day of a change of a channel.

## Fields of a transponder

| `system` | Always there | Can be there | Standard |
|---|---|---|---|
| `dvb-s` | `frequency` `polarization` `symbol_rate` | `modulation` `fec` `roll_off` `t2mi` | EN 300 421 |
| `dvb-s2` `dvb-s2x` | the same | the same, and `pilot` `stream` `pls` | EN 302 307-1 and -2 |
| `dvb-c` | `frequency` `symbol_rate` | `modulation` `annex` | EN 300 429 |
| `dvb-t` | `frequency` | `bandwidth` `modulation` `fec` `fec_lp` `fft` `guard` `hierarchy` | EN 300 744 |
| `dvb-t2` | `frequency` | `bandwidth` `modulation` `fec` `fft` `guard` `plp` | TS 102 755 |
| none, terrestrial | `frequency` | `bandwidth` `modulation` | DVB-T or DVB-T2, not known which: try both |
| `atsc` | `frequency` | `modulation` | ATSC A/53 |
| `dvb-c-b` | `frequency` | `modulation` | ITU-T J.83 annex B and D |

`dvb-c2` is a reserved name; there are no lines of it. Every value: [tuning-list.schema.json](../../schemas/tuning-list.schema.json).
There `x-basis` says for every field what it rests on: a standard with its clause or table, enigma2, or a choice of this project.

A value that the standard of the system does not have is left out and reported, such as a code rate for DVB-C. The transponder
stays, because its frequency can still be right.

## Sources and changes

A receiver does not need these files.

```json
{"id": "gb:ofcom:winterhill", "lines": [
{"frequency": 522000000, "sources": ["dtv-scan-tables", "gb-ofcom"], "disputed": ["constellation"]}
]}
```

- `changed` of a list: per source that says so, when the content of the list last changed there. `"or_earlier": true`: the history of
  that source starts on that day.
- The lines are in the order of the transponders of the list with the same `id`. `frequency` is there to check that.
- `disputed`: the values the sources disagree on, with their name in the xml list. `kept`: no source lists the line any more, and
  it leaves in a few days. Receiver scans are only a number, `receiver scans (2)`.
- `basis` at the top says what a source rests on: `plan` (an official plan, not confirmed on the air), `operator` or `measurement`
  ([what a source rests on](source-quality.md#what-a-source-rests-on)).
- `latest-changes.json` keeps the newest change also when later runs changed nothing. `"gone": true` on a file: nothing of that country or
  position is left.

Schema: [tuning-list-sources.schema.json](../../schemas/tuning-list-sources.schema.json).

## Countries

A country code only says in which file a list is. It is no statement about the status of an area. The codes are those of ISO 3166-1,
in small letters. An area without a code of its own is with the country that ISO 3166 has it under. Kosovo has no code in ISO 3166;
`xk` is used for it, as the European Commission does.

- `also_for` names other countries a list is meant for.
- The country of a list can change, its ID does not.
- What is in a list comes from its source: what is on the air, or planned.
