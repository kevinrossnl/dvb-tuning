"""dvbgen/changes.py and scripts/results/update_changelog.py: the changelog of the history branch."""
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

from dvbgen import changes
from dvbgen.formats import satxml
from dvbgen.model import Satellite, Transponder

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "tests" / "data"
spec = importlib.util.spec_from_file_location("update_changelog", ROOT / "scripts" / "results" / "update_changelog.py")
update_changelog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(update_changelog)


def tp(freq, pol=0, sr=27500000, fec=3, system=0, mod=1, **kw):
	return Transponder(freq, pol, sr, fec, system, mod, **kw)


def sat(position, name, *tps):
	return Satellite(position, name, 1, list(tps))


def test_display_name_puts_the_name_first():
	assert changes.display_name(sat(192, "19.2E Astra 1KR/1L/1M/1N")) == "Astra 1KR/1L/1M/1N 19.2E"
	assert changes.display_name(sat(-1771, "177.0W C-band NSS 9")) == "NSS 9 177.0W (C-band)"
	assert changes.display_name(sat(-1330, "133.0W Ku-band Galaxy 33")) == "Galaxy 33 133.0W (Ku-band)"
	assert changes.display_name(sat(130, "Hot Bird")) == "Hot Bird 13.0E"


def test_new_removed_and_changed_transponders():
	old = [sat(192, "19.2E Astra", tp(11914000), tp(12000000), tp(10744000, sr=22000000))]
	new = [sat(192, "19.2E Astra", tp(11914000, sr=29900000), tp(12188000, system=1), tp(10744000, sr=22000000))]
	[e] = changes.compare(old, new)
	assert e["name"] == "Astra 19.2E"
	assert e["new"] == ["12188 H (DVB-S2, 27500)"]
	assert e["removed"] == ["12000 H (DVB-S, 27500)"]
	assert e["changed"] == ["11914 H symbol rate 27500 → 29900"]
	assert changes.summary([e]) == "1 satellite changed: 1 new, 1 removed, 1 changed transponders on Astra 19.2E."


def test_technical_values_only_when_they_changed():
	old = [sat(70, "7.0E Eutelsat", tp(11000000, mod=1), tp(12000000, is_id=3, pls_code=0, t2mi_plp_id=0, t2mi_pid=4096))]
	new = [sat(70, "7.0E Eutelsat", tp(11000000, mod=2, fec=4), tp(12000000, is_id=3, pls_code=0, t2mi_plp_id=0, t2mi_pid=4098))]
	[e] = changes.compare(old, new)
	assert e["changed"] == ["11000 H FEC 3/4 → 5/6, modulation QPSK → 8PSK", "12000 H MIS 3 PLP 0 T2MI PID 4096 → 4098"]
	unchanged = changes.compare(old, old)
	assert unchanged == []


def test_small_frequency_shift_is_a_change():
	[e] = changes.compare([sat(130, "13.0E Hot Bird", tp(11013000))], [sat(130, "13.0E Hot Bird", tp(11014000))])
	assert e["new"] == [] and e["removed"] == [] and e["changed"] == ["11014 H frequency 11013 → 11014"]


def test_lines_of_one_frequency_are_each_compared():
	lines = [tp(12224000, 3, 20000000), tp(12224000, 3, 21500000), tp(12224000, 3, 21500000, system=1, mod=2),
		tp(12224000, 3, 7500000)]
	old = [sat(-1190, "119.0W Dish", *lines)]
	for n, gone in enumerate(lines):
		[e] = changes.compare(old, [sat(-1190, "119.0W Dish", *lines[:n], *lines[n + 1:])])
		assert (e["new"], e["removed"], e["changed"]) == ([], [changes.short(gone)], []), n
		[e] = changes.compare([sat(-1190, "119.0W Dish", *lines[:n], *lines[n + 1:])], old)
		assert (e["new"], e["removed"], e["changed"]) == ([changes.short(gone)], [], []), n
	[e] = changes.compare(old, [sat(-1190, "119.0W Dish", *lines[:3], tp(12224000, 3, 7500000, fec=4))])
	assert (e["new"], e["removed"], e["changed"]) == ([], [], ["12224 R FEC 3/4 → 5/6"])


def test_new_removed_and_renamed_satellites():
	old = [sat(130, "13.0E Hot Bird", tp(11000000)), sat(-50, "5.0W Eutelsat 5 West", tp(11100000))]
	new = [sat(130, "13.0E Hot Bird 13F/13G", tp(11000000)), sat(235, "23.5E Astra 3C", tp(11739000), tp(11778000))]
	e = changes.compare(old, new)
	assert [x["position"] for x in e] == [-50, 130, 235]  # west to east
	assert e[0]["status"] == "removed" and e[2]["status"] == "new"
	assert e[1]["renamed_from"] == "Hot Bird 13.0E"
	text = changes.summary(e)
	assert text == ("3 satellites changed: Eutelsat 5 West 5.0W removed, Hot Bird 13F/13G 13.0E renamed (was Hot Bird "
		"13.0E), new satellite Astra 3C 23.5E (2 transponders).")
	assert changes.lines(e[0]) == ["Removed from satellites.xml."]


def test_summary_names_three_and_counts_the_rest():
	old = [sat(p, f"{p / 10:.1f}E S{p}", tp(11000000)) for p in (10, 20, 30, 40, 50)]
	new = [sat(p, f"{p / 10:.1f}E S{p}", tp(11000000), tp(12000000)) for p in (10, 20, 30, 40, 50)]
	text = changes.summary(changes.compare(old, new))
	assert text.startswith("5 satellites changed: 1 new transponder on S10 1.0E,") and text.endswith(", and 2 more.")


def test_provenance_goes_in_details_and_json():
	old = [sat(192, "19.2E Astra")]
	new = [sat(192, "19.2E Astra", tp(12188000))]
	prov = {(192, "12188 H"): ["lyngsat", "receiver scans"]}
	entries = changes.compare(old, new, prov)
	md = changes.markdown(entries)
	assert "<details><summary>Sources</summary>" in md and "- 12188 H: lyngsat, receiver scans" in md
	data = changes.as_json(entries)
	assert data["satellites"][0]["sources"] == ["lyngsat", "receiver scans"]


def test_load_provenance_groups_receiver_scans(tmp_path):
	p = tmp_path / "p.json"
	p.write_text(json.dumps([{"position": 192, "transponder": "12188 H", "sources": ["anna/vusolo4k", "lyngsat", "bob/x"]}]))
	assert changes.load_provenance(str(p)) == {(192, "12188 H"): ["lyngsat", "receiver scans"]}
	assert changes.load_provenance(str(tmp_path / "missing.json")) == {}


def test_no_changes():
	s = [sat(192, "19.2E Astra", tp(11914000))]
	assert changes.markdown(changes.compare(s, s)) == "No changes.\n"
	data = changes.as_json([])
	assert data["summary"] == "No changes." and data["counts"]["satellites"] == 0


def test_markdown_escapes_names():
	new = [sat(192, "19.2E A|B `x` <b>", tp(11000000))]
	md = changes.markdown(changes.compare([sat(192, "19.2E A|B `x` <b>")], new))
	assert "A\\|B \\`x\\` &lt;b&gt;" in md and "<b>" not in md


def test_the_time_of_a_list_is_without_its_commit():
	when = "Thursday, 24th of December 2026 10:22:00 [UTC]"
	for header in (when, f"{when}, commit {'af2d3c5b' * 5}"):
		assert changes.created(f"<!--\n\tFile created on {header}\n-->\n") == when


def test_order_is_stable():
	old = [sat(192, "19.2E Astra", *[tp(f) for f in (11000000, 12000000)])]
	new = [sat(192, "19.2E Astra", *[tp(f) for f in (12500000, 11500000, 10800000)])]
	a = changes.markdown(changes.compare(old, new))
	b = changes.markdown(changes.compare(list(reversed(old)), [sat(192, "19.2E Astra", *reversed(new[0].transponders))]))
	assert a == b
	assert a.index("10800 H") < a.index("11500 H") < a.index("12500 H")


def test_json_has_every_line_and_the_extract_is_compact():
	old = [sat(192, "19.2E Astra")]
	new = [sat(192, "19.2E Astra", *[tp(10700000 + i * 10000) for i in range(30)])]
	data = changes.as_json(changes.compare(old, new), "a", "b")
	item = data["satellites"][0]
	assert data["format"] == 1 and data["old_created"] == "a" and data["new_created"] == "b"
	assert item["name"] == "Astra 19.2E" and item["position"] == 192 and item["new"] == 30
	assert len(item["lines"]) == 30 and "more_lines" not in item  # every line; the receivers get an extract
	small = changes.for_receivers(data, "satellites-changes.json")["satellites"][0]
	assert len(small["lines"]) == changes.MAX_LINES and small["more_lines"] == 30 - changes.MAX_LINES


def test_command_line_between_the_snapshots(tmp_path):
	md, js = tmp_path / "CHANGES.md", tmp_path / "changes.json"
	r = subprocess.run([sys.executable, "-m", "dvbgen", "changes", "--old", str(DATA / "openpli-satellites.xml"),
		"--new", str(DATA / "oe-alliance-satellites.xml"), "--out", str(md), "--json", str(js)],
		cwd=ROOT, capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	data = json.loads(js.read_text())
	assert data["counts"]["satellites"] > 0 and md.read_text().startswith("**")
	first = subprocess.run([sys.executable, "-m", "dvbgen", "changes", "--old", str(tmp_path / "none.xml"),
		"--new", str(DATA / "oe-alliance-satellites.xml"), "--json", str(js)], cwd=ROOT, capture_output=True, text=True)
	assert first.returncode == 0 and first.stdout.startswith("First version:")
	assert json.loads(js.read_text())["first_version"] is True


def log_after(*runs, before=None, **options):
	"""The files of the changelog after these runs (CHANGES.md, the changes files, when)."""
	files = dict(before or {})
	for md, data, when in runs:
		files.update(update_changelog.update(files, md, data, when, **options))
	return files


def entries_of(files, month="2026-12"):
	"""The entries of a month, newest first."""
	return ["## " + e for e in files[f"changelog/{month}.md"].split("\n## ")[1:]]


ONE = [{"counts": {"satellites": 1, "new_transponders": 1}}]


def test_the_changelog_has_a_file_per_month_and_a_line_per_run():
	files = log_after(*((f"**run {n}**\n\n### Astra 19.2E\n\n- New: 1{n} H\n", ONE, when) for n, when in enumerate(
		("2026-11-30 23:50 UTC", "2026-12-01 12:00 UTC", "2026-12-02 12:00 UTC", "2026-12-03 12:00 UTC"))), limit=3)
	assert sorted(files) == ["CHANGELOG.md", "changelog/2026-11.md", "changelog/2026-12.md"]
	assert [e.splitlines()[0] for e in entries_of(files)] == ["## 2026-12-03 12:00 UTC", "## 2026-12-02 12:00 UTC", "## 2026-12-01 12:00 UTC"]
	assert files["changelog/2026-12.md"].startswith("# Changes of 2026-12\n") and "**run 0**" in files["changelog/2026-11.md"]
	assert files["CHANGELOG.md"].startswith("# Changelog of satellites.xml, cables.xml, terrestrial.xml and atsc.xml\n")
	runs = update_changelog.runs_of(files["CHANGELOG.md"])
	assert len(runs) == 3  # the oldest one is only in its month
	assert runs[0] == "- [2026-12-03 12:00 UTC](changelog/2026-12.md#2026-12-03-1200-utc): satellites 1 new"
	# a run without changes leaves everything as it was (no other changelog in the commit)
	assert update_changelog.update(files, "No changes.\n", [{"counts": {"satellites": 0}}], "2026-12-04 12:00 UTC") == {
		"CHANGELOG.md": files["CHANGELOG.md"]}
	first = log_after(("First version: 2 satellites, 3 transponders.\n", [{"first_version": True, "counts": {}}], "2026-12-01 10:00 UTC"))
	assert "First version" in entries_of(first)[0] and "satellites first version" in first["CHANGELOG.md"]


def test_a_full_file_of_a_month_is_closed_and_a_second_part_begins():
	text = "x" * 400
	runs = [(f"**{n}** {text}\n", ONE, f"2026-12-{n:02d} 12:00 UTC") for n in range(1, 8)]
	files = log_after(*runs, max_bytes=1500)
	parts = ["changelog/2026-12.md", "changelog/2026-12-2.md", "changelog/2026-12-3.md"]
	assert sorted(files) == sorted(["CHANGELOG.md", *parts])
	assert all(len(files[p].encode()) <= 1500 for p in parts)
	assert [re.findall(r"^## 2026-12-(\d\d)", files[p], re.M) for p in parts] == [["03", "02", "01"], ["06", "05", "04"], ["07"]]
	assert "[The part before](2026-12.md)" in files[parts[1]] and "[The part before](2026-12-2.md)" in files[parts[2]]
	assert "(changelog/2026-12-3.md#2026-12-07-1200-utc)" in files["CHANGELOG.md"]
	assert "(changelog/2026-12.md#2026-12-01-1200-utc)" in files["CHANGELOG.md"]


def large_run(tmp_path, regions, lines=3):
	"""The files of a run that removed this many regions: as `dvbgen networks` and keep-changes write them. -> (arguments, names)"""
	from dvbgen import network_changes as netchanges
	from dvbgen.model import TERRESTRIAL
	names = [f"Place {i:04d}" for i in range(regions)]
	entries = [{"key": f"SE-{i}", "name": name, "status": "removed", "new": [], "removed": [f"{474 + 8 * n} MHz" for n in range(lines)], "changed": [],
		"transponders": 0, "now_in": [("se:in-use", "Sweden: all channels in use")], "why": [{"line": f"{474 + 8 * n} MHz", "reason": "too_few_sources",
		"last_sources": [f"list-{i:04d}"]} for n in range(lines)]} for i, name in enumerate(names)]
	when = "2026-12-14 12:00 UTC"
	quiet = {"format": 1, "generated": when, "counts": {"satellites": 0}, "satellites": [], "summary": "No changes.", "first_version": False}
	for name, data in (("satellites-changes.json", quiet), ("terrestrial-changes.json", netchanges.as_json(entries, TERRESTRIAL, generated=when)),
			("terrestrial-regions.json", {"regions": [{"id": "se:in-use", "key": "SE-x", "name": "Sweden: all channels in use"}]})):
		(tmp_path / name).write_text(json.dumps(data))
	(tmp_path / "CHANGES.md").write_text("## Satellites (satellites.xml)\n\nNo changes.\n\n" + netchanges.markdown(entries, TERRESTRIAL))
	changes.keep_last_run(str(tmp_path), None)
	return [str(tmp_path / "none"), str(tmp_path / "log"), str(tmp_path / "CHANGES.md"), str(tmp_path / "satellites-changes.json"), when,
		"--also", str(tmp_path / "terrestrial-changes.json")], names


def test_the_changelog_has_every_region_of_a_run_and_changes_md_says_where_the_rest_is(tmp_path):
	args, names = large_run(tmp_path, 250)
	assert update_changelog.main(args) == 0
	md, log = (tmp_path / "CHANGES.md").read_text(), (tmp_path / "log" / "changelog" / "2026-12.md").read_text()
	assert md.count("\n### ") == changes.MAX_NETWORKS_MD and "And 150 regions more with 450 changed transponders" in md
	assert "`metadata/terrestrial-changes-full.json`" in md and "/tree/history/changelog)" in md
	assert re.findall(r"(?m)^#### (.*)$", log) == names and "And 150" not in log
	last = log[log.index("#### Place 0249"):]
	assert last == ("#### Place 0249\n\n- Removed from terrestrial.xml. Now in: Sweden: all channels in use.\n"
		"- 474 MHz, 482 MHz, 490 MHz: No source lists it any more. Last listed by list-0249.\n")
	assert log.count("No source lists it any more.") == 250


def test_one_very_large_run_goes_on_in_the_next_files_of_the_month(tmp_path):
	args, names = large_run(tmp_path, 250)
	before = {"changelog/2026-12.md": "# Changes of 2026-12\n\n## 2026-12-01 12:00 UTC\n\nolder\n", "CHANGELOG.md": ""}
	full, regions = json.loads((tmp_path / "terrestrial-changes-full.json").read_text()), {"se:in-use": "Sweden"}
	files = update_changelog.update(before, (tmp_path / "CHANGES.md").read_text(), [full], "2026-12-14 12:00 UTC", max_bytes=9000, names=regions)
	months = [p for p in files if p != "CHANGELOG.md"]
	assert months == [f"changelog/2026-12-{n}.md" for n in range(2, len(months) + 2)] and len(months) > 3  # the older file stays as it is
	assert all(len(files[p].encode()) <= 9000 for p in months)
	assert [n for p in months for n in re.findall(r"(?m)^#### (.*)$", files[p])] == names
	assert "(changelog/2026-12-2.md#2026-12-14-1200-utc)" in files["CHANGELOG.md"]
	assert "Continued in [the next file](2026-12-3.md)." in files[months[0]] and "Continued in" not in files[months[-1]]
	assert "\n## 2026-12-14 12:00 UTC, continued\n\n### Terrestrial (terrestrial.xml), continued\n\n#### Place" in files[months[1]]
	# the next run goes on top of the last file
	later = update_changelog.update({**before, **files}, "**x**\n", ONE, "2026-12-15 12:00 UTC", max_bytes=9000)
	assert set(later) - {"CHANGELOG.md"} <= {months[-1], f"changelog/2026-12-{len(months) + 2}.md"}
	# a line is never cut, also when one region alone is larger than a file
	text = "## w\n\n### L\n\n#### R\n\n" + "".join(f"- line {i}\n" for i in range(3000))
	parts = update_changelog.pieces(text, 5000)
	assert all(len(p) <= 5000 for p in parts) and [x for p in parts for x in p.splitlines() if x.startswith("- ")] == [f"- line {i}" for i in range(3000)]


def test_changelog_takes_the_sections_of_cable_and_terrestrial(tmp_path):
	"""CHANGES.md has a section per file; in the changelog they sit one level under the date of the run, and a run counts
	as a change when any of the files changed."""
	md = ("## Satellites (satellites.xml)\n\nNo changes.\n\n## Cable (cables.xml)\n\n**1 provider changed: ...**\n\n"
		"### Kabel A\n\n- New: 314 MHz 6900 kS/s\n\n## Terrestrial (terrestrial.xml)\n\nNo changes.\n")
	none, cable = {"counts": {"satellites": 0}}, {"file": "cables.xml", "counts": {"networks": 1, "new_transponders": 1, "removed_transponders": 2}}
	files = log_after((md, [none, cable], "2026-12-14 12:00 UTC"))
	(entry,) = entries_of(files)
	assert "\n### Cable (cables.xml)\n" in entry and "\n#### Kabel A\n" in entry
	assert files["CHANGELOG.md"].endswith("): cables 1 new, 2 removed\n")
	for name, text in {"CHANGES.md": md, "s.json": json.dumps(none), "c.json": json.dumps(cable)}.items():
		(tmp_path / name).write_text(text)
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "results" / "update_changelog.py"), str(tmp_path / "none"), str(tmp_path / "log"),
		str(tmp_path / "CHANGES.md"), str(tmp_path / "s.json"), "2026-12-14 12:00 UTC", "--also", str(tmp_path / "c.json"),
		"--also", str(tmp_path / "missing.json")], capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	assert update_changelog.read_before(tmp_path / "log") == files


def test_parse_satellites_from_satxml_roundtrip():
	sats = [sat(192, "19.2E Astra", tp(11914000))]
	assert changes.compare(satxml.parse(satxml.format(sats)), sats) == []


def test_changes_json_has_the_time_of_the_run(tmp_path):
	import os
	from dvbgen import changes as ch
	old = tmp_path / "old.xml"
	new = tmp_path / "new.xml"
	data = open(os.path.join(os.path.dirname(__file__), "..", "data", "openpli-satellites.xml")).read()
	old.write_text(data)
	new.write_text(data)
	_, j = ch.run(str(old), str(new), generated="2026-12-13 14:35 UTC")
	assert j["generated"] == "2026-12-13 14:35 UTC"
	_, j = ch.run(str(tmp_path / "missing.xml"), str(new))
	assert j["generated"].endswith("UTC") and j["generated"][:4].isdigit()


def network_changes(generated, checked, networks=1):
	return {"file": "cables.xml", "generated": generated, "checked": checked, "summary": "2 new transponders on Kabel|A.",
		"counts": {"networks": networks}}


T0, T1, T2, T3 = (f"2026-12-14 {hour}:00 UTC" for hour in (10, 12, 14, 16))
QUIET = {"generated": T0, "checked": T2, "counts": {"satellites": 1}}
CABLE_MD = "## Satellites (satellites.xml)\n\nNo changes.\n\n## Cable (cables.xml)\n\n**2 new transponders on Kabel A.**\n"


FIRST = ("First version: 2 satellites.\n", [{"first_version": True, "counts": {}}], T0)


def test_a_cable_change_whose_run_did_not_reach_the_history_branch_is_added_by_the_next_run():
	"""The run of T1 pushed results and failed on history. The run of T2 compares cable with results: no change since T1,
	and the changelog of history ends at T0."""
	files = log_after(FIRST, (f"Last change: {T1}. Checked again: {T2}, no changes since.\n\n" + CABLE_MD, [QUIET, network_changes(T1, T2)], T2))
	(entry, _first) = entries_of(files)
	assert entry.startswith(f"## {T2}\n") and "**2 new transponders on Kabel A.**" in entry
	# only once: the run after it finds the entry
	assert log_after((CABLE_MD, [dict(QUIET, checked=T3), network_changes(T1, T3)], T3), before=files) == files


def test_a_missed_cable_change_is_named_next_to_a_new_change_of_another_list():
	"""The satellites changed in the run of T2 as well, so CHANGES.md is of T2 and has no changes for cable."""
	md = "## Satellites (satellites.xml)\n\n**1 changed**\n\n## Cable (cables.xml)\n\nNo changes.\n\n## Terrestrial (terrestrial.xml)\n\nNo changes.\n"
	fresh = {"generated": T2, "checked": T2, "counts": {"satellites": 1}}
	gone = {"name": "Kabel A", "status": "changed", "lines": ["Removed: 314 MHz"], "why": [{"line": "314 MHz", "reason": "same_line", "last_sources": []}]}
	entry = entries_of(log_after(FIRST, (md, [fresh, dict(network_changes(T1, T2), networks=[gone])], T2)))[0]
	assert "#### Kabel A\n\n- Removed: 314 MHz. It is one line with another one now.\n" in entry  # the whole change, not only its summary
	cable = entry[entry.index("### Cable"):entry.index("### Terrestrial")]
	assert "2 new transponders on Kabel\\|A." in cable and T1 in cable and "No changes" not in cable
	assert "### Terrestrial (terrestrial.xml)\n\nNo changes." in entry
	# a change that is in the changelog already is not named again
	later = log_after(FIRST, (CABLE_MD, [network_changes(T1, T1)], T1), (md, [fresh, network_changes(T1, T2)], T2))
	assert "### Cable (cables.xml)\n\nNo changes." in entries_of(later)[0]


def test_a_frequency_that_changes_below_the_mhz_shows_the_khz():
	assert changes.differences(tp(10758000), tp(10758500)) == ["frequency 10758.000 → 10758.500"]
	assert changes.differences(tp(10758000), tp(10759500)) == ["frequency 10758 → 10759"]
