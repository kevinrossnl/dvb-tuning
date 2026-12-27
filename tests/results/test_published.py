"""Every published file of the results branch filled, consistent and in a fixed format (dvbgen/published.py,
scripts/results/check_published.py): the check catches what the branch had on 2026-12-18 (a provenance with the folded
sites, a report file named after a sentence, the title of satellites.xml alone, Ofcom "not available" next to its feed),
and passes on a folder made by scripts/results/compare.sh. Also the short report names, the title, the changes files that keep
the last change, and the receiver tool that does not show a change of before again."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
from test_compare import ct_inputs, run, workdir  # noqa: E402

from dvbgen import changes, feed, layout, networks, provenance, published, report  # noqa: E402
from dvbgen.formats import satxml  # noqa: E402
from dvbgen.model import TERRESTRIAL, Network, Observation, TerrestrialTransponder  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CHECK = ROOT / "scripts" / "results" / "check_published.py"


def texts(folder):
	return [f.text for f in published.check(str(folder))]


def as_published_before(tmp_path):
	"""A small results folder with the faults of the results branch of 2026-12-18 19:18 UTC (flat, as compare.sh writes
	it; the test puts it in the layout of the branch)."""
	out = tmp_path / "res"
	(out / "reports").mkdir(parents=True)
	(out / "sources" / "terrestrial").mkdir(parents=True)
	net = Network("SE-allchannelsinuse", "Sweden: channels in use", "SWE", 5, [TerrestrialTransponder(490000000)])
	(out / "terrestrial.xml").write_text(networks.write(TERRESTRIAL, [net]), encoding="utf-8")
	entry = {"network": net.key, "name": net.name, "transponder": "490 MHz", "sources": ["se-teracom"], "fields": {},
		"disputed": [], "from": ["SE-nacka"]}
	folded = dict(entry, network="SE-nacka", name="Nacka", **{"in": [net.key]})
	del folded["from"]
	(out / "terrestrial-provenance.json").write_text(json.dumps([entry, folded]))
	(out / "terrestrial-changes.json").write_text(json.dumps({"format": 1, "delivery": "terrestrial", "file": "terrestrial.xml",
		"generated": "2026-12-18 19:18 UTC", "summary": "No changes.", "first_version": False, "counts": {"networks": 0},
		"networks": []}))
	(out / "reports" / "terrestrial-regions-per-country-folded-sites-still-in-data-names-json-not-used-while-they-are.md").write_text(
		"# Terrestrial (terrestrial.xml): Terrestrial: regions per country\n")
	(out / "README.md").write_text("# satellites.xml: differences between sources\n")
	(out / "sources" / "terrestrial" / "gb-ofcom.xml").write_text("<x/>")
	(out / "SOURCES.md").write_text("| Ofcom | x | terrestrial feed `terrestrial/gb-ofcom.json` | t | a | 2026-12-18 |\n")
	(out / "terrestrial-official.json").write_text(json.dumps({"countries": [{"country": "GB", "source": "Ofcom",
		"page": "https://www.ofcom.org.uk/tv-radio-and-on-demand/coverage-and-transmitters/transmitter-frequency",
		"state": "not available (refused from GitHub Actions (HTTP 403, bot protection; tested 2026-12-14), not worked around)"}]}))
	(out / "satellites-reception.json").write_text(json.dumps({"format": 1, "generated": "2026-12-18", "min_accounts": 3,
		"scan_max_age_days": 90, "dish_bands": ["up to 60 cm"], "cells": []}))
	(out / "broken.json").write_text("{")
	return out


def test_the_check_catches_what_the_results_branch_had(tmp_path):
	out = as_published_before(tmp_path)
	layout.apply(str(out))
	found = texts(out)
	expected = [
		"broken.json: not valid JSON",
		"terrestrial-changes.json: missing top-level keys checked",
		"terrestrial-official.json: missing top-level keys format, about, feeds",
		"provenance/terrestrial: 2 entries for 1 lines of terrestrial.xml",
		"provenance/terrestrial: 1 names that terrestrial.xml does not have, for example Nacka",
		"reports/terrestrial-regions-per-country-folded-sites-still-in-data-names-json-not-used-while-they-are.md: not a short",  # 2
		"the heading repeats a part: # Terrestrial (terrestrial.xml): Terrestrial: regions per country",
		"README.md: the title is '# satellites.xml: differences between sources', expected '# DVB lists: terrestrial'",  # 4
		"sources/terrestrial/gb-ofcom.xml: not named in SOURCES.md",
		"SHA256SUMS: missing",
		"terrestrial-official.json: the feed gb-ofcom (sources/terrestrial/gb-ofcom.xml) is not listed",  # 5
		"terrestrial-official.json: GB Ofcom is \"not available (refused from GitHub Actions",
	]
	for text in expected:
		assert any(text in f for f in found), (text, found)
	assert not any("satellites-reception.json" in f for f in found)  # no cell yet is allowed
	r = subprocess.run([sys.executable, str(CHECK), str(out)], capture_output=True, text=True)
	assert r.returncode == 1 and "errors in the published files" in r.stdout
	assert subprocess.run([sys.executable, str(CHECK)], capture_output=True, text=True).returncode == 2


def test_the_check_passes_on_a_results_folder_of_compare_sh(tmp_path):
	"""A run with satellites, cable and terrestrial as the results workflow makes it (compare.sh, then the checksums)."""
	work = workdir(tmp_path)
	# a satellite transponder that two sources give, so that the satellite-only formats have a file too
	astra = next(s for s in satxml.read(str(ROOT / "tests" / "data" / "oe-alliance-satellites.xml")) if s.position == 192)
	feed.write(str(work / "inputs" / "feeds" / "lyngsat.json"), [Observation("x", 192, "Astra", tp)
		for tp in astra.transponders[:3]], "lyngsat", "2026-12-12")
	(work / "LICENSE").write_text("GPL\n")
	ct_inputs(work)
	run(work)
	out = work / "out"
	assert subprocess.run([sys.executable, str(ROOT / "scripts" / "results" / "layout.py"), "out"], cwd=work).returncode == 0
	assert subprocess.run([sys.executable, "-m", "dvbgen", "run-info", "finish", "out", "--open", "open"], cwd=work).returncode == 0
	assert subprocess.run([sys.executable, "scripts/results/version.py", "sums", "out"], cwd=work).returncode == 0
	# compare.sh had no transmitter lists to check, and no positions of satellites
	assert [(f.level, f.text) for f in published.check(str(out))] == [("warning", f"{p}: missing") for p in
		("formats/enigma2/atsc.xml", "metadata/terrestrial-official.json")]
	assert (out / "README.md").read_text().startswith("# DVB lists: satellites, cable and terrestrial\n\nMade ")
	r = subprocess.run([sys.executable, str(CHECK), str(out)], capture_output=True, text=True)
	assert r.returncode == 0, r.stdout
	every_file_is_missed(out)
	# a damaged provenance stops it
	path = out / "provenance" / "cables" / "de.json"
	prov = json.loads(path.read_text())
	path.write_text(json.dumps({**prov, "networks": prov["networks"] * 2}))
	assert any("provenance/cables: 2 entries for 1 lines of cables.xml" in t for t in texts(out))


def every_file_is_missed(out):
	"""Each file that belongs to the lists is missed: an error when receivers read it. An empty one is no file either."""
	lists = ["satellites.xml", "cables.xml", "terrestrial.xml"]
	wanted = {p: level for p, level in published.expected(lists).items() if (out / p).exists()}
	read_by_receivers = {"formats/enigma2/index.json", "formats/vdr/SHA256SUMS", "formats/neutrino/neutrino.tar.gz",
		"metadata/satellites-changes.json", "metadata/terrestrial-regions.json", "metadata/cables-region-map.json"}
	assert read_by_receivers <= {p for p, level in wanted.items() if level == "error"} and len(wanted) > 25
	for path, level in wanted.items():
		if path.endswith(".xml"):
			continue  # without the list its other files are not expected
		(out / path).rename(out / "aside")
		found = [(f.level, f.text) for f in published.check_expected(str(out)) if path in f.text]
		(out / "aside").rename(out / path)
		assert found == [(level, f"{path}: missing")], path
	(out / "formats" / "enigma2" / "satellites.xml").rename(out / "aside")
	assert ("error", "formats/enigma2/satellites.xml: missing") in [(f.level, f.text) for f in published.check(str(out))]
	(out / "aside").rename(out / "formats" / "enigma2" / "satellites.xml")
	for name in ("terrestrial-regions.json", "cables-region-map.json", "left-out.json"):
		text = (out / "metadata" / name).read_text()
		(out / "metadata" / name).write_text("{}")
		assert f"{name}: empty" in texts(out)
		(out / "metadata" / name).write_text(text)


def test_the_tables_receivers_read_are_below_their_limits(tmp_path):
	sys.path.insert(0, str(ROOT / "clients" / "common"))
	import channel_lists_update as client
	index, table = "formats/enigma2/index.json", "metadata/terrestrial-regions.json"
	assert published.TABLE_LIMITS[index] == client.INDEX_MAX_BYTES
	assert {limit for path, limit in published.TABLE_LIMITS.items() if path != index} == {client.REGION_TABLE_MAX_BYTES}
	for path, size in ((index, 256 * 1024 + 1), (table, 950 * 1024)):
		(tmp_path / path).parent.mkdir(parents=True)
		(tmp_path / path).write_bytes(b" " * size)
	assert [(f.level, f.text.split(":")[0]) for f in published.check_list_sizes(str(tmp_path))] == [("error", index),
		("warning", table)]


def test_a_line_that_waits_for_its_source_is_no_line_without_a_reason(tmp_path):
	"""The retention keeps it without counting a day (kept_days 0)."""
	lists = tmp_path / "formats" / "enigma2"
	lists.mkdir(parents=True)
	(lists / "atsc.xml").write_text('<locations>\n\t<atsc name="United States: Ohio" flags="1">\n'
		'\t\t<transponder frequency="473000000" modulation="6" />\n\t</atsc>\n</locations>\n')
	entry = {"network": "US-ohio", "name": "United States: Ohio", "transponder": "473 MHz", "line": "473 MHz 8VSB", "sources": [], "fields": {}, "disputed": []}
	path = Path(provenance.path_of(str(tmp_path), "atsc"))
	for entries, wrong in (([dict(entry, kept_days=0)], 0), ([entry], 1)):
		provenance.store(str(path), "atsc", entries)
		assert len(published.check_provenance(str(tmp_path))) == wrong


def test_the_workflow_checks_the_published_files_after_the_checksums():
	workflow = (ROOT / ".github" / "workflows" / "results.yml").read_text()
	sums = workflow.index("run: python3 scripts/results/version.py sums out")
	assert workflow.index("run: python3 scripts/results/layout.py out") < sums
	check = workflow.index("run: python3 scripts/results/check_published.py out")
	upload = workflow.index("name: publish\n")
	assert sums < check < upload


def test_report_files_get_short_fixed_names_and_a_clean_heading(tmp_path):
	"""The name came from the summary sentence of the folded block."""
	summary = "657 folded sites still in curated/terrestrial/names.json (not used while they are folded)"
	section = ("## Terrestrial (terrestrial.xml)\n\n### Terrestrial: regions per country\n\n<details>\n<summary>" + summary
		+ "</summary>\n\n" + "x, " * 9000 + "\n</details>\n")
	out = report.arrange("# T\n\n" + section, None, details=tmp_path)
	names = os.listdir(tmp_path / "reports")
	assert names == ["terrestrial-regions-per-country-folded.md"]
	assert (tmp_path / "reports" / names[0]).read_text().startswith("# Terrestrial (terrestrial.xml): regions per country\n\n" + summary)
	assert "(reports/terrestrial-regions-per-country-folded.md)" in out
	assert published.check_report(str(tmp_path)) == []
	long = "### Terrestrial: a very long heading with many words about everything that happened today in this run"
	name = report.detail_name("terrestrial", "## Terrestrial (terrestrial.xml)", long, "Show the 3 lines")
	assert published.REPORT_NAME.match(name + "-2.md") and len(name + "-2.md") <= published.REPORT_NAME_MAX
	assert report.detail_name("cables", "## Output check: all", "### Cable (cables.xml)", "Show the 2056 lines") \
		== "cables-output-check-all-lines"


def test_the_readme_title_names_the_lists_of_the_run():
	"""The README covers three lists, not satellites.xml alone."""
	text = "# satellites.xml: differences between sources\n\nSatellites (satellites.xml): sources a.\n\n## Run\n\n- Date: today\n"
	files = [("satellites.xml", "the output"), ("cables.xml", "cable"), ("terrestrial.xml", "terrestrial"), ("CHANGES.md", "x")]
	out = report.arrange(text, files)
	assert out.startswith("# Results: satellites.xml, cables.xml and terrestrial.xml\n\nWhat this run made from all sources")
	assert "Satellites (satellites.xml): sources a." in out
	assert report.arrange(text, [("satellites.xml", "the output")]).startswith("# Results: satellites.xml\n")
	assert report.arrange(text, None).startswith("# satellites.xml: differences between sources")  # no files: as it was


def changes_file(generated, counts=0, **extra):
	return {"format": 1, "generated": generated, "summary": "No changes." if not counts else "1 changed", "first_version": False,
		"counts": {"satellites": counts, "new_transponders": counts}, "satellites": [{"position": 192}] if counts else [], **extra}


def test_the_changes_files_keep_the_last_run_that_changed_something(tmp_path):
	"""A run without changes keeps the changes of before and only sets "checked"."""
	out, previous = tmp_path / "out", tmp_path / "open"
	out.mkdir()
	previous.mkdir()
	(previous / "previous-satellites-changes.json").write_text(json.dumps(changes_file("2026-12-18 10:00 UTC", 2, checked="2026-12-18 11:00 UTC", kept=3)))
	(previous / "previous-CHANGES.md").write_text("Last change: 2026-12-18 10:00 UTC. Checked again: 2026-12-18 11:00 UTC, no changes since.\n\n## Satellites (satellites.xml)\n\n**1 changed**\n")
	(out / "satellites-changes.json").write_text(json.dumps(changes_file("2026-12-18 12:00 UTC", 0, kept=1)))
	(out / "CHANGES.md").write_text("## Satellites (satellites.xml)\n\nNo changes.\n")
	assert changes.keep_last_run(str(out), str(previous)) == {"satellites-changes.json": False, "CHANGES.md": False}
	data = json.loads((out / "satellites-changes.json").read_text())
	assert data["generated"] == "2026-12-18 10:00 UTC" and data["checked"] == "2026-12-18 12:00 UTC"
	assert data["counts"]["satellites"] == 2 and data["kept"] == 1  # the state of this run, the change of before
	assert changes.run_summary(data) == "no changes in this run (last change 2026-12-18 10:00 UTC)"
	assert (out / "CHANGES.md").read_text() == ("Last change: 2026-12-18 10:00 UTC. Checked again: 2026-12-18 12:00 UTC, no "
		"changes since.\n\n## Satellites (satellites.xml)\n\n**1 changed**\n")
	# a run with a change: its own files, checked = generated
	(out / "satellites-changes.json").write_text(json.dumps(changes_file("2026-12-18 13:00 UTC", 1)))
	(out / "CHANGES.md").write_text("## Satellites (satellites.xml)\n\n**1 changed**\n")
	assert changes.keep_last_run(str(out), str(previous)) == {"satellites-changes.json": True, "CHANGES.md": True}
	data = json.loads((out / "satellites-changes.json").read_text())
	assert data["checked"] == data["generated"] == "2026-12-18 13:00 UTC" and changes.run_summary(data) == "1 changed"
	assert (out / "CHANGES.md").read_text().startswith("Last change: 2026-12-18 13:00 UTC (this run).\n\n## Satellites")
	# the first run after the change of the rules: the previous file (no "checked", no change) is not kept
	(previous / "previous-satellites-changes.json").write_text(json.dumps(changes_file("2026-12-18 09:00 UTC", 0)))
	(out / "satellites-changes.json").write_text(json.dumps(changes_file("2026-12-18 14:00 UTC", 0)))
	changes.keep_last_run(str(out), str(previous))
	assert json.loads((out / "satellites-changes.json").read_text())["generated"] == "2026-12-18 14:00 UTC"


def test_consumers_count_a_kept_change_once():
	"""The changelog of the history branch, the series of the website and the receiver tool see a kept change once."""
	sys.path.insert(0, str(ROOT / "scripts" / "results"))
	sys.path.insert(0, str(ROOT / "clients" / "common"))
	try:
		import update_changelog
		import channel_lists_update as tool
	finally:
		sys.path.remove(str(ROOT / "scripts" / "results"))
		sys.path.remove(str(ROOT / "clients" / "common"))
	kept = changes_file("2026-12-18 10:00 UTC", 2, checked="2026-12-18 12:00 UTC")
	old = {"CHANGELOG.md": "- [2026-12-18 10:00 UTC](changelog/2026-12.md#x): satellites 1 new\n", "changelog/2026-12.md": "# Changes of 2026-12\n"}
	md = "Last change: 2026-12-18 13:00 UTC (this run).\n\n## Satellites\n\n**1 changed**\n"
	assert update_changelog.update(old, md, [kept], "2026-12-18 12:00 UTC") == {"CHANGELOG.md": old["CHANGELOG.md"]}
	new = update_changelog.update(old, md, [changes_file("2026-12-18 13:00 UTC", 1, checked="2026-12-18 13:00 UTC")], "2026-12-18 13:00 UTC")
	month = new["changelog/2026-12.md"]
	assert "## 2026-12-18 13:00 UTC\n\n### Satellites" in month and "Last change" not in month
	# the receiver: the file just installed changed nothing, so nothing to show (as a file of that run without changes)
	shown = tool.this_run(kept)
	assert shown["generated"] == "2026-12-18 12:00 UTC" and shown["satellites"] == [] and not any(shown["counts"].values())
	fresh = changes_file("2026-12-18 13:00 UTC", 1, checked="2026-12-18 13:00 UTC")
	assert tool.this_run(fresh) == fresh and tool.this_run(changes_file("x", 1)) == changes_file("x", 1)


def test_the_history_counts_the_sources_of_a_kept_satellite_change_once(tmp_path):
	"""history.collect: a run without changes carries the satellites-changes-full.json of before (checked again); its
	sources are not counted for that run again."""
	from test_site import _git, satellites_xml

	from dvbgen import history
	repo = tmp_path / "history"
	repo.mkdir()
	_git(repo, "init", "-q", "-b", "history")
	change = changes_file("2026-12-16 11:30 UTC", 1)
	change["satellites"] = [{"position": 192, "sources": ["lyngsat"]}]
	runs = [("2026-12-16T11:30:00Z", satellites_xml(extra=True), dict(change, checked="2026-12-16 11:30 UTC")),
		("2026-12-18T04:30:00Z", satellites_xml(extra=True), dict(change, checked="2026-12-18 04:30 UTC"))]
	for when, text, data in runs:
		for name, content in (("satellites.xml", text.replace("Friday", when)), ("satellites-changes-full.json", json.dumps(data))):
			path = Path(layout.find(str(repo), name))
			path.parent.mkdir(parents=True, exist_ok=True)
			path.write_text(content)
		_git(repo, "add", "-A")
		_git(repo, "commit", "-q", "-m", f"results: {when}", env=dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when))
	found = history.collect(str(repo), "history")
	assert [r.sat_changes_json is not None for r in found] == [True, False]
	assert history.series(found, {})["sources_at_changes"] == [{"week": "2026-W51", "source": "lyngsat", "changes": 1}]
