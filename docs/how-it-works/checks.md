# Checks before publishing

Every results run checks its own output before it publishes. One error and nothing is published: the receivers keep the
lists of the run before.

| Check | Stops the run when | Script |
|---|---|---|
| [enigma2's reader](#enigma2s-reader) | enigma2 would skip a line or read another value than was meant | `scripts/checks/enigma2_parse.py` |
| [Output check](#output-check) | a satellite has no transponders, or a value can not exist | `check_output.py` in `scripts/satellites/` and `scripts/cables-terrestrial/` |
| [Previous version](#comparison-with-the-previous-version) | too much changed in one run | `scripts/checks/previous.py` |
| Other formats | a file is wrong for the program it is made for | `scripts/results/export_format.py` |
| [Published files](#published-files) | a file is missing, empty, too big or does not fit the others | `scripts/results/check_published.py` |

*Force* (a run by hand) skips only the comparison with the previous version. A change of the code also has to pass the
[fast tests](results-and-branches.md#when-it-runs).

## enigma2's reader

enigma2 does not check its lists. It silently uses a default for a value it can not read. So the run reads the lists, the files
per source and the services with enigma2's own rules (`dvbgen/formats/enigma2.py`). The rules are ported from `lib/dvb/db.cpp`;
OpenATV and OpenPLi have the same functions there.

It is an error when:

- enigma2 would drop a transponder: a frequency, symbol rate or polarization that is missing or 0;
- a satellite has no name or no valid position, or a position or name is listed twice;
- an attribute is unknown or empty, or a number can not be read completely (`"12.5"`, `"3 "`);
- a value arrives different from what the generator meant. A root PLS code is compared as its gold code.

enigma2 reads `/etc/enigma2/satellites.xml`, and `/etc/tuxbox/satellites.xml` when that file does not exist.

## Output check

An **error** stops the run. A **warning** is published. It is in `reports/<kind>.md` under "Output
check", and on the page of its country or position under "Check these lines".

**Satellite.** A satellite without transponders is an error. Two warnings are a reason to look, because both names can be right:

- two satellite names on the same real position;
- a name with another position than its entry ("19.2E ..." on another position).

**Frequencies of cable and terrestrial.** A line outside these limits is an error (`FREQUENCY_LIMITS` in `dvbgen/model.py`):

| | Lowest | Highest | Why |
|---|---|---|---|
| cable | 47 MHz | 999 MHz | from the start of the cable band; enigma2 divides a frequency of 1 GHz or more by 10 |
| terrestrial | 47 MHz | 862 MHz | from VHF band I to the end of UHF band V |

The limits are wide on purpose. They catch a unit error, but not a line some country really uses, such as DTMB in VHF band I in
China. Whether a band is still in use is another rule: [Band limits](cables-terrestrial-values.md#band-limits).

**Impossible values** (`dvbgen/plausibility.py`) are errors. A line of a source with a value outside the limits of `dvbgen/model.py` is
already left out before the vote, and reported.

| | Impossible |
|---|---|
| satellite | a downlink below 2 GHz or above 22.2 GHz |
| satellite | a symbol rate below 50 kS/s or above 100 MS/s |
| satellite | an input stream or T2MI PLP above 255, a T2MI PID above 8191, or a PLS code above 262142 |
| satellite | a polarization, system, modulation or code rate enigma2 does not have |
| cable | a symbol rate below 100 kS/s or above 8 MS/s |
| cable | a modulation, code rate, inversion or system enigma2 does not have; 6 (`QAM_AUTO`) is allowed |
| terrestrial | any value enigma2 does not have, or a PLP outside 0-255 |

**Doubtful values** are warnings, because such lines often still tune:

- a code rate the standard does not define for the modulation;
- a downlink outside the C, Ku and Ka band, or carriers that overlap;
- a cable symbol rate just too wide for 8 MHz;
- a channel off the UHF raster.

## Comparison with the previous version

`scripts/checks/previous.py` checks every list as a receiver does, and compares it with the previous version. It is an error
when:

- more than 10 % of the positions, providers or regions are gone;
- there are more than 25 % fewer transponders, or more than twice as many;
- more than 10 % of the transponders have other values;
- one country lost more than 10 % and at least 5 of its networks ([lists per country](lists-per-country.md#the-brake-per-country)).

While `pre_launch` is true in `curated/launch.json`, the changed numbers of `cables.xml` and `terrestrial.xml` are only a warning.

## Published files

`scripts/results/check_published.py` looks at the complete folder, after the checksums are made (`dvbgen/published.py`):

- every file that belongs to a published list is there. A missing file that receivers read is an error, another one a warning;
- every JSON file can be read, and the known ones have their keys. Some may be empty, for example when nothing changed;
- the files of `provenance/<kind>/` have exactly the lines of their list, with the same values. An entry without sources must have `kept_days`;
- every list stays below the size the receivers accept ([Sizes](../maintainers/performance.md#sizes-of-the-published-lists));
- `metadata/<type>-changes.json` is at most 200 KB, because receivers read at most 256 KB;
- `index.json` is at most 256 KB, and the tables of the region names at most 1 MB;
- the reports have short, fixed names and a heading;
- a link between the pages to a file that is not there is a warning;
- `README.md` has the title of the lists of the run;
- every file has [a place and a status](../data/what-is-fixed.md) (`PUBLISHED` in `dvbgen/layout.py`);
- `SOURCES.md` names exactly the files in `sources/`;
- `SHA256SUMS` has the right checksum of every list and changes file;
- `terrestrial-official.json` lists every terrestrial feed that is published.
