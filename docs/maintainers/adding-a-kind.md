# Adding a kind of list

The kinds of lists (delivery systems) are satellite, cable, terrestrial and atsc. Their names, files and folders are in one
place, [`dvbgen/deliveries.py`](../../dvbgen/deliveries.py): the value in the data (`"delivery": "cable"`), the folder
(`cables`), the file enigma2 reads (`cables.xml`) with its root and element, the unit (provider, region), the frequency
attribute and its unit, the letter in lamedb, the folder in the dvbv5 layout, the default scan flags and the source
types. The generator, the reports, the checks before publishing and the site read them there; `compare.sh`, the
receiver check and the workflows ask `python3 -m dvbgen.deliveries`.

## No default for an unknown kind

A kind that a module does not know is an error (`deliveries.UnknownDelivery`), never "the other one". So:

- a choice per kind is a table with `deliveries.pick(delivery, {...})`, not `a if delivery == CABLE else b`;
- a chain of `if delivery == ...` ends in `raise deliveries.unknown(delivery)`;
- a shell script stops when `kind_field` does not find the kind.

`tests/generator/test_deliveries.py` reads the code for a choice that breaks this and calls the modules with a kind that
does not exist. The feeds of official sources (`dvbgen/official/`) have cable, terrestrial and ATSC only: another kind is an error
there until its tables have it.

## What a new kind needs

1. One entry in `DELIVERIES` of `dvbgen/deliveries.py`. The tests then name every table without the new kind.
2. The transponder class (`dvbgen/model.py`), the matching rules (`DELIVERY_RULES` in `dvbgen/combine.py`), the port of
   enigma2's reader (`dvbgen/formats/enigma2.py`), the writer and reader (`dvbgen/formats/networkxml.py`,
   `dvbgen/outputs.py`), the value names (`dvbgen/networks.py`), the band (`dvbgen/checks.py`), the sources
   (`dvbgen/sources/`) and the namespace (`dvbgen/namespace.py`).
3. `curated/<folder>/` with the names and corrections, the page in `docs/how-it-works/` and the tests.
4. The clients: they have their own list of kinds, because they run on a receiver without this package. As done for ATSC:
   `NETWORK_FILES`, `NET_FIELDS`, `NET_REQUIRED`, `REPO_CHANGES`, `tuner_deliveries` and the options of the command line in
   `clients/common/channel_lists_update.py`; `NETWORK_KINDS` (and `COUNTRY_KINDS` when it has parts), the switch `sat_<folder>`
   and the texts in `clients/enigma2/plugin/ChannelListsUpdate/`; `has_tuner`, `set_kind` and the lists of kinds in
   `clients/shell/`.

## The clients and a kind they do not know

A client ignores a file, a line of `SHA256SUMS` and the parts in `formats/enigma2/index.json` of a kind it does not know
(tests in `tests/clients/common/test_lists_selection.py` and `tests/clients/shell/test_lists_script.py`), so the results
can have a new kind before the clients install it. A kind whose list is small needs no parts (`parts=False`).
