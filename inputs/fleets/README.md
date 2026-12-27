# Fleet lists

One file per satellite operator, with the names and positions of its satellites and the date they were read. The format is
`dvb-tuning-fleet-list`: see [Fleet lists](../../docs/sources/satellites.md#fleet-lists).

They are only used to check names and positions. A weekly job (`scripts/satellites/operators_update.py`) compares
`curated/satellites/operators.json` with them. They do not add anything to `satellites.xml`.

The files come from the maintainers and from `scripts/satellites/sec_fleets.py`, which reads the newest report of an
operator at the SEC. Do not change them in a pull request; the check refuses that.
