"""The quality report per source (dvbgen/source_quality.py): the shares from the provenance, the age from SOURCES.md, and who
reports a change first, over runs on several days."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from dvbgen import layout, provenance, source_quality as quality

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "results" / "source_quality.py"
HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n<!--\n\tFile created on Friday, 18th of December 2026 04:18:23 [UTC]\n-->\n'


def tp(freq, fec=3, modulation=1, sr=22000000, pol=0, extra=""):
	return (f'\t\t<transponder frequency="{freq}" symbol_rate="{sr}" polarization="{pol}" fec_inner="{fec}" system="1" '
		f'modulation="{modulation}"{extra} />\n')


def run(folder, satellites, terrestrial=None, sources_md=None, prov=None):
	"""A results folder: satellites {source: lines}; terrestrial {source: labels} (region DE-berlin)."""
	(folder / "sources" / "satellites").mkdir(parents=True)
	(folder / "sources" / "terrestrial").mkdir()
	for name, lines in satellites.items():
		(folder / "sources" / "satellites" / f"{name}.xml").write_text(
			HEAD + '<satellites>\n\t<sat name="Astra" flags="1" position="192">\n' + "".join(lines) + "\t</sat>\n</satellites>\n")
	provenance.store(folder / "provenance" / "satellites", "satellite", prov or [])
	labels = sorted({x for v in (terrestrial or {}).values() for x in v})
	provenance.store(folder / "provenance" / "terrestrial", "terrestrial", [{"network": "DE-berlin", "name": "Berlin",
		"transponder": x, "sources": sorted(s for s, v in terrestrial.items() if x in v), "fields": {}, "disputed": []} for x in labels])
	if sources_md:
		(folder / "SOURCES.md").write_text(sources_md)
	return folder


def timing(report, source, kind="satellites"):
	return next(r for r in report["types"][kind]["sources"] if r["source"] == source)["timing"]


def runs(tmp_path, steps):
	"""steps: [(day, arguments of run)] -> the report of the last run."""
	previous = report = None
	for i, (day, kwargs) in enumerate(steps):
		folder = run(tmp_path / f"run{i}", **kwargs)
		report = quality.write(str(folder), str(previous) if previous else None, day)
		previous = folder
	return report


def test_a_source_that_reports_a_change_three_days_earlier_leads_by_three_days(tmp_path):
	old, new = [tp(10744000), tp(10773000)], [tp(10744000, fec=5), tp(10773000)]
	report = runs(tmp_path, [("2026-12-01", {"satellites": {"kingofsat": old, "lyngsat": old}}),
		("2026-12-02", {"satellites": {"kingofsat": new, "lyngsat": old}}),
		("2026-12-03", {"satellites": {"kingofsat": new, "lyngsat": old}}),
		("2026-12-05", {"satellites": {"kingofsat": new, "lyngsat": new}})])
	king, lyng = timing(report, "kingofsat"), timing(report, "lyngsat")
	assert (king["first"], king["lead_days"], king["later"]) == (1, 3, 0)
	assert (lyng["later"], lyng["lag_days"], lyng["first"]) == (1, 3, 0)
	text = quality.markdown(report, "satellites")
	row = next(line for line in text.splitlines() if line.startswith("| kingofsat"))
	assert [c.strip() for c in row.split("|")][8:11] == ["1", "1", "3"]
	assert report["measured_since"] == "2026-12-01"


def test_a_new_and_a_removed_line_with_another_rounding_are_one_change(tmp_path):
	base = [tp(10744000)]
	report = runs(tmp_path, [("2026-12-01", {"satellites": {"a": base + [tp(10900000)], "b": base + [tp(10901000)]}}),
		("2026-12-02", {"satellites": {"a": base + [tp(11000000)], "b": base + [tp(10901000)]}}),
		("2026-12-04", {"satellites": {"a": base + [tp(11000000)], "b": base + [tp(11001000, sr=22001000)]}})])
	a, b = timing(report, "a"), timing(report, "b")
	assert (a["first"], a["lead_days"]) == (2, 2) and (b["later"], b["lag_days"]) == (2, 2)
	assert report["types"]["satellites"]["events"] == 2


def test_the_first_run_a_source_that_was_not_read_and_auto_are_no_changes(tmp_path):
	report = runs(tmp_path, [("2026-12-01", {"satellites": {"a": [tp(10744000)], "b": [tp(10744000)]}}),
		("2026-12-02", {"satellites": {"a": [tp(10744000, fec=0)]}}),
		("2026-12-03", {"satellites": {"a": [tp(10744000, fec=0)], "b": [tp(10800000)]}})])
	assert report["types"]["satellites"]["events"] == 0
	assert timing(report, "a")["changes"] == 0 and timing(report, "b")["lead_days"] is None


def test_what_another_source_already_said_is_caught_up_without_days(tmp_path):
	report = runs(tmp_path, [("2026-12-01", {"satellites": {"a": [tp(10744000, fec=3)], "b": [tp(10744000, fec=5)]}}),
		("2026-12-02", {"satellites": {"a": [tp(10744000, fec=5)], "b": [tp(10744000, fec=5)]}})])
	a = timing(report, "a")
	assert (a["changes"], a["caught_up"], a["later"], a["lag_days"]) == (1, 1, 0, None)


def test_a_change_that_is_taken_back_does_not_count_for_a_later_one(tmp_path):
	one, two = [tp(10744000, fec=3)], [tp(10744000, fec=5)]
	report = runs(tmp_path, [("2026-12-01", {"satellites": {"a": one, "b": one}}),
		("2026-12-02", {"satellites": {"a": two, "b": one}}), ("2026-12-04", {"satellites": {"a": one, "b": one}}),
		("2026-12-10", {"satellites": {"a": one, "b": two}})])
	assert timing(report, "b")["later"] == 0 and timing(report, "b")["alone"] == 1


def test_terrestrial_goes_by_the_provenance(tmp_path):
	sat = {"satellites": {"a": [tp(10744000)]}}
	report = runs(tmp_path, [("2026-12-01", {**sat, "terrestrial": {"de-x": ["474 MHz"], "oe-alliance": ["474 MHz"]}}),
		("2026-12-02", {**sat, "terrestrial": {"de-x": ["474 MHz", "482 MHz"], "oe-alliance": ["474 MHz"]}}),
		("2026-12-09", {**sat, "terrestrial": {"de-x": ["474 MHz", "482 MHz"], "oe-alliance": ["474 MHz", "482 MHz"]}})])
	assert timing(report, "de-x", "terrestrial")["lead_days"] == 7
	assert timing(report, "oe-alliance", "terrestrial")["lag_days"] == 7


def test_old_changes_leave_the_state(tmp_path):
	events = [{"place": [192, 0, None, None], "khz": 10744000, "what": "listed", "value": True, "first": {"a": "2026-01-01"}, "held": []},
		{"place": [192, 0, None, None], "khz": 10773000, "what": "listed", "value": True, "first": {"a": "2026-12-01"}, "held": []}]
	assert [e["khz"] for e in quality.expire(events, "2026-12-22")] == [10773000]


def test_the_shares_and_the_age(tmp_path):
	prov = [{"position": 192, "transponder": "10744 H", "sources": ["kingofsat", "lyngsat", "anna/box", "anna/other"],
			"fields": {"fec_inner": ["lyngsat"], "system": ["kingofsat", "lyngsat"]}, "disputed": ["fec_inner"]},
		{"position": 192, "transponder": "10773 H", "sources": ["kingofsat"], "fields": {"fec_inner": ["kingofsat"]}, "disputed": []},
		{"position": 192, "transponder": "10788 H", "sources": ["lyngsat", "list-b"], "fields": {}, "disputed": []},
		{"position": 192, "transponder": "10800 H", "sources": [], "fields": {}, "disputed": [], "kept_days": 2}]
	md = ("| Source | Last read | File |\n|---|---|---|\n| K \\| S | 2026-12-15 | `sources/satellites/kingofsat.xml` |\n"
		"| oe | 2026-12-21 (file created on Friday, 27th of October 2026 20:01:21 [UTC]) | `sources/satellites/lyngsat.xml`, `sources/cables/x.xml` |\n")
	folder = run(tmp_path / "r", {"kingofsat": [tp(10744000), tp(10773000)], "lyngsat": [tp(10744000)]}, prov=prov, sources_md=md)
	report, state = quality.build(str(folder), None, "2026-12-22")
	rows = {r["source"]: r for r in report["types"]["satellites"]["sources"]}
	assert set(rows) == {"kingofsat", "lyngsat", "list-b", "receiver scans"}
	king = rows["kingofsat"]
	assert (king["lines"], king["in_output"], king["only_here"], king["minority"]) == (2, 2, 1, 1)
	assert (king["last_read"], king["read_days_ago"]) == ("2026-12-15", 7)
	assert (rows["lyngsat"]["only_here"], rows["lyngsat"]["data_of"]) == (0, "2026-10-27")
	# a scan that says nothing about a disputed field is not in the minority; no lead or lag for scans
	assert rows["receiver scans"]["minority"] == 0 and "timing" not in rows["receiver scans"]
	assert "anna" not in json.dumps([report, state])


def test_one_point_per_week(tmp_path):
	same = {"satellites": {"a": [tp(10744000)]}}
	report = runs(tmp_path, [("2026-12-14", same), ("2026-12-15", same), ("2026-12-22", same)])
	assert [p[0] for p in report["series"]["satellites"]["a"]] == ["2026-W51", "2026-W52"]


def test_the_script_keeps_the_state_when_the_report_fails(tmp_path):
	one = run(tmp_path / "one", {"a": [tp(10744000)]})
	assert subprocess.run([sys.executable, str(SCRIPT), str(one), "--day", "2026-12-01"]).returncode == 0
	two = run(tmp_path / "two", {"a": [tp(10744000)]})
	r = subprocess.run([sys.executable, str(SCRIPT), str(two), "--previous", str(one)], capture_output=True, text=True)
	assert r.returncode == 1 and "no quality report" in r.stderr  # no date in the results
	name = Path(layout.QUALITY_STATE)
	assert (two / name).read_bytes() == (one / name).read_bytes()
	assert not (two / "metadata" / quality.REPORT).exists()


@pytest.mark.parametrize("kind", ["satellites", "cables", "terrestrial"])
def test_the_report_names_fit_the_published_check(kind):
	from dvbgen import published
	assert published.REPORT_NAME.match(f"{kind}-source-quality.md")


def test_the_workflow_makes_the_report_between_the_layout_and_the_checksums_and_never_fails_on_it():
	yaml = pytest.importorskip("yaml")
	steps = yaml.safe_load((ROOT / ".github" / "workflows" / "results.yml").read_text())["jobs"]["compare"]["steps"]
	runs_of = [s.get("run", "") for s in steps]
	quality_step = next(i for i, r in enumerate(runs_of) if "results/source_quality.py" in r)
	previous = next(i for i, r in enumerate(runs_of) if "open/previous-results" in r)
	layout_step = next(i for i, r in enumerate(runs_of) if "results/layout.py out" in r)
	sums = next(i for i, r in enumerate(runs_of) if "version.py sums out" in r)
	assert previous < layout_step < quality_step < sums
	assert "--previous open/previous-results" in runs_of[quality_step] and "|| echo" in runs_of[quality_step]
