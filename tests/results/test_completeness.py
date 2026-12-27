"""The page about how complete the lists are (dvbgen/completeness.py): what counts as confirmed, the status per country, what is
measured only as a total, and that a page that can not be made does not stop a run."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from dvbgen import completeness, layout, provenance, published, run_info

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "results" / "completeness.py"
RUN = {"format": 1, "generated": "2026-12-26 11:44 UTC", "commit": None, "run": None}
SCAN = "receiver scans (2)"


def line(network, mhz, *sources, **more):
	return {"network": network, "name": network, "transponder": f"{mhz} MHz", "sources": list(sources), "fields": {}, "disputed": [], **more}


def cable(network, mhz, *sources):
	return line(network, mhz, *sources, line=f"{mhz} MHz 6900 kS/s QAM64")


def sat(position, mhz, *sources):
	return {"position": position, "transponder": f"{mhz} H", "sources": list(sources), "fields": {}, "disputed": []}


def results(folder, missing=(), **kinds):
	"""A results folder with the provenance of the kinds, and the sources that were not delivered."""
	for kind, entries in kinds.items():
		provenance.store(folder / "provenance" / kind, {"cables": "cable", "satellites": "satellite"}.get(kind, kind), entries)
	(folder / "metadata").mkdir(parents=True, exist_ok=True)
	(folder / "metadata" / "run.json").write_text(json.dumps({**RUN, "sources": [
		{"name": n, "lists": [k], "state": run_info.NOT_DELIVERED} for n, k in missing]
		+ [{"name": "be-voo", "lists": ["cables"], "read": "2026-12-21", "sha256": "x"}]}))
	return str(folder)


def made(folder, **about):
	report = completeness.write(results(folder, **about))
	return report, (folder / "reports" / "completeness.md").read_text(encoding="utf-8")


def places(report, kind):
	return {p["code"]: p for p in report["lists"][kind]["places"]}


def row(text, start):
	return next(x for x in text.splitlines() if x.startswith(start))


TERRESTRIAL = [
	line("GB-a", 474, "gb-ofcom", "oe-alliance"), line("GB-allchannelsinuse", 474, "gb-ofcom"),
	line("DE-a", 474, "de-dvbt2hd"), line("DE-b", 482, "oe-alliance"),
	line("FI-a", 474, "fi-traficom"),
	line("GI-allchannelsinuse", 482, "gi-freeview"),
	line("UZ-a", 474, "oe-alliance"), line("AD-a", 474, "oe-alliance"),
	line("BR-allchannelsscanlist", 474, "scan-lists"), line("XX-all", 474, "oe-alliance")]


def test_the_countries_and_regions_that_count(tmp_path):
	report, text = made(tmp_path, terrestrial=TERRESTRIAL, missing=[("uz-uzdtv", "terrestrial"), ("ma-haca", "terrestrial")])
	t = report["lists"]["terrestrial"]
	# not the lists for any country, and not the lists of all channels of a country, but those do say who has an official source
	assert (t["lines"], t["official"], t["units"], t["units_official"], t["countries"], t["countries_official"]) == (6, 3, 6, 3, 7, 4)
	assert t["only_open_lists"] == 3
	assert {c: p["status"] for c, p in places(report, "terrestrial").items()} == {"GB": "complete", "DE": "partly", "FI": "all lines confirmed",
		"GI": "only a country list", "UZ": "waiting for the first reading", "AD": "no official source", "BR": "no official source"}
	assert places(report, "terrestrial")["DE"]["sources"] == ["de-dvbt2hd"]
	assert [w["source"] for w in t["waiting"]] == ["ma-haca", "uz-uzdtv"]  # Morocco has no line, but its source is known
	assert "ma-haca" in text and "Morocco" in text and "| 4 of 7 |" in row(text, "| [Terrestrial]")
	no = text.split("### Terrestrial: no official source")[1].split("\n## ")[0]
	assert "Andorra" in no and "Brazil" in no and "Uzbekistan" not in no and "Germany" not in no


def test_all_lines_confirmed_is_only_complete_when_the_source_names_every_multiplex(tmp_path):
	report, _ = made(tmp_path, terrestrial=TERRESTRIAL)
	assert places(report, "terrestrial")["FI"]["status"] == completeness.CONFIRMED != completeness.COMPLETE


def test_a_start_frequency_is_no_complete_provider(tmp_path):
	report, text = made(tmp_path, cables=[cable("NL-ziggo", 474, "nl-ziggo"), cable("NL-delta", 306, "oe-alliance"),
		cable("LI-dorfnetz", 306, "li-dorfnetz"), cable("BG-vivacom", 306, "bg-vivacomcable")])
	c, found = report["lists"]["cables"], places(report, "cables")
	assert (c["official"], c["start_values"], c["units_official"], c["units_start_values"]) == (3, 2, 3, 2)
	assert found["NL"]["status"] == found["BG"]["status"] == "start values only" and found["LI"]["status"] == "all lines confirmed"
	assert "100%" not in row(text, "| [Bulgaria]") and "100%" in row(text, "| [Liechtenstein]")
	assert "| 1 start value |" in row(text, "| [Bulgaria]") and "and so have 2 of the 3 countries" in text
	assert "be-voo" in c["not_used"] and "nl-ziggo" not in c["not_used"] and "be-voo" in text


def test_a_line_that_waits_to_be_removed_is_not_confirmed(tmp_path):
	report, _ = made(tmp_path, terrestrial=[line("GB-a", 474, "gb-ofcom"), line("GB-a", 482, kept_days=["2026-12-25"])])
	t = report["lists"]["terrestrial"]
	assert (t["lines"], t["official"], t["only_open_lists"], t["no_source_now"]) == (2, 1, 0, 1)
	assert places(report, "terrestrial")["GB"]["status"] == "partly"


@pytest.mark.parametrize("kind, entry", [("terrestrial", line), ("cables", cable)])
def test_measured_lines_count_for_the_whole_list(tmp_path, kind, entry):
	report, text = made(tmp_path, **{kind: [entry("GB-a", 474, "gb-ofcom" if kind == "terrestrial" else "nl-ziggo", SCAN),
		entry("NL-a", 482, "oe-alliance", SCAN), entry("NL-b", 490, SCAN), entry("NL-b", 498, "oe-alliance")]})
	k = report["lists"][kind]
	assert (k["lines"], k["official"], k["measured"], k["both"], k["only_open_lists"]) == (4, 1, 3, 1, 1)
	assert "| 3 (75%) | 1 (25%) | 1 (25%) |" in row(text, f"| [{completeness.TITLES[kind]}]")


def test_nothing_measured_is_zero(tmp_path):
	report, text = made(tmp_path, terrestrial=TERRESTRIAL)
	assert report["lists"]["terrestrial"]["measured"] == 0 and "| 0 | 0 |" in row(text, "| [Terrestrial]")


@pytest.mark.parametrize("kind, entry", [("terrestrial", line), ("cables", cable), ("atsc", line)])
def test_a_scan_is_never_told_per_country_region_or_provider(tmp_path, kind, entry):
	"""The region tells where a receiver is: with or without scans, all but the totals of the list is the same."""
	def of(folder, *scans):
		report, text = made(folder, **{kind: [entry("NL-secretvillage", 474, "oe-alliance", *scans), entry("DE-a", 482, *(scans or ["oe-alliance"]))]})
		totals = {k: report["lists"][kind].pop(k) for k in ("measured", "both", "only_open_lists")}
		return totals, report, [x for x in text.splitlines() if not x.startswith(f"| [{completeness.TITLES[kind]}]")]
	without, scanned = of(tmp_path / "a"), of(tmp_path / "b", SCAN)
	assert without[0] != scanned[0] and without[1:] == scanned[1:]
	assert "secretvillage" not in json.dumps(scanned[1]) + "".join(scanned[2])
	assert "receiver scans" not in json.dumps(scanned[1]) + "".join(scanned[2])


def test_satellites_have_measured_lines_and_independent_sources(tmp_path):
	report, text = made(tmp_path, satellites=[
		sat(192, 10714, "lyngsat"), sat(192, 10729, "lyngsat", "kingofsat"), sat(192, 10744, "lyngsat", "sat-si"),
		sat(192, 10758, "anna/box", "anna/other"), sat(130, 11000, "lyngsat", "kingofsat"),
		sat(130, 11100, "kingofsat", "corrections")])
	s = report["lists"]["satellites"]
	assert (s["lines"], s["measured"], s["measured_signal_lists"], s["measured_receivers"]) == (6, 2, 1, 1)
	assert (s["two_or_more"], s["one_source"], s["only_open_lists"]) == (3, 3, 4)  # the receivers are one source, however many
	assert s["positions"] == [{"code": "13.0e", "lines": 2, "measured": 0, "two_or_more": 1, "one_source": 1},
		{"code": "19.2e", "lines": 4, "measured": 1 + 1, "two_or_more": 2, "one_source": 2}]
	assert "anna" not in text + json.dumps(report)
	assert "| [19.2E](satellites/19.2e.md) | 4 |" in text and "none exists" in row(text, "| [Satellite]")


def test_the_page_stays_short_and_fits_the_layout(tmp_path):
	entries = [line(f"{c}-r{i}", 474 + 8 * i, "gb-ofcom", "fi-traficom") for c in completeness.country_codes() for i in range(3)]
	_, text = made(tmp_path, terrestrial=entries, satellites=[sat(p, 11000, "lyngsat") for p in range(-1700, 1800, 10)])
	assert len(text.encode("utf-8")) < 45 * 1024  # with every country of the world in one list; a real page is below 25 KB
	assert text.count("](satellites/") == completeness.SHOWN_POSITIONS
	assert layout.check(str(tmp_path)) == [] and published.check_report(str(tmp_path)) == []
	assert layout.status("metadata/completeness.json") == layout.INFO


def test_a_percentage_never_looks_better_than_it_is():
	assert [completeness.percent(*x) for x in ((999, 1000), (1000, 1000), (1, 1000), (0, 5), (0, 0))] == ["99%", "100%", "<1%", "0%", "-"]


def test_the_command_says_so_when_it_can_not_make_the_page_and_leaves_nothing(tmp_path):
	r = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path)], capture_output=True, text=True)
	assert r.returncode == 1 and "no completeness report" in r.stderr
	assert not os.path.exists(tmp_path / "reports") and not os.path.exists(tmp_path / "metadata")


def test_the_run_goes_on_without_the_page():
	text = (ROOT / "scripts" / "results" / "compare.sh").read_text(encoding="utf-8")
	call = next(x for x in text.splitlines() if "results/completeness.py" in x and not x.startswith("#"))
	assert "|| echo \"::warning::" in call
	assert text.index("results/completeness.py \"$O\"") < text.index("-m dvbgen.front_page")
