"""The front page of the results branch and the pages about a whole run (dvbgen/front_page.py): short, every link goes to a
file that is there, and "Needs attention" follows from the data of the run."""
import json
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_compare import ct_inputs, run, sample_satellites, workdir  # noqa: E402

from dvbgen import checks, front_page, layout, networks, provenance, report_pages, run_info  # noqa: E402
from dvbgen.formats import registry, satxml  # noqa: E402
from dvbgen.model import CABLE, CableTransponder, Network, Satellite, Transponder  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
COMMIT = "3071c9d5" * 5
STAMP = {"format": 1, "generated": "2026-12-24 00:33 UTC", "commit": COMMIT, "run": "20500000000"}


def tp(frequency):
	return Transponder(frequency, 0, 27500000, 3, 1, 2)


@pytest.fixture
def made(tmp_path, monkeypatch):
	"""A small run: two lists, rows of the report pages, a source that is there and one that is not. -> (out, open)"""
	out, opened, rows = tmp_path / "out", tmp_path / "open", tmp_path / "rows"
	for folder in (out / "sources" / "cables", opened / "network-feeds" / "cables", opened / "cables", rows):
		folder.mkdir(parents=True)
	(out / "run.json").write_text(json.dumps(STAMP))
	monkeypatch.setenv(run_info.ENV, str(out / "run.json"))
	monkeypatch.setenv(report_pages.ENV, str(rows))
	monkeypatch.setenv("CABLES_TERRESTRIAL_FEEDS_VOTE", "on")
	for name in ("GITHUB_REPOSITORY", "GITHUB_REF_NAME"):
		monkeypatch.delenv(name, raising=False)
	sats = [Satellite(192, "19.2E Astra", 1, [tp(10714000), tp(10729000)]), Satellite(382, "38.2E Ku-band Paksat", 1, [tp(11700000)]),
		Satellite(383, "38.2E C-band Paksat", 1, [tp(3700000)])]
	(out / "satellites.xml").write_text(satxml.format(sats))
	nets = [Network("XX-all", "All", "", 9, [CableTransponder(306000, 6900000)]),
		Network("NL-ziggo", "Ziggo", "NLD", 9, [CableTransponder(474000, 6900000)])]
	(out / "cables.xml").write_text(networks.write(CABLE, nets))
	provenance.write(str(out / "cables-provenance.json"), [{"network": "NL-ziggo", "name": "Ziggo", "transponder": "474 MHz 6900 kS/s",
		"sources": ["nl-ziggo", "receiver scans (2)"]},
		{"network": "XX-all", "name": "All", "transponder": "306 MHz 6900 kS/s", "sources": ["oe-alliance"]}])
	(out / "cables-changes.json").write_text(json.dumps({"format": 1, "generated": "2026-12-23 00:30 UTC", "checked": "2026-12-24 00:33 UTC",
		"first_version": False, "counts": {"networks": 3, "new_networks": 1, "removed_networks": 2, "new_transponders": 1}}))
	(out / "cables-retention.json").write_text(json.dumps({"remove_after_days": 3,
		"missing": [{"days": ["2026-12-23", "2026-12-24"]}, {"days": ["2026-12-24"]}]}))
	for name in ("CHANGES.md", "SOURCES.md", "LICENSE"):
		(out / name).write_text("x\n")
	return out, opened


def write(out, opened):
	report_pages.write(str(out))
	return front_page.write(str(out), str(opened), str(opened / "none"))


def published(out):
	"""The run in the layout of the branch, as the workflow makes it."""
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "results" / "layout.py"), str(out)], capture_output=True, text=True)
	assert r.returncode == 0, r.stderr


def anchors(text):
	return {re.sub(r"[^\w\- ]", "", line.lstrip("# ").lower()).replace(" ", "-") for line in text.splitlines() if line.startswith("#")}


def dead_links(out):
	"""Every link of a page to a file or a heading that is not there."""
	dead = []
	for page in [out / "README.md", *(out / "reports").rglob("*.md")]:
		text = page.read_text()
		for _, target in layout.LINK.findall(text):
			if re.match(r"[a-z]+:", target):
				continue
			path, _, anchor = target.partition("#")
			file = page.parent / path if path else page
			if not file.exists() or (anchor and file.is_file() and anchor not in anchors(file.read_text())):
				dead.append((page.relative_to(out).as_posix(), target))
	return dead


def test_a_real_run_has_a_short_front_page_and_no_dead_links(tmp_path):
	work = workdir(tmp_path)
	ct_inputs(work)
	(work / "LICENSE").write_text("GPL\n")
	sample_satellites(work)
	run(work)
	out = work / "out"
	published(out)
	text = (out / "README.md").read_text()
	assert len(text.splitlines()) <= 60 + len(registry.FORMATS)  # one row per format
	assert dead_links(out) == []
	assert text.startswith("# DVB lists: satellites, cable and terrestrial\n\nMade 2")
	assert "(reports/cables/de.md)" in text and "(reports/terrestrial/gb.md)" in text and "(reports/satellites/19.2e.md)" in text
	assert "atsc.xml: not made in this run" in text
	assert "[Formats](#formats)" in text
	for fmt in registry.FORMATS:  # every format of the register, also a new one (dead_links() checks the files)
		assert f"| [{fmt.title}]({fmt.folder}/) | " in text, fmt.name
		assert fmt.archive is None or f"[{fmt.archive}]({fmt.folder}/{fmt.archive})" in text, fmt.name
	pages = [p for p in (out / "reports").rglob("*.md")]
	assert {"README.md", "satellites.md", "cables.md", "terrestrial.md", "sources.md", "run.md"} <= {p.name for p in pages}
	for page in pages:  # the time, then a sentence that says what the page is
		lines = [line for line in page.read_text().splitlines() if line]
		assert lines[0].startswith("# ") and lines[1].startswith("Made 2") and lines[2].endswith((".", ".)")), page


def test_the_numbers_of_the_lists(made):
	write(*made)
	text = (made[0] / "README.md").read_text()
	assert (f"Made 2026-12-24 00:33 UTC from commit [3071c9d5](https://github.com/kevinrossnl/dvb-tuning/commit/{COMMIT}), run "
		"[20500000000](https://github.com/kevinrossnl/dvb-tuning/actions/runs/20500000000).") in text
	assert "| [satellites.xml](formats/enigma2/satellites.xml) | 3 positions | 4 | - |" in text
	assert ("| [cables.xml](formats/enigma2/cables.xml) | 2 providers | 2 | 2026-12-23: 1 provider new, 2 providers removed |") in text
	assert "[NL](reports/cables/nl.md) · [any country](reports/cables/xx.md) (2)" in text
	assert "[19.2E](reports/satellites/19.2e.md) · [all 2](reports/README.md#satellite)" in text  # 38.2E: two entries, one position


def test_only_the_formats_of_the_run_are_named(made):
	(made[0] / "vdr").mkdir()
	write(*made)
	text = (made[0] / "README.md").read_text()
	assert "| [enigma2](formats/enigma2/) | For receivers with enigma2" in text
	assert "| [VDR](formats/vdr/) | Channels.conf" not in text and "[vdr.tar.gz](formats/vdr/vdr.tar.gz)" in text
	assert "(formats/neutrino/)" not in text


def test_every_country_has_a_page_also_without_rows(made):
	report_pages.add("cables", "nl", "disagree", ("Provider", "Field"), [("Ziggo (NL-ziggo)", "FEC")] * 2)
	report_pages.add("cables", "be", "left_out", ("Provider", "Line", "Why", "Sources"), [("VOO (BE-voo)", "474 MHz", "gone", "be-voo")])  # nothing in the list any more
	out = made[0]
	write(*made)
	published(out)
	assert dead_links(out) == []
	nl, be = ((out / "reports" / "cables" / f"{c}.md").read_text() for c in ("nl", "be"))
	assert "1 provider: 1 line." in nl and "## Sources disagree (2)" in nl
	assert "(../../formats/enigma2/cables/nl.xml)" in nl and "(../../provenance/cables/nl.json)" in nl
	assert "cables.xml has no lines here in this run." in be and "## Not in the list (1)" in be
	assert "_common.xml" in (out / "reports" / "cables" / "xx.md").read_text()
	both = (out / "reports" / "satellites" / "38.2e.md").read_text()
	assert "38.2E Ku-band Paksat (382), 38.2E C-band Paksat (383): 2 lines." in both and "[38.3e.xml](" in both
	index = (out / "reports" / "README.md").read_text()
	assert "| [Netherlands (NL)](cables/nl.md) | 1 | 1 | 2 | 0 | nl-ziggo 1, receiver scans 1 |" in index
	assert "| Sources disagree, rows on the pages | 2 |" in (out / "reports" / "cables.md").read_text()


# --- needs attention ---

def a_run(sources=(), kinds=None, **more):
	kinds = {"cables": front_page.Kind("cables", 1, 1)} if kinds is None else kinds
	return front_page.Run(kinds, list(sources), {}, {}, {}, date(2026, 12, 24), **more)


def whats(run):
	return [row for row in front_page.attention(run) if "not made in this run" not in row[0]]


def test_nothing_needs_attention_when_all_is_well():
	good = front_page.Source("nl-ziggo", ["cables"], "2026-12-10", official=True)
	assert whats(a_run([good])) == []  # 14 days is not older than 14 days


def test_every_reason_comes_from_the_data():
	source = front_page.Source
	found = whats(a_run([
		source("dk-digst", ["cables"], delivered=False, official=True), source("openpli", ["cables"], delivered=False), source("openpli", ["terrestrial"], "2026-12-24"),
		source("kingofsat", ["satellites"], "2026-12-24"),
		source("lyngsat", ["satellites"], "2026-12-09"),
		source("be-voo", ["cables"], "2026-12-21", official=True, silent="it would remove lines")],
		kinds={"satellites": front_page.Kind("satellites", 1, 1, findings=[checks.Finding("warning", -375, "37.5W: 2 names")],
			waiting=[["2026-12-22"]], remove_after=3),
			"cables": front_page.Kind("cables", 1, 1, waiting=[["2026-12-23", "2026-12-24"], []], remove_after=3)}))
	assert found == [
		("dk-digst: not delivered", "-", "their countries rest on other sources"),
		("openpli (cables): not delivered", "-", "this run went without them"),
		("lyngsat: last read more than 14 days ago", "2026-12-09", "changes since then are not in the lists"),
		("be-voo: read, but does not vote (it would remove lines)", "-", "none on the lists"),
		("37.5W: 2 names", "-", "none, a warning"),
		("3 lines wait to be removed: 1 satellite, 2 cable", "2026-12-22", "they leave after 3 days without a source")]


def test_a_long_list_of_names_and_of_warnings_stays_one_row():
	many = [front_page.Source(f"s{i:02d}", ["cables"], delivered=False, official=True) for i in range(40)]
	kind = front_page.Kind("cables", 1, 1, findings=[checks.Finding("warning", 0, "x")] * 30)
	rows = whats(a_run(many, {"cables": kind}))
	assert [r[0] for r in rows] == ["s00, s01, s02, s03, s04, s05, s06, s07 and 32 more: not delivered",
		"30 warnings in the check of [cables.xml](reports/cables.md)"]


def test_an_official_source_votes_when_it_has_a_file_of_its_own(made):
	from dvbgen.official import network_feed
	out, opened = made
	line = network_feed.make_line(CABLE, "NL", "Ziggo", {"frequency": 474000, "symbol_rate": 6900000})
	for name in ("nl-ziggo", "be-voo"):
		network_feed.write(str(opened / "network-feeds" / "cables" / f"{name}.json"), [line], name, CABLE, "2026-12-22")
	(out / "sources" / "cables" / "nl-ziggo.xml").write_text("<cables/>")
	run_ = front_page.read_run(str(out), str(opened), str(opened / "none"))
	official = {s.name: s for s in run_.sources if s.official and s.delivered}
	assert {n: (s.silent, s.networks, s.lines) for n, s in official.items()} == {"nl-ziggo": (None, 1, 1), "be-voo": ("it would remove lines", 1, 1)}
	page = front_page.sources_page(run_, [])
	assert re.search(r"\[nl-ziggo\]\([^)]*\) \| NL \| cables.xml \| 2026-12-22 \| 1 \| 1 \| votes \|", page)
	assert "does not vote: it would remove lines" in page


# --- the text report ---

def test_every_section_goes_to_the_page_of_its_subject():
	text = ("# Old\n\nabout satellites\n\n## Per source\n\nper\n\n## Cable (cables.xml)\n\n[x](cables.xml)\n\n### Cable: kept\n\nk\n\n"
		"## Cable feeds of official sources\n\nfeeds\n\n### Cable: not in the list of operators (1)\n\nops\n\n## Official terrestrial frequencies\n\noff\n\n"
		"## Run\n\n- Date\n\n## Output check: atsc.xml (0)\n\nnone\n\n"
		)
	found = {page: "\n".join(parts) for page, parts in front_page.divide(text).items()}
	assert set(found) == {"satellites", "cables", "terrestrial", "atsc", "sources", "run"}
	assert "about satellites" in found["satellites"]
	assert "[x](../formats/enigma2/cables.xml)" in found["cables"] and "### Cable: kept" in found["cables"]
	assert "\n## Cable: not in the list of operators (1)" in found["cables"] and "ops" not in found["sources"]
	assert "feeds" in found["sources"] and "off" in found["terrestrial"] and "- Date" in found["run"]


def test_a_run_with_nothing_but_satellites_still_has_its_pages(tmp_path, monkeypatch):
	monkeypatch.delenv(run_info.ENV, raising=False)
	monkeypatch.delenv(report_pages.ENV, raising=False)
	(tmp_path / "satellites.xml").write_text(satxml.format([Satellite(192, "19.2E Astra", 1, [tp(10714000)])]))
	assert "reports/satellites.md" in front_page.write(str(tmp_path), str(tmp_path / "no"), str(tmp_path / "no"))
	assert "| 1 positions" not in (tmp_path / "README.md").read_text()
	assert "| 1 position | 1 | - |" in (tmp_path / "README.md").read_text()


def test_a_run_on_main_says_so(monkeypatch):
	monkeypatch.setenv("GITHUB_REF_NAME", "main")
	monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
	assert run_info.made_line(STAMP).startswith(f"Made 2026-12-24 00:33 UTC from main [3071c9d5](https://github.com/o/r/commit/{COMMIT})")
	assert run_info.made_line({"generated": "2026-12-24 00:33 UTC"}) == "Made 2026-12-24 00:33 UTC."
