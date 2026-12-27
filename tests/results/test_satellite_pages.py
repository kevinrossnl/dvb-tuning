"""The rows of satellites.xml on the pages per position (dvbgen/report.py finish()): every row, with weights and reasons, and
totals that are the sum of the pages."""
import subprocess
import sys
from pathlib import Path

import pytest

from dvbgen import checks, plausibility, report, report_pages
from dvbgen.combine import Config, combine
from dvbgen.formats import satxml
from dvbgen.model import FEC, Observation, Satellite, Transponder

ROOT = Path(__file__).resolve().parents[2]
WEIGHTS = {"list-a": 1.5, "list-b": 1.5, "list-c": 1.5, "lyngsat": 1.5, "kingofsat": 1.0, "channels": 1.5, "sat-si": 1.5}
JOINT = {"list-a": "copies", "list-b": "copies", "list-c": "copies"}
RECEIVERS = {"anna/box": "receivers", "bob/box": "receivers"}


def obs(source, freq=12399000, position=-8, fec="2/3", pol=0, sr=30000000, **kw):
	return Observation(source, position, "0.8W Thor", Transponder(freq, pol, sr, FEC[fec], 1, 2, **kw))


def config(**kw):
	given = {"weights": {**WEIGHTS, **{r: 3.0 for r in RECEIVERS}}, "min_sources": 99, "single_source_weight": 2, "joint": JOINT,
		"groups": RECEIVERS}
	return Config(**{**given, **kw})


def pages_of(result, folder, kept=None, satellites=None):
	"""{code: {part: rows}} of a run of combine() and the list that was made of it."""
	folder.mkdir(exist_ok=True)
	with report_pages.collecting(folder):
		report.markdown(result)
		assert report.finish(result.satellites if satellites is None else satellites, kept)
		return {code: {name: part.rows for name, part in parts.items()} for (_, code), parts in report_pages.pages().items()}


def rows_of(result, folder, part):
	return [row for parts in pages_of(result, folder).values() for row in parts.get(part, [])]


def test_three_names_with_one_vote_lose_from_two_sources(tmp_path):
	o = [obs(s) for s in ("list-a", "list-b", "list-c")] + [obs(s, fec="3/4") for s in ("channels", "kingofsat")]
	page = pages_of(combine(o, config()), tmp_path)["0.8w"]
	assert page["disagree"] == [["0.8W Ku (-8)", "12399 H 30000 DVB-S2 8PSK 3/4", "FEC",
		"**3/4** (2.5; channels: 1.5; kingofsat: 1) · 2/3 (1.5; list-a + list-b + list-c = one vote, counted once)"]]
	assert page["overview"] == [["0.8W Ku (-8)", "0.8W Thor", "1", "not known", "0", "channels 1, kingofsat 1, list-a 1, list-b 1, list-c 1"]]
	assert set(page) == {"overview", "disagree"}


def test_a_source_that_its_copies_outvote_says_so(tmp_path):
	o = [obs("list-b"), obs("list-c"), obs("list-a", fec="3/4"), obs("kingofsat")]
	(row,) = rows_of(combine(o, config()), tmp_path, "disagree")
	assert row[3] == ("**2/3** (2.5; list-b + list-c = one vote, counted once: 1.5; kingofsat: 1) · "
		"3/4 (0; list-a: 0, these sources have one vote and chose 2/3)")


def test_a_tie_and_a_source_that_only_confirms(tmp_path):
	o = [obs("lyngsat"), obs("channels", fec="3/4"), obs("sat-si", fec="5/6")]
	(row,) = rows_of(combine(o, config(tie_break=("lyngsat",), confirm_only={"sat-si"})), tmp_path, "disagree")
	assert row[3] == "**2/3** (1.5, tie: lyngsat decides; lyngsat) · 3/4 (1.5; channels) · 5/6 (0; sat-si: 0, it only confirms)"


def test_receivers_are_a_number_and_a_lone_account_is_a_proposal(tmp_path):
	two = [obs("lyngsat"), obs("kingofsat"), obs("anna/box", fec="3/4"), obs("bob/box", fec="3/4")]
	(row,) = rows_of(combine(two, config()), tmp_path / "a", "disagree")
	assert "receiver scans (2)" in row[3] and "anna" not in str(row)
	(row,) = rows_of(combine(two[:3], config()), tmp_path / "b", "disagree")
	assert row[3] == ("**2/3** (2.5; lyngsat: 1.5; kingofsat: 1) · 3/4 (0; receiver scans (1): only a proposal, a second account must "
		"report it)")


@pytest.mark.parametrize("lines, settings, reason, sources", [
	(["kingofsat"], {}, "too few sources: weight 1, needed 2", "kingofsat: 1"),
	(["list-a", "list-b"], {}, "too few sources: weight 1.5, needed 2", "list-a + list-b = one vote, counted once: 1.5"),
	(["sat-si"], {"confirm_only": {"sat-si"}}, "only confirms: sat-si only confirms what another source lists", "sat-si: 1.5"),
	(["anna/box"], {}, "one receiver account: only receivers report it, and at least 2 accounts must count", "receiver scans (1): 0"),
], ids=["one source", "one vote", "confirming", "one account"])
def test_why_a_line_is_not_in_the_list(lines, settings, reason, sources, tmp_path):
	listed = [obs("lyngsat", 11000000), obs("kingofsat", 11000000), obs("channels", 11000000)]
	page = pages_of(combine(listed + [obs(s) for s in lines], config(**settings)), tmp_path)["0.8w"]
	assert page["left_out"] == [["0.8W Ku (-8)", "12399 H 30000 DVB-S2 8PSK 2/3", reason, sources]]


def test_the_other_polarization_and_what_may_be_one_carrier(tmp_path):
	o = [obs(s) for s in ("lyngsat", "channels")] + [obs("kingofsat", pol=1)]
	heavy = config(weights={**WEIGHTS, "kingofsat": 2})
	(row,) = rows_of(combine(o, heavy), tmp_path / "a", "left_out")
	assert row[1].startswith("12399 V") and row[2] == "other polarization: only one source gives this polarization; 12399 H is in the list"
	both = [obs(s, pol=p) for p, names in ((0, ("lyngsat", "channels")), (1, ("kingofsat", "sat-si"))) for s in names]
	(row,) = rows_of(combine(both, config()), tmp_path / "b", "check")
	assert row[1] == "12399 H 30000 DVB-S2 8PSK 2/3 and 12399 V 30000 DVB-S2 8PSK 2/3"
	assert row[2] == "two polarizations of what may be one carrier" and "12399 V: kingofsat, sat-si" in row[3]


def test_a_correction_a_new_position_and_a_double_line_say_so(tmp_path):
	from dvbgen import corrections, gate
	two = [obs("lyngsat"), obs("channels")]
	_, entries = corrections.load({"format": 1, "corrections": [{"action": "remove", "position": -8, "transponder":
		{"frequency": 12399000, "polarization": 0}, "reason": "switched off", "evidence": "the operator"}]}, "satellite")
	(row,) = rows_of(combine(two, config(corrections=entries)), tmp_path / "a", "left_out")
	assert row[2] == "correction: removed by the maintainers' corrections: switched off"
	nowhere = config(position_reference=gate.Reference(objects=[19.2], filings=[]), previous_positions={192})
	(row,) = rows_of(combine(two, nowhere), tmp_path / "b", "left_out")
	assert row[2].startswith("new position: no active object within") and row[2].endswith("; a maintainer checks it")
	stray = [obs("kingofsat", 12401000), obs("sat-si", 12401000)]
	(row,) = rows_of(combine(two + [obs("kingofsat")] + stray, config(confirm_only={"sat-si"})), tmp_path / "c", "left_out")
	assert row[1].startswith("12401 H") and row[2] == "double: the same transponder as 12399 H"


def test_a_line_that_waits_to_be_removed_is_in_the_list(tmp_path):
	result = combine([obs("lyngsat", 11000000), obs("channels", 11000000), obs("kingofsat"), obs("kingofsat", 12500000)], config())
	waits = Transponder(12399000, 0, 30000000, FEC["3/4"], 1, 2)
	sat = result.satellites[0]
	listed = [Satellite(sat.position, sat.name, 1, sat.transponders + [waits])]
	page = pages_of(result, tmp_path, {-8: [waits]}, listed)["0.8w"]
	assert [r[1] for r in page["left_out"]] == ["12500 H 30000 DVB-S2 8PSK 2/3"]
	assert page["overview"][0][2:5] == ["2", "not known", "1"]


def test_all_bands_of_a_position_are_one_page_and_nothing_is_cut_off(tmp_path):
	o = [obs("kingofsat", 10700000 + 1000 * i, sr=100000) for i in range(1500)]
	o += [obs(s, 3700000, position=-9) for s in ("lyngsat", "channels")] + [obs("kingofsat", 11000000, position=192)]
	with report_pages.collecting(tmp_path):
		report.markdown(combine(o, config()))
		assert report.numbers() == {}  # not before the list is finished
		report.finish([Satellite(-9, "0.8W C-band Thor", 1, [o[-3].transponder])])
		numbers = report.numbers()
		pages = {code: parts for (_, code), parts in report_pages.pages().items()}
	assert list(pages) == ["0.8w", "19.2e"]
	assert len(pages["0.8w"]["left_out"].rows) == 1500 and pages["0.8w"]["overview"].rows[0][0] == "0.8W C (-9)"
	assert numbers["left_out"] == 1501 == sum(numbers["left_out_why"].values()) and numbers["pages"] == 2
	assert (numbers["positions"], numbers["lines"], numbers["waiting"], numbers["disagree"]) == (1, 1, 0, 0)
	assert numbers["sources"]["kingofsat"] == {"lines": 1501, "alone": 1501, "outvoted": 0} and numbers["origins"] == {"2": 1}
	assert "| Not in the list | 1501 |" in "\n".join(report.pages_markdown(numbers))


def test_without_the_folder_of_a_run_there_are_no_rows(monkeypatch):
	monkeypatch.delenv(report_pages.ENV, raising=False)
	result = combine([obs("kingofsat")], config())
	report.markdown(result)
	assert report.finish(result.satellites) is False and report.numbers() == {}


def test_the_name_of_a_position_is_the_same_everywhere():
	for position, frequency, band in ((-8, 12399000, "Ku"), (383, 3700000, "C"), (92, 19700000, "Ka"), (-1331, 3700000, "C")):
		assert checks.position_label(position, band) == report_pages.position_name(position, frequency)


def test_the_output_checks_put_their_lines_on_the_pages(tmp_path):
	odd = Transponder(10794000, 0, 22000000, FEC["8/9"], 0, 1)
	sats = [Satellite(192, "13.0E Astra", 1, [odd])]
	(tmp_path / "satellites.xml").write_text(satxml.format(sats))
	(tmp_path / "README.md").write_text("# R\n")
	with report_pages.collecting(tmp_path):
		subprocess.run([sys.executable, str(ROOT / "scripts" / "satellites" / "check_output.py"), str(tmp_path / "satellites.xml"),
			"--report", str(tmp_path / "README.md")], check=True, capture_output=True)
		rows = report_pages.collected("satellites", "19.2e")["check"].rows
	assert [(r[0], r[1], r[2]) for r in rows] == [
		("19.2E Ku (192)", "-", "warning: the position in the name is not that of the entry"),
		("19.2E Ku (192)", "10794 H 22000 DVB-S QPSK 8/9", plausibility.CHECKS["dvb-s"])]


def test_the_headings_of_all_pages_together_are_the_totals_of_the_run(tmp_path):
	from test_compare import run, workdir
	work = workdir(tmp_path)
	summary = run(work)
	folder = work / "out" / "reports"
	total = dict.fromkeys(("Positions", "Sources disagree", "Not in the list", "Check these lines"), 0)
	for page in (folder / "satellites").iterdir():
		for section in page.read_text(encoding="utf-8").split("\n## ")[1:]:
			title, count = section.splitlines()[0].rstrip(")").split(" (")
			assert sum(line.startswith("| ") for line in section.splitlines()) - 1 == int(count), page.name
			if title in total:  # other parts of the run may add theirs
				total[title] += int(count)
	assert total["Positions"] == len(satxml.read(str(work / "out" / "satellites.xml"))) and total["Not in the list"] > 0
	for title in ("Sources disagree", "Not in the list", "Check these lines"):
		assert f"| {title} | {total[title]} |" in summary
	for old in ("fields-sources-disagree-on", "transponders-in-only-one-source", "sources-per-satellite", "plausibility"):
		assert not (folder / f"satellites-{old}.md").exists()
