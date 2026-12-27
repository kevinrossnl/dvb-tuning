# Every version of the lists

One commit per run of the generator. The newest lists are on the [results](../../tree/results) branch: use those on a
receiver.

- [CHANGELOG.md](CHANGELOG.md): the last 100 runs that changed something, one line each.
- [changelog/](changelog/): everything that changed, a file per month, with the reason of every removed line.
- [formats/enigma2/](formats/enigma2/): `satellites.xml`, `cables.xml`, `terrestrial.xml` and `atsc.xml` of that run.
- [metadata/run.json](metadata/run.json): the commit the run was made from, and the version of every source.
- `metadata/<list>-changes-full.json`: every line of the last change of that list.

**An older version:** open the [commits](../../commits/history), choose a day, and open or download the file there. To see
what changed between two days, compare the two commits.
