# Lists per country and per position

enigma2 reads every list completely at each start and keeps it in memory. The full `cables.xml` and `terrestrial.xml` are more than
1 MB each. So every list is also published **in parts**: a receiver takes only the countries (cable, terrestrial) and the orbital
positions (satellite) it uses. The full lists are there too, for a client that does not know the parts.

## Which network belongs to which country

The country is part of the identity of a network in the generator: the key `<CC>-<name>` (`dvbgen/networks.py`), written
as `countrycode` (alpha-3) in `cables.xml` and `terrestrial.xml`. It comes from the sources, never from a name: the
prefix of a dtv-scan-tables file (`uk-WinterHill` → GB), the country of an
official feed, or `curated/<type>/names.json`. Networks without a country (`XX`: the generic Default and Europe lists,
the `CableBruteforce` search lists) form the **common part**, which every list of a country contains.

## On the results branch

```
formats/enigma2/
  satellites.xml  cables.xml  terrestrial.xml       the full lists, unchanged addresses
  index.json                                        every part with checksum and counts
  terrestrial/_common.xml  terrestrial/<cc>.xml     the regions without a country, one file per country
  cables/_common.xml  cables/_common-short.xml  cables/<cc>.xml
  satellites/<position>.xml                         one file per orbital position (19.2e.xml, 30.0w.xml)
  SHA256SUMS                                        also index.json and every part, by relative path
```

- `<cc>` is the ISO alpha-2 code in small letters, as in `formats/neutrino/terrestrial/`. `cables/_common-short.xml`
  holds only `CableBruteforce Kurz`: a box that takes countries gets that search list by default ("extended search
  lists" gives all of them, `_common.xml`). When another search list is set in a tuner, the update takes all of them.
- Every part is a complete file (the declaration and comment of the full list, its root, the networks of the part).
  The common part and the countries **in the order of the index** give back the full list byte for byte, so the checks
  of the full list (`scripts/checks/previous.py`, 10 %) cover every part; `dvbgen/parts.py` checks this at every run.
- Made by `scripts/results/layout.py --previous open` after the checks and the retention (`dvbgen/parts.py write`),
  checked by `scripts/results/check_published.py` (`dvbgen/parts.py check`).

### index.json

One part per line, the keys in a fixed order, so `channel-lists-update.sh` reads it with `grep` and `sed`
(`tests/results/test_parts.py` checks this contract). A box keeps it byte for byte as
`/etc/enigma2/channellistsupdate/index.json`, written by the plugin or the script. The script also reads the index in any
other layout of JSON (older versions of the plugin kept it on one line):

```
{"format": 1, "created": "...", "merge": "common-then-parts-in-index-order",
"lists": {
"satellites": {"path": "satellites.xml", "sha256": "...", "bytes": 418395, "networks": 210, "transponders": 3355, "frozen": false, "current_sha256": "...", "current_bytes": 418395},
...
},
"parts": [
{"kind": "terrestrial", "code": "nl", "group": "country", "name": "Netherlands", "alpha3": "NLD", "position": null, "path": "terrestrial/nl.xml", "sha256": "...", "bytes": 85215, "networks": 86, "transponders": 581},
...
],
"zones": {"Europe/Amsterdam": "nl", ...},
"neighbours": {"nl": ["be", "de"], ...}
}
```

`group` is `common`, `common-short`, `country` or `position`. `networks`/`transponders` let a receiver check a list it
put together exactly (instead of the fixed minimum of 10 networks or 50 satellites). `zones` is the time zone table of
the plugin (for a box without `zone.tab`), `neighbours` the neighbouring countries that have a part (the border area).

### A full list above 2 MiB

A full `cables.xml` or `terrestrial.xml` above the limit of the receivers does not stop the run: the last version
below it stays published (**frozen**, `"frozen": true` in the index, a note at the top of the README and `CHANGES.md` of
the branch), the parts stay current, and a new client puts "all" together from the parts (`current_sha256`, at most
4 MiB). The next run compares with the current previous list, rebuilt from its parts (`scripts/results/parts.py
previous`). Older clients keep working with the frozen list; the release notes ask to update them.

### The brake per country

Besides the 10 % of the whole list, `scripts/checks/previous.py` stops the publication when one country loses more than
10 % and at least 5 of its networks in one run (NL can lose half its regions while the whole list stays within 10 %).
`--force` (the workflow's input "force") publishes it anyway.

## On the receiver

The plugin, the lite plugin and `channel-lists-update.sh` make the same choice, saved in
`/etc/channel-lists-update.conf`:

| Key | Values | Default |
|---|---|---|
| `POSITIONS` | `all`, `auto` (the positions of the tuners), `19.2E,13.0E`, a range `30W-45E` | `all`; `auto` on a weak box (MIPS, or less than 512 MB) |
| `COUNTRIES` | `auto` (the proposal), `all`, `nl,de` | `auto` |
| `CABLE_COUNTRIES`, `TERRESTRIAL_COUNTRIES` | as `COUNTRIES`, for one list | `COUNTRIES` |
| `SEARCH_LISTS` | `short`, `extended` | `short` |

- **Default and explicit choice**: the default of a box removes its key (the plugin's and the
  lite plugin's *Default of this box* and *Proposal*, `set KEY=` of the script, an empty field or `auto` for countries
  on the phone page; `auto` stays only where `COUNTRIES=` would otherwise decide), and a file with nothing left is
  removed. An explicit choice is written as it is, also when it equals the default of this box: *All satellites*
  gives `POSITIONS=all` on a box that takes all satellites anyway (and *My positions* `POSITIONS=auto` on a weak box).
  The default of the satellite list depends on the strength of the box and its limits are provisional; a key written
  only when the user chose it keeps that choice when the default of the box changes.

- **Proposal**: the country of the region or provider set in a tuner (looked up by name in the list on the box, its
  `countrycode`), else the country of the time zone; never the language. The neighbours of that country are offered as
  the border area. For a positioner the plugin proposes the visible arc (elevation at least 10° from the USALS site);
  the script offers `30W-45E`, `60W-75E` and `all`.
- **Always in the list**: a region, provider or position set in a tuner, also outside the choice. enigma2 keeps those
  settings by name and would silently jump to the first line of the list otherwise.
- The box downloads `index.json` (checked against `SHA256SUMS`), the chosen parts (each against the index), puts them
  together in the order of the index and checks the exact counts of the index. The deviation rules on the box
  (10 % of the networks, 25 % of the transponders) only compare lists of the **same choice**: a new choice changes the
  list on purpose. For chosen countries or positions they compare the numbers of the whole list in `index.json`
  with those at the last update (`whole` in `state.json`, `<file>.channel-lists-update.whole` for the script): one region less
  is an ordinary change in a small list. The backup (previous version) keeps the choice it stands for (`state.json` `previous_selection`
  in the plugin, `<file>.channel-lists-update.selection.bak` for the script and the lite plugin), so a list put back
  with "previous" is compared with the choice it was made for; a list put back is checked for its form, not for the
  minimum of the full list (a list of one country or a few positions is smaller).
- Without an index (an older results branch, a source of its own) the full list as before.
- The box strength limits (`BOX_WEAK_*` in `clients/common/channel_lists_update.py`, `WEAK_*` in the script) are
  provisional: they are set after the measurements of the performance page.
- After a change of the tuner setup the plugin updates the lists again at its next check in standby; the script follows
  at its next run (cron). "All lists for now" installs the full lists once, to set up a new tuner, region or provider.

## Neutrino and VDR

Their clients choose per country too, from the files of their own format (not from `index.json`):

- **Neutrino** (`channel-lists-update-neutrino.sh`, [neutrino.md](../users/neutrino.md#country-and-parts)): `-c nl,de` puts
  `formats/neutrino/terrestrial/<cc>.xml` together, `-C` does the same with `cables/<cc>.xml`, `-P` filters
  `satellites.xml` by position. A satellite set up in Neutrino always stays. `-c auto` is a one-time proposal: the
  country it finds is saved. Neutrino's limits (239 regions, 255 providers) hold for the list put together.
- **VDR** (`channel-lists-update-vdr.sh`, [README](../../clients/vdr/README.md)): `install --country nl` takes every
  `dvb-c/nl-*` and `dvb-t/nl-*` file, a transponder once. VDR has no region setting; `auto` is the time zone.
