"""The rows of cable, terrestrial and ATSC on the report pages (dvbgen/network_pages.py): every line that is not in the list
says why, a region has the same name everywhere, and the pages together have the numbers of the run."""
import json

import pytest

from dvbgen import network_pages, network_report, networks, report_pages, run_numbers
from dvbgen.__main__ import main
from dvbgen.combine import Config
from dvbgen.model import ATSC, CABLE, TERRESTRIAL, AtscTransponder, CableTransponder, Network, Observation, TerrestrialTransponder
from dvbgen.official import network_feed

LIMITS = {"about": "", "format": 1, "groups": [{"name": "x", "countries": ["SE", "GB"], "limit_mhz": 694, "from": "2020-06-30",
	"reference": "a decision", "url": ""}], "countries": {}, "in_use": {"BG": {"mhz": [], "from": "2025-01-01", "reference": "ended", "url": ""}}}
REGIONS = {"about": "", "format": 1, "limit": 60, "countries": {"SE": {"fold": True, "main_channels": None, "areas": "feed"}},
	"main": [], "relay": [], "areas": {}, "same": {}}


def ter(name, country, *mhz):
	return Network("", name, country, 5, [TerrestrialTransponder(m * 1000000, bandwidth=0) for m in mhz])


def line(name, mhz, area=None, country="SE"):
	return network_feed.Line(TERRESTRIAL, networks.network_key(country, name), name, {"centre_frequency": mhz * 1000000, "bandwidth": 0},
		area=area)


def feed(folder, name, delivery, lines):
	path = folder / "feeds" / networks.FOLDER[delivery]
	path.mkdir(parents=True, exist_ok=True)
	network_feed.write(str(path / f"{name}.json"), lines, name, delivery, "2026-12-18")


@pytest.fixture
def run(tmp_path, monkeypatch):
	"""run(delivery, sources, previous, vote): the command `networks`."""
	def command(delivery, sources, previous=None, vote="on"):
		monkeypatch.setenv("CABLES_TERRESTRIAL_FEEDS_VOTE", vote)
		folder = networks.FOLDER[delivery]
		args = ["networks", "--delivery", delivery, "--out", str(tmp_path / f"{folder}.xml"), "--report", str(tmp_path / "README.md"),
			"--provenance", str(tmp_path / f"{folder}-provenance.json"), "--feeds", str(tmp_path / "feeds")]
		kind = {CABLE: "cablesxml", TERRESTRIAL: "terrestrialxml"}[delivery]
		for name, nets in sources.items():
			path = tmp_path / f"{name}.xml"
			path.write_text(nets if isinstance(nets, str) else networks.write(delivery, nets), encoding="utf-8")
			args += ["--source", f"{kind}:{name}={path}:1.5"]
		if delivery == TERRESTRIAL:
			for name, data in (("band-limits", LIMITS), ("regions", REGIONS)):
				(tmp_path / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
				args += [f"--{name}", str(tmp_path / f"{name}.json")]
			args += ["--region-ids", str(tmp_path / "none.json"), "--regions-out", str(tmp_path / f"{folder}-regions.json")]
		if previous:
			(tmp_path / "previous.xml").write_text(networks.write(delivery, previous), encoding="utf-8")
			args += ["--previous", str(tmp_path / "previous.xml")]
		assert main(args) == 0
	with report_pages.collecting(tmp_path):
		yield command


def rows(kind, code, part):
	found = report_pages.collected(kind, code).get(part)
	return found.rows if found else []


def test_every_line_that_is_not_in_the_list_says_why(run):
	run(TERRESTRIAL, {"dtv-scan-tables": [ter("Kista", "SWE", 474, 706), ter("Sofia", "BGR", 500), ter("Bath", "GBR", 482, 754)]})
	assert rows("terrestrial", "se", "left_out") == [["Kista (SE-kista)", "706 MHz", "above the broadcasting band of SE (694 MHz since 2020-06-30)",
		"dtv-scan-tables"]]
	assert rows("terrestrial", "bg", "left_out") == [["Sofia (BG-sofia), not in the list", "500 MHz", "channel no longer in use in BG (since 2025-01-01)",
		"dtv-scan-tables"]]
	assert len(rows("terrestrial", "gb", "left_out")) == 1
	assert run_numbers.numbers("terrestrial")["left_out"] == {"above_band": 2, "not_in_use": 1}


def test_a_region_folded_into_a_list_says_where_it_is_now_and_its_town_is_found(run, tmp_path):
	feed(tmp_path, "se-teracom", TERRESTRIAL, [line("Halmstad", 474, "Hallands län"), line("Kista", 482, "Stockholms län"), line("Visby", 490)])
	run(TERRESTRIAL, {"dtv-scan-tables": [ter("Halmstad", "SWE", 474, 706), ter("Oldtown", "SWE", 474, 602)]})
	places = {r[0]: r[3] for r in rows("terrestrial", "se", "overview")}
	assert places == {"Sweden: channels in use (SE-allchannelsinuse)": "every place of the lists per area; Oldtown; Visby",
		"Sweden: Hallands län, all sites (SE-hallandslanallsites)": "Halmstad",
		"Sweden: Stockholms län, all sites (SE-stockholmslanallsites)": "Kista"}
	halmstad = "Halmstad (SE-halmstad), now in Sweden: Hallands län, all sites (SE-hallandslanallsites)"
	assert [r[0] for r in rows("terrestrial", "se", "left_out")] == [halmstad]


def test_a_kept_line_has_its_day_and_the_reason_and_is_not_among_the_lines_left_out(run):
	run(TERRESTRIAL, {"dtv-scan-tables": [ter("Kista", "SWE", 474, 706)]}, previous=[ter("Kista", "SWE", 474, 706, 602)])
	assert rows("terrestrial", "se", "kept") == [["Kista (SE-kista)", "602 MHz", "day 1 of 3", "no source has it any more"],
		["Kista (SE-kista)", "706 MHz", "day 1 of 3", "above the broadcasting band of SE (694 MHz since 2020-06-30)"]]
	assert not rows("terrestrial", "se", "left_out")
	assert rows("terrestrial", "se", "overview") == [["Kista (SE-kista)", "3", "not known", "-", "2, day 1 of 3"]]


def test_the_lines_of_a_source_that_does_not_vote_are_named_with_the_reason(run, tmp_path):
	feed(tmp_path, "se-teracom", TERRESTRIAL, [line("Kista", 474), line("Kista", 602)])
	run(TERRESTRIAL, {"dtv-scan-tables": [ter("Kista", "SWE", 474)]}, vote="off")
	(row,) = rows("terrestrial", "se", "left_out")
	assert row[:2] == ["Kista (SE-kista), now in Sweden: channels in use (SE-allchannelsinuse)", "602 MHz"] and "only se-teracom has it" in row[2] and row[3] == "se-teracom"
	(of,) = run_numbers.numbers("terrestrial")["feeds"]
	assert of["votes"] is False and of["changes"]["added"] == 1 and of["lines"] == 2
	assert "the 1 networks that would change if it voted" in (tmp_path / "README.md").read_text(encoding="utf-8")


def test_what_a_source_that_votes_would_change_is_not_in_the_report(run, tmp_path):
	feed(tmp_path, "se-teracom", TERRESTRIAL, [line("Kista", 474), line("Kista", 602)])
	run(TERRESTRIAL, {"dtv-scan-tables": [ter("Kista", "SWE", 474)]})
	assert not rows("terrestrial", "se", "left_out") and run_numbers.numbers("terrestrial")["feeds"][0]["votes"] is True
	assert "would change if it voted" not in (tmp_path / "README.md").read_text(encoding="utf-8")


def test_every_value_the_sources_disagree_on_is_there_with_the_used_one_in_front(run):
	many = [CableTransponder(306000 + 8000 * n, 6900000, modulation=3) for n in range(30)]
	run(CABLE, {"dtv-scan-tables": [Network("", "A|B", "DEU", 9, many)],
		"openpli": [Network("", "A|B", "DEU", 9, [CableTransponder(t.frequency, t.symbol_rate, modulation=5) for t in many])]})
	found = rows("cables", "de", "disagree")
	assert len(found) == 30 == run_numbers.numbers("cables")["disagree"]
	assert found[0][2] == "modulation" and found[0][3].startswith("**QAM") and found[0][3].count("(1.5, ") == 2


def test_the_pages_together_have_the_numbers_of_the_run(run, tmp_path):
	feed(tmp_path, "se-teracom", TERRESTRIAL, [line("Halmstad", 474, "Hallands län"), line("Kista", 482, "Stockholms län")])
	run(TERRESTRIAL, {"dtv-scan-tables": [ter("Halmstad", "SWE", 474, 706), ter("Bath", "GBR", 482, 754), ter("Europe: all", "", 474)],
		"extra": [ter("Bath", "GBR", 490)]}, previous=[ter("Bath", "GBR", 482, 498)])
	found, total = run_numbers.numbers("terrestrial"), {}
	for (kind, code), parts in report_pages.pages().items():
		text = report_pages.markdown(kind, code, parts)
		for part, p in parts.items():
			total[part] = total.get(part, 0) + len(p.rows)
			assert report_pages.heading(kind, part, len(p.rows)) in text
	assert total == {"overview": found["units"], "left_out": sum(found["left_out"].values()), "kept": found["kept"]}
	assert sum(c["lines"] for c in found["countries"].values()) == found["lines"]
	assert set(found["countries"]) == {code for _, code in report_pages.pages()} == {"gb", "se", "xx"}


def test_the_numbers_need_the_folder_of_the_rows(monkeypatch):
	monkeypatch.delenv(report_pages.ENV, raising=False)
	run_numbers.note("cables", lines=3)
	assert run_numbers.numbers("cables") == {}


def test_a_line_no_tuner_receives_and_a_line_outside_the_bands_are_not_in_the_list(tmp_path):
	def obs(network, name, mhz, rate=6900000):
		return Observation("dtv-scan-tables", 0, name, CableTransponder(int(mhz * 1000), rate), delivery=CABLE, network=network)
	result = networks.combine([obs("DE-a", "A", 306), obs("DE-a", "A", 314, 69), obs("DE-b", "B", 5)], CABLE, Config(weights={"dtv-scan-tables": 1.5}))
	with report_pages.collecting(tmp_path):
		found = network_pages.add(network_report.Made(result, [], [], 3, out_of_band={"dtv-scan-tables": [("nl-Somewhere", "6.18 MHz")]}))
		assert [(r[0], r[1].split(" MHz")[0], r[3]) for r in rows("cables", "de", "left_out")] == [("A (DE-a)", "314", "dtv-scan-tables"),
			("DE-b, not in the list", "5", "dtv-scan-tables")]
		assert [r[:2] for r in rows("cables", "nl", "left_out")] == [["Somewhere (NL-somewhere), not in the list", "6.18 MHz"]]
	assert found["left_out"] == {"out_of_range": 3}


def test_a_missing_source_holds_the_lines_of_its_lists_and_the_day_says_so(tmp_path):
	key = "US-ohiostations"
	made = network_report.Made(networks.NetworkResult(ATSC, [Network(key, "United States: Ohio, stations", "USA", 5,
		[AtscTransponder(473000000)])], [], [], config=Config()), [{"network": key, "name": "x", "transponder": "473 MHz", "days": 1}], [], 3,
		unsettled={"US": ["atsc/us-fcc.json is missing"]})
	with report_pages.collecting(tmp_path):
		network_pages.add(made)
		assert rows("atsc", "us", "kept") == [[f"United States: Ohio, stations ({key})", "473 MHz", "day 1 of 3, not counted in this run",
			"atsc/us-fcc.json is missing"]]
