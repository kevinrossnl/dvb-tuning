"""The report pages per country and position (dvbgen/report_pages.py): rows from several processes become one page, every
row is on it and the heading has their number."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from dvbgen import report_pages

ROOT = Path(__file__).resolve().parents[2]
DIFF = ("Provider", "What")


def test_rows_of_several_calls_are_one_page_in_the_order_of_the_parts(tmp_path):
	with report_pages.collecting(tmp_path):
		report_pages.add("cables", "nl", "check", ("Provider", "Why"), [("Ziggo (NL-ziggo)", "odd")])
		report_pages.add("cables", "nl", "disagree", DIFF, [("Ziggo (NL-ziggo)", "added")] * 700)
		report_pages.add("cables", "nl", "disagree", list(DIFF), (r for r in [["Delta (NL-delta)", 5]]))
		report_pages.add("cables", "nl", "overview", ("Provider", "Lines"), [("Ziggo (NL-ziggo)", 40)])
		report_pages.add("cables", "nl", "kept", ("Provider",), [])  # nothing to say: no part
		assert list(report_pages.collected("cables", "nl")) == ["overview", "disagree", "check"]
		assert report_pages.collected("cables", "nl")["disagree"].rows[-1] == ["Delta (NL-delta)", "5"]
		assert report_pages.write(str(tmp_path / "out")) == ["reports/cables/nl.md"]
	text = (tmp_path / "out" / "reports" / "cables" / "nl.md").read_text(encoding="utf-8")
	assert [line for line in text.splitlines() if line.startswith("#")] == ["# Cable, Netherlands (NL)", "## Providers (1)",
		"## Sources disagree (701)", "## Check these lines (1)"]
	assert text.count("| Ziggo (NL-ziggo) | added |") == 700 and "| Delta (NL-delta) | 5 |" in text


def test_text_of_a_source_is_shown_as_it_is_and_markdown_stays_markdown(tmp_path):
	with report_pages.collecting(tmp_path):
		report_pages.add("satellites", "0.8w", "disagree", ("Line", "Values"),
			[("a|b <i>", report_pages.Markdown("**3/4** (2.5)")), (None, 0)])
		text = report_pages.markdown("satellites", "0.8w", report_pages.collected("satellites", "0.8w"))
	assert "| a\\|b &lt;i&gt; | **3/4** (2.5) |" in text and "| - | 0 |" in text
	assert text.startswith("# Satellite, 0.8W\n")


@pytest.mark.parametrize("args", [
	("cable", "nl", "disagree", DIFF, []),  # the folder, not the key of the kind
	("cables", "NL", "disagree", DIFF, []), ("cables", "19.2e", "disagree", DIFF, []),
	("satellites", "nl", "disagree", DIFF, []), ("satellites", "19.2E", "disagree", DIFF, []),
	("cables", "../x", "disagree", DIFF, []), ("cables", "nl", "diferences", DIFF, []),
	("cables", "nl", "disagree", "What", []), ("cables", "nl", "disagree", (), []),
	("cables", "nl", "disagree", DIFF, [("one",)]), ("cables", "nl", "disagree", DIFF, ["ab"]),
])
def test_a_wrong_call_is_an_error_also_when_nothing_is_kept(args, monkeypatch):
	monkeypatch.delenv(report_pages.ENV, raising=False)
	with pytest.raises(ValueError):
		report_pages.add(*args)


def test_one_part_has_one_set_of_columns(tmp_path):
	with report_pages.collecting(tmp_path):
		report_pages.add("atsc", "us", "disagree", DIFF, [("a", "b")])
		report_pages.add("atsc", "us", "disagree", ("Provider", "Which"), [("a", "b")])
		with pytest.raises(ValueError, match="other columns"):
			report_pages.pages()


def test_without_the_folder_of_a_run_nothing_is_kept(tmp_path, monkeypatch):
	monkeypatch.delenv(report_pages.ENV, raising=False)
	monkeypatch.chdir(tmp_path)
	report_pages.add("cables", "nl", "disagree", DIFF, [("a", "b")])
	assert report_pages.pages() == {} and list(tmp_path.iterdir()) == []
	assert report_pages.write(str(tmp_path / "out")) == []


def test_codes_and_names():
	assert report_pages.code_of("NL-ziggo") == "nl" and report_pages.code_of("XX-default") == "xx"
	assert report_pages.satellite_code(382, 11700000) == report_pages.satellite_code(383, 3700000) == "38.2e"
	assert report_pages.satellite_code(-8, 12399000) == "0.8w"
	assert report_pages.position_name(-8, 12399000) == "0.8W Ku (-8)"
	assert report_pages.position_name(383, 3700000) == "38.2E C (383)"
	assert report_pages.network_name("Hannington", "GB-hannington") == "Hannington (GB-hannington)"
	assert report_pages.title("terrestrial", "xx") == "Terrestrial, no country"


def test_the_pages_come_in_order_and_the_command_writes_them(tmp_path):
	rows = tmp_path / "rows"
	rows.mkdir()
	with report_pages.collecting(rows):
		for kind, code in (("terrestrial", "xx"), ("terrestrial", "de"), ("satellites", "19.2e"), ("satellites", "0.8w"),
				("satellites", "5.0e")):
			report_pages.add(kind, code, "overview", ("What",), [("x",)])
		assert [c for _, c in report_pages.pages()] == ["0.8w", "5.0e", "19.2e", "de", "xx"]
	r = subprocess.run([sys.executable, "-m", "dvbgen", "report-pages", str(tmp_path / "out")], cwd=ROOT, capture_output=True,
		text=True, env={**os.environ, report_pages.ENV: str(rows)})
	assert r.returncode == 0 and "5 report pages" in r.stdout, r.stderr
	assert sorted(p.name for p in (tmp_path / "out" / "reports" / "satellites").iterdir()) == ["0.8w.md", "19.2e.md", "5.0e.md"]


def test_every_row_that_is_not_in_a_list_is_in_one_file(tmp_path):
	rows = tmp_path / "rows"
	rows.mkdir()
	columns = ("Region", "Line", "Why", "Sources")
	with report_pages.collecting(rows):
		report_pages.add("terrestrial", "gb", "left_out", columns, [("Hannington (GB-hannington)", "562 MHz", "not in the official list", "dtv-scan-tables")])
		report_pages.add("terrestrial", "gb", "kept", ("Region", "Line"), [("a", "b")])
		report_pages.write(str(tmp_path / "out"))
	found = json.loads((tmp_path / "out" / "not-listed.json").read_text())
	assert found["lines"] == [{"kind": "terrestrial", "code": "gb", "name": "Hannington (GB-hannington)", "line": "562 MHz",
		"why": "not in the official list", "sources": "dtv-scan-tables"}]
