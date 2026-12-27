"""How old the lists are (dvbgen/list_ages.py): the day the content changed at the source and never the day it was read, the
same text for the same content, and nothing that says whether a receiver measures a cable or terrestrial list."""
import json
from datetime import date
from types import SimpleNamespace

import pytest

from dvbgen import list_ages, networks, provenance, report, report_pages
from dvbgen.__main__ import main
from dvbgen.combine import Cluster, Config
from dvbgen.list_ages import Day
from dvbgen.model import CABLE, CableTransponder, Network, Observation, Transponder
from dvbgen.official import network_feed

TODAY = date(2026, 12, 26)


def cab(*mhz, modulation=3):
	return [CableTransponder(m * 1000, 6900000, modulation=modulation) for m in mhz]


def recorded(path, **lists):
	"""list-dates.json with {network key: (transponders, day)} of oe-alliance."""
	entries = [{"key": k.replace("_", "-"), "content": list_ages.content(tps), **day.as_json()} for k, (tps, day) in lists.items()]
	path.write_text(json.dumps({"about": "x", "format": 1, "sources": {"oe-alliance": {"commit": "0" * 40, "lists": {"cables": entries}}}}))
	return str(path)


@pytest.fixture
def run(tmp_path, monkeypatch):
	monkeypatch.setenv("CABLES_TERRESTRIAL_FEEDS_VOTE", "on")

	def command(sources, *args):
		argv = ["networks", "--delivery", CABLE, "--out", str(tmp_path / "cables.xml"), "--report", str(tmp_path / "README.md"),
			"--provenance", str(tmp_path / "cables-provenance.json"), *args]
		for name, nets in sources.items():
			path = tmp_path / f"{name}.xml"
			path.write_text(networks.write(CABLE, [Network("", n, "NLD", 5, tps) for n, tps in nets.items()]), encoding="utf-8")
			argv += ["--source", f"cablesxml:{name}={path}:1.5"]
		assert main(argv) == 0
		found = report_pages.collected("cables", "nl")["overview"]
		at = found.columns.index("Last changed")
		return {row[0].split(" (")[0]: row[at] for row in found.rows}
	with report_pages.collecting(tmp_path):
		yield command


# --- content ---

def test_order_and_doubles_are_no_content_and_a_value_is():
	assert list_ages.content(cab(474, 482)) == list_ages.content(cab(482, 474, 474))
	assert list_ages.content(cab(474)) != list_ages.content(cab(474, modulation=5))


def test_the_days_only_count_for_the_content_they_were_recorded_with(run, tmp_path):
	days = recorded(tmp_path / "days.json", NL_ziggo=(cab(474, 482), Day("2023-05-11")), NL_skv=(cab(474), Day("2018-03-09")))
	found = run({"oe-alliance": {"Ziggo": cab(482, 474), "SKV": cab(490), "New": cab(474)}}, "--list-dates", days)
	assert found["Ziggo"].startswith("2023-05-11 (oe-alliance)")
	assert (found["SKV"], found["New"]) == ("not known", "not known")
	assert "NL-skv (oe-alliance)" in (tmp_path / "README.md").read_text()


def test_without_a_usable_file_the_run_goes_on(run, tmp_path, capsys):
	(tmp_path / "broken.json").write_text("{")
	assert run({"oe-alliance": {"Ziggo": cab(474)}}, "--list-dates", str(tmp_path / "broken.json")) == {"Ziggo": "not known"}
	assert "::warning::" in capsys.readouterr().err


# --- official sources ---

def feed(folder, day, *lines):
	(folder / "feeds" / "cables").mkdir(parents=True, exist_ok=True)
	network_feed.write(str(folder / "feeds" / "cables" / "nl-ziggo.json"), [network_feed.make_line(CABLE, "NL", "Ziggo",
		{"frequency": m * 1000, "symbol_rate": 6900000}) for m in lines], "nl-ziggo", CABLE, "2026-12-18", source_fetched="2026-12-17T10:00:00Z",
		changed=day and {"NL-ziggo": day})


def test_the_day_of_a_document_is_shown_and_the_day_it_was_read_never(run, tmp_path):
	feed(tmp_path, None, 474)
	assert run({"oe-alliance": {"Ziggo": cab(474)}}, "--feeds", str(tmp_path / "feeds")) == {"Ziggo": "not known"}
	assert "changed" not in json.loads((tmp_path / "cables-provenance.json").read_text())[0]


def test_the_newest_source_is_first_and_provenance_has_all_of_them(run, tmp_path):
	feed(tmp_path, "2026-11", 474)
	days = recorded(tmp_path / "days.json", NL_ziggo=(cab(474), Day("2013-08-11", True)))
	assert run({"oe-alliance": {"Ziggo": cab(474)}}, "--feeds", str(tmp_path / "feeds"), "--list-dates", days) \
		== {"Ziggo": "2026-11 (nl-ziggo); 2013-08-11 or earlier (oe-alliance)"}
	entries = json.loads((tmp_path / "cables-provenance.json").read_text())
	assert entries[0]["changed"] == {"nl-ziggo": {"date": "2026-11"}, "oe-alliance": {"date": "2013-08-11", "or_earlier": True}}
	provenance.store(str(tmp_path / "published"), CABLE, entries)
	assert [e["changed"] for e in provenance.read(str(tmp_path / "published"))] == [e["changed"] for e in entries]
	published = json.loads((tmp_path / "published" / "nl.json").read_text())["networks"][0]
	assert published["changed"] == entries[0]["changed"] and "changed" not in published["lines"][0]


# --- old ---

@pytest.mark.parametrize("key, days, old", [
	("NL-skv", {"oe-alliance": Day("2018-03-09")}, True),
	("NL-skv", {"oe-alliance": Day("2023-12-27")}, False),
	("NL-skv", {"at-magenta": Day("2023-12")}, False),  # its last day counts
	("NL-skv", {"at-magenta": Day("2023-11")}, True),
	("NL-skv", {"oe-alliance": Day("2018-03-09"), "nl-ziggo": None}, False),  # another source confirms it
	("NL-skv", {"oe-alliance": Day("2018-03-09"), "corrections": None}, False),
	("NL-skv", {}, False),
	("NL-allchannelsscanlist", {"oe-alliance": Day("2018-03-09")}, False),
	("XX-default", {"oe-alliance": Day("2018-03-09")}, False)])
def test_old_is_only_what_no_named_source_confirms(key, days, old):
	assert list_ages.is_old(key, days, TODAY) is old
	assert ("**old**" in list_ages.cell(key, days, TODAY)) is old


def test_three_years_before_29_february():
	assert list_ages.limit(date(2028, 2, 29)) == "2025-02-28"


def test_a_list_that_is_worked_out_says_so():
	assert list_ages.text({"scan-lists": None}) == "worked out"
	assert list_ages.text({"scan-lists": None, "oe-alliance": None}) == "not known"


def test_the_page_counts_every_list_once():
	ages = list_ages.Ages({}, set(), {"NL-a": {"oe-alliance": Day("2018-03-09")}, "NL-b": {"oe-alliance": Day("2018-05-01"), "x": None}, "NL-c": {}})
	text = "\n".join(list_ages.markdown(ages, [Network(k, k, "NLD") for k in ("NL-a", "NL-b", "NL-c", "NL-kept")], "Cable", "providers", TODAY))
	assert "| 2018 | 2 |\n| not known | 2 |" in text and "Old providers: 1," in text


# --- receivers ---

def result(sites, groups):
	clusters = [Cluster(key, [Observation(s, 0, key, tp, delivery=CABLE, network=key) for s in sources], tp, included=True)
		for key, sources in sites.items() for tp in cab(474)]
	return networks.NetworkResult(CABLE, [Network(k, k, "NLD", 5, cab(474)) for k in sites], clusters, [], config=Config(groups=groups))


def test_nothing_says_whether_a_receiver_measures_a_list():
	groups = {"anna/box": "receivers", "ben/box": "receivers"}
	days = {("oe-alliance", "NL-a"): Day("2018-03-09"), ("oe-alliance", "NL-b"): Day("2018-03-09")}
	found = result({"NL-a": ["oe-alliance"], "NL-b": ["anna/box", "ben/box", "oe-alliance"], "NL-c": ["anna/box", "ben/box"]}, groups)
	ages = list_ages.Ages(days, set()).of_result(found, found.networks)
	assert list_ages.cell("NL-a", ages.per_network["NL-a"], TODAY) == list_ages.cell("NL-b", ages.per_network["NL-b"], TODAY)
	# a list of receivers alone looks like one that only waits to be removed
	assert ages.per_network["NL-c"] == {} and list_ages.cell("NL-c", {}, TODAY) == "not known"
	assert "receiver" not in "".join(list_ages.markdown(ages, found.networks, "Cable", "providers", TODAY))


# --- a list made of sites ---

def test_a_list_of_sites_has_the_newest_day_and_none_when_a_site_has_none():
	class Rg:
		generated, members = {"NL-all", "NL-area"}, {"NL-all": ["NL-a", "NL-b", "NL-c"], "NL-area": ["NL-a", "NL-b"]}
	found = result({"NL-a": ["oe-alliance"], "NL-b": ["oe-alliance"], "NL-c": ["oe-alliance"]}, {})
	days = {("oe-alliance", "NL-a"): Day("2018-03-09"), ("oe-alliance", "NL-b"): Day("2020-01-02")}
	ages = list_ages.Ages(days, set()).of_result(found, [Network("NL-all", "x", "NLD"), Network("NL-area", "y", "NLD")], Rg)
	assert ages.per_network == {"NL-all": {"oe-alliance": None}, "NL-area": {"oe-alliance": Day("2020-01-02")}}


# --- satellites ---

def test_a_receiver_scan_of_a_position_is_a_measurement_and_updated_of_a_line_is_no_change():
	"""A line that is kept from an older feed has in "updated" the day it was last read."""
	tp = Transponder(11000000, 0, 27500000)
	lines = [Observation("kingofsat", 192, "x", tp, updated="2026-12-14"), Observation("anna/box", 192, "x", tp)]
	found = SimpleNamespace(clusters=[Cluster(192, lines, tp, included=True), Cluster(130, lines[:1], tp, included=True)],
		config=Config(scanned={"anna/box": "2026-12-20"}))
	assert report.satellite_days(found) == {192: "not known; received 2026-12-20", 130: "not known"}


def test_a_position_has_the_newest_day_its_source_gives_and_none_when_a_line_has_none():
	tp = Transponder(11000000, 0, 27500000)

	def cluster(position, **days):
		return Cluster(position, [Observation(s, position, "x", tp, source_changed=d) for s, d in days.items()], tp, included=True)
	found = [cluster(192, lyngsat="2010-06-09", kingofsat=None), cluster(192, lyngsat="2026-01-26"),
		cluster(130, lyngsat="2026-01-26"), cluster(130, lyngsat=None)]
	left_out = Cluster(192, [Observation("lyngsat", 192, "x", tp, source_changed="2026-12-01")], tp)
	assert list_ages.of_satellites(found + [left_out]) == {192: {"lyngsat": Day("2026-01-26")}}
	assert report.satellite_days(SimpleNamespace(clusters=found, config=None)) == {192: "2026-01-26 (lyngsat)", 130: "not known"}
