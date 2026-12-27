"""docs/sources/takedown.md: the steps that take every line of one source out of the output work.

A run with the source, then the run after its removal: with REMOVE_AFTER_DAYS=1 (the urgent route of the runbook)
nothing of the source is left: no transponder that only it supported, no services, no file per source, no provenance,
no date in SOURCES.md. With the normal 3 days the transponder is still kept for now (why the runbook lowers it)."""
import json
import shutil

import pytest

from dvbgen import feed
from dvbgen.formats import satxml
from dvbgen.model import Observation, Service, Transponder
from test_compare import run, workdir  # noqa: E402

FREQ = 12999000  # the line of the LyngSat feed of test_compare.workdir
LIST_FREQ = 12178000  # in no open list of the test data
NAME = "Takedown Test TV"


def lyngsat_only_line(work):
	"""A transponder with a service that LyngSat and KingOfSat both list (1.5 + 1: in the output); without LyngSat,
	KingOfSat alone (1) is not enough: the line and the service rest on LyngSat."""
	for name in ("lyngsat", "kingofsat"):
		o = Observation(name, 192, "Astra", Transponder(FREQ, 0, 27500000, 3, 1, 2), tsid=1234, onid=1)
		o.services = [Service(4321, NAME, "Test", 1)]
		feed.write(str(work / "inputs" / "feeds" / f"{name}.json"), [o], name, "2026-12-12")


def frequencies(path):
	return {t.frequency for s in satxml.read(str(path)) if s.position == 192 for t in s.transponders}


def next_run(work):
	"""The previous output and its state become the input of the next run (as the results workflow does)."""
	out, open_dir = work / "out", work / "open"
	shutil.copy(out / "satellites.xml", open_dir / "previous.xml")
	shutil.copy(out / "satellites-retention.json", open_dir / "satellites-retention.json")
	if (out / "services").exists():
		shutil.rmtree(open_dir / "previous-services", ignore_errors=True)
		shutil.copytree(out / "services", open_dir / "previous-services")
	shutil.rmtree(out)


def services_text(work):
	return "".join(p.read_text() for p in (work / "out").glob("services/**/services.json"))


@pytest.mark.parametrize("days, gone", [("1", True), ("3", False)], ids=["urgent", "normal"])
def test_removing_a_satellite_feed_takes_all_its_lines_out(tmp_path, days, gone):
	work = workdir(tmp_path)
	lyngsat_only_line(work)
	run(work)
	assert FREQ in frequencies(work / "out" / "satellites.xml")
	assert (work / "out" / "sources" / "satellites" / "lyngsat.xml").exists()
	assert NAME in services_text(work)

	# The runbook, step 1 for a satellite feed: the feed leaves inputs/feeds/ (and the maintainers stop delivering it).
	(work / "inputs" / "feeds" / "lyngsat.json").unlink()
	next_run(work)
	run(work, REMOVE_AFTER_DAYS=days)
	out = work / "out"
	assert not (out / "sources" / "satellites" / "lyngsat.xml").exists()
	assert '"lyngsat"' not in (out / "satellites-provenance.json").read_text()
	sources = (out / "SOURCES.md").read_text()
	assert "| LyngSat feed |" in sources and "lyngsat.json`) | the terms of lyngsat.com" in sources
	lyngsat_row = next(line for line in sources.splitlines() if line.startswith("| LyngSat feed |"))
	assert lyngsat_row.endswith("| not read in this run | none in this run |")
	if gone:
		assert FREQ not in frequencies(out / "satellites.xml")
		assert NAME not in services_text(out)
	else:
		assert FREQ in frequencies(out / "satellites.xml")  # kept for now: day 1 of 3
		kept = json.loads((out / "satellites-retention.json").read_text())["missing"]
		assert [m["transponder"]["frequency"] for m in kept] == [FREQ]


def test_a_channel_list_leaves_with_weight_0(tmp_path):
	"""HansSettings (and any channel list): the repository variable SETTINGS_WEIGHT_OPENPLI_COMMUNITY=0 leaves it out."""
	work = workdir(tmp_path)
	(work / "open" / "settings").mkdir()
	scan = "eDVB services /5/\nt:00c00000:03ea:0001,s:%d:27500000:0:2:192:2:0:1:2:0:2\n" % LIST_FREQ
	(work / "open" / "settings" / "openpli-community.lamedb").write_text(scan)
	(work / "open" / "settings" / "openpli-community.json").write_text(json.dumps({"maker": "openpli-community", "url": "x",
		"fetched": "2026-12-16T10:00:00+00:00", "date": "2026-12-15T09:00:00Z"}))
	feed.write(str(work / "inputs" / "feeds" / "kingofsat.json"),
		[Observation("kingofsat", 192, "Astra", Transponder(LIST_FREQ, 0, 27500000, 3, 1, 2))], "kingofsat", "2026-12-12")
	run(work)
	assert LIST_FREQ in frequencies(work / "out" / "satellites.xml")  # HansSettings 1.5 + KingOfSat 1
	assert "| 2026-12-16 (last change 2026-12-15) |" in (work / "out" / "SOURCES.md").read_text()
	next_run(work)
	run(work, SETTINGS_WEIGHT_OPENPLI_COMMUNITY="0", REMOVE_AFTER_DAYS="1")
	assert LIST_FREQ not in frequencies(work / "out" / "satellites.xml")
	assert not (work / "out" / "sources" / "satellites" / "settings-openpli-community.xml").exists()
	assert "settings-openpli-community" not in (work / "out" / "satellites-provenance.json").read_text()


def test_takedown_texts_name_no_private_repository_and_no_person():
	from pathlib import Path
	root = Path(__file__).resolve().parents[2]
	for path in ("docs/sources/takedown.md", ".github/ISSUE_TEMPLATE/removal-request.md"):
		text = (root / path).read_text().lower().replace("privately", "").replace("private vulnerability reporting", "").replace("private report", "")
		for word in ("private", "@", "e-mail", "email", "profile"):
			assert word not in text, (path, word)
	assert "## When a source asks to stop (takedown)" in (root / "docs" / "sources" / "takedown.md").read_text()


def test_takedown_goes_through_github_only():
	"""A removal request: a public issue with the template, or GitHub's private reporting form of the repository; no
	e-mail address."""
	from pathlib import Path
	root = Path(__file__).resolve().parents[2]
	for path in ("docs/sources/takedown.md", ".github/ISSUE_TEMPLATE/removal-request.md", "docs/maintainers/runbook.md", "SECURITY.md"):
		text = " ".join((root / path).read_text().split()).replace("**", "")
		assert "Report a vulnerability" in text and "Removal request" in text, path
		assert "e-mail" not in text.lower() and "email" not in text.lower(), path
	assert "labels: takedown" in (root / ".github" / "ISSUE_TEMPLATE" / "removal-request.md").read_text()
	assert "labels: data" in (root / ".github" / "ISSUE_TEMPLATE" / "data-problem.md").read_text()
