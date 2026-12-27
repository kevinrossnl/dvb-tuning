"""The day a satellite source gives as its last change ("source_changed" of a feed): read and written, and only for the reports.
It changes no vote, no order and nothing the retention keeps, unlike "updated"."""
import json

import pytest

from dvbgen import feed
from dvbgen.__main__ import main

LINES = [{"position": 192, "satellite": "19.2E Astra", "frequency": 11000000 + i * 20000, "polarization": "HV"[i % 2], "symbol_rate": 22000000,
	"fec": "2/3", "system": "DVB-S2", "modulation": "8PSK"} for i in range(6)]


def text(lines, source="lyngsat", version=3):
	return json.dumps({"format": feed.FORMAT, "version": 1, "source": source, "generated": "2026-12-26", "schema_version": version, "observations": lines})


def with_days(lines):
	return [{**line, "source_changed": f"20{10 + i}-01-02"} for i, line in enumerate(lines)]


def test_read_and_written_and_a_feed_without_it_is_as_before():
	old = feed.loads(text(LINES, version=2))
	assert {o.source_changed for o in old} == {None} and "source_changed" not in feed.dumps(old, "lyngsat", "2026-12-26")
	new = feed.loads(text(with_days(LINES)))
	assert new == old  # no part of what makes two lines different
	assert [o.source_changed for o in feed.loads(feed.dumps(new, "lyngsat", "2026-12-26"))] == [o.source_changed for o in new]
	assert not any(o.updated for o in new)


@pytest.mark.parametrize("day", ["261002", "2026-13-01", "2026-10", "2026-10-02T00:00:00Z", 20261002, None, ""])
def test_anything_but_a_day_is_refused(day):
	with pytest.raises(feed.FeedError, match="source_changed"):
		feed.loads(text([{**LINES[0], "source_changed": day}]))


def run(folder, lines, other):
	"""The list, its provenance and what the retention keeps."""
	folder.mkdir()
	(folder / "lyngsat.json").write_text(text(lines))
	(folder / "other.json").write_text(text(other, "other"))
	assert main(["combine", "--source", f"observations:lyngsat={folder / 'lyngsat.json'}:1", "--source", f"observations:other={folder / 'other.json'}:1",
		"--min-sources", "2", "--single-source-weight", "2", "--out", str(folder / "satellites.xml"), "--report", str(folder / "README.md"),
		"--provenance", str(folder / "provenance.json")]) == 0
	xml = (folder / "satellites.xml").read_text().split("\n")
	return [line for line in xml if "File created" not in line], (folder / "provenance.json").read_text()


def test_the_list_and_its_provenance_are_the_same_with_and_without_the_days(tmp_path):
	other = [{**line, "fec": "3/4"} for line in LINES[:4]]  # every line a tie: a weight would decide it
	without, (xml, dated) = run(tmp_path / "a", LINES, other), run(tmp_path / "b", with_days(LINES), other)
	entries = json.loads(dated)
	assert any(e.pop("changed", None) for e in entries)  # only the days themselves are new
	assert (xml, [{k: v for k, v in e.items() if k != "changed"} for e in entries]) == (without[0], json.loads(without[1]))
	# the same days as "updated" do count: this comparison sees a weight
	assert run(tmp_path / "c", [{**line, "updated": "2010-01-02"} for line in LINES], other) != run(tmp_path / "d", LINES, other)
