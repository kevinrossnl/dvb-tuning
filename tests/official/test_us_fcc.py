"""us-fcc (dvbgen/official/parsers/atsc_us_fcc.py) and the lists per state of atsc.xml (dvbgen/official/usstates.py)."""
import json
import os
import shutil
from datetime import date

import pytest

from dvbgen import networks
from dvbgen.__main__ import main
from dvbgen.formats import networkxml
from dvbgen.model import ATSC, AtscTransponder, Network
from dvbgen.official import feeds, fetch, guard, network_feed, usstates
from dvbgen.official.common import Stats
from dvbgen.official.parsers import atsc_us_fcc as fcc
from dvbgen.sources import atsc

from official_samples import folder_files, opener

SAMPLES = {"us-fcc": "us-fcc"}  # the stations of four states, as reduce() leaves them
VT = "US-vermontstations"


def channels(lines, network):
	return [n for n in usstates.channels() if any(x.network == network and x.values["frequency_hz"] == atsc.centre(n) for x in lines)]


def changed(tmp_path, name, change):
	"""The sample with one file changed: change([station]) -> [station]. -> {file name: path}."""
	folder = tmp_path / "us-fcc"
	shutil.copytree(os.path.dirname(folder_files("us-fcc")["stations.json"]), folder)
	doc = json.loads((folder / name).read_text())
	(folder / name).write_text(json.dumps({"stations": change(doc["stations"])}))
	return {n: str(folder / n) for n in os.listdir(folder)}


def test_a_state_has_every_channel_once_and_the_channel_in_use():
	stats = Stats()
	lines = network_feed.unique(fcc.parse(folder_files("us-fcc"), stats))
	assert {x.network for x in lines} == {"US-delawarestations", "US-guamstations", "US-rhodeislandstations", VT}
	assert channels(lines, VT) == [2, 7, 10, 14, 16, 20, 28, 32]  # 2: WHNH-CD, whose old frequency is channel 49
	assert len(lines) == len({(x.network, x.values["frequency_hz"]) for x in lines}) and not usstates.problems(lines)
	assert lines[-1].name == "United States: Vermont, stations"


def test_what_is_not_on_the_air_or_not_atsc_is_kept_apart(tmp_path):
	def change(stations):
		by = {x["callSign"]: x for x in stations}
		by["WCAX-TV"]["status"] = "LICENSED AND SILENT"
		by["WETK"].update(service="Low Power Digital TV", rfChannel="6")
		by["WNNE"]["rfChannel"] = "250"  # a radio translator among the television stations
		by["WVNY"]["status"] = "SOMETHING NEW"
		return stations
	stats = Stats()
	lines = fcc.parse(changed(tmp_path, "state-VT.json", change), stats)
	assert channels(lines, VT) == [2, 10, 16, 28]
	assert sorted((x.status, x.values["frequency_hz"]) for x in stats.rest if x.network == VT) == [("inactive", atsc.centre(20)), ("unlisted", atsc.centre(7)),
		("unsupported", atsc.centre(6))]


@pytest.mark.parametrize("change, message", [
	(lambda files: files.pop("state-VT.json"), "the answer for VT is missing"),
	(lambda files: files.pop("stations.json"), "list of all stations is missing")])
def test_a_round_with_a_file_missing_is_refused(change, message):
	files = dict(folder_files("us-fcc"))
	change(files)
	with pytest.raises(ValueError, match=message):
		fcc.parse(files, Stats())


def test_a_state_with_a_station_missing_is_refused(tmp_path):
	with pytest.raises(ValueError, match="VT: 1 stations"):
		fcc.parse(changed(tmp_path, "state-VT.json", lambda s: [x for x in s if x["callSign"] != "WETK"]), Stats())


def answer(*stations, total=False):
	return json.dumps({"status": "OK", "results": {"facilityList": list(stations)} if total else
		{"globalSearchResults": {"fmFacilityList": [{"id": "9"}], "tvFacilityList": list(stations)}}}).encode()


STATION = {"id": "1", "callSign": "WAAA", "communityState": "VT", "activeInd": "Y", "service": "Digital TV", "status": "LICENSED",
	"rfChannel": "20", "partyName": "A Person", "partyPhone": "5550100", "cenEmail": "person@example.org"}


def test_no_contact_person_is_written_to_disk(tmp_path, monkeypatch):
	source = fcc.FEED.__class__(**{**vars(fcc.FEED), "files": fcc.FEED.files[:2]})
	pages = {"https://publicfiles.fcc.gov/robots.txt": 404, source.files[0][1]: answer(STATION, total=True), source.files[1][1]: answer(STATION)}
	open_url, asked = opener(pages)
	monkeypatch.setattr(feeds.registry, "WORKFLOW", (source,))
	index = feeds.fetch(str(tmp_path / "raw"), fetch.Fetcher(open_url=open_url, sleep=lambda s: None, out=lambda t: None), out_print=lambda t: None)
	assert "error" not in index["sources"]["us-fcc"]
	written = "".join(p.read_text() for p in (tmp_path / "raw").rglob("*") if p.is_file())
	assert "WAAA" in written and not any(x in written for x in ("A Person", "5550100", "example.org"))


@pytest.mark.parametrize("data", [b"<html></html>", b"[]", json.dumps({"status": "ERROR", "results": {}}).encode(),
	json.dumps({"status": "OK", "results": {}}).encode(), answer(total=True)])
def test_another_answer_is_refused(data):
	with pytest.raises(ValueError):
		fcc.reduce(data)


def test_a_round_is_one_request_per_state_and_one_for_all():
	entries = fcc.FEED.file_entries()
	assert len(entries) == 57 == len({u for _, u in entries}) and len(usstates.STATES) == 56
	assert all(u.startswith("https://publicfiles.fcc.gov/api/service/") for _, u in entries)


TOTAL_URL, SAMOA_URL = (f"{fcc.API}/{x}" for x in ("tv/facility/getall", "facility/search/AS"))
EMPTY = json.dumps({"status": "OK", "results": {"globalSearchResults": {"tvFacilityList": None}}}).encode()


def fetched(tmp_path, monkeypatch, samoa, total=(STATION,)):
	"""A round of three files: all stations, Vermont and American Samoa (samoa: the answer, or an HTTP status). -> (entry of index.json, [Line] or None)."""
	wanted = ("stations.json", "state-AS.json", "state-VT.json")
	source = fcc.FEED.__class__(**{**vars(fcc.FEED), "files": tuple(x for x in fcc.FEED.files if x[0] in wanted)})
	pages = {TOTAL_URL: answer(*total, total=True), SAMOA_URL: samoa, f"{fcc.API}/facility/search/VT": answer(STATION)}
	open_url, _ = opener(pages)
	monkeypatch.setattr(feeds.registry, "WORKFLOW", (source,))
	index = feeds.fetch(str(tmp_path / "raw"), fetch.Fetcher(open_url=open_url, sleep=lambda s: None, out=lambda t: None), out_print=lambda t: None)
	folder = tmp_path / "raw" / source.raw
	files = {p.name: str(p) for p in folder.iterdir()} if folder.is_dir() else None
	return index["sources"]["us-fcc"], files and fcc.parse(files, Stats())


@pytest.mark.parametrize("samoa", [answer(), EMPTY, 404, json.dumps({"status": "NO RESULTS", "results": {}}).encode()],
	ids=["an empty list", "no list", "HTTP 404", "another status"])
def test_a_territory_without_a_station_is_no_error_and_no_list(tmp_path, monkeypatch, samoa):
	entry, lines = fetched(tmp_path, monkeypatch, samoa)
	assert "error" not in entry and {x.network for x in lines} == {VT}


def test_a_station_in_a_territory_makes_its_list(tmp_path, monkeypatch):
	station = {**STATION, "id": "2", "callSign": "KAAA", "communityState": "AS", "rfChannel": "5"}
	_, lines = fetched(tmp_path, monkeypatch, answer(station), total=(STATION, station))
	assert {(x.name, x.values["frequency_hz"]) for x in lines} == {("United States: Vermont, stations", atsc.centre(20)),
		("United States: American Samoa, stations", atsc.centre(5))}
	for n, samoa in enumerate((answer(), 404)):  # a station in the list of all stations that its answer does not have
		with pytest.raises(ValueError, match="AS"):
			fetched(tmp_path / str(n), monkeypatch, samoa, total=(STATION, station))


@pytest.mark.parametrize("status", [403, 429, 500])
def test_a_refusal_ends_the_round_also_for_a_territory(tmp_path, monkeypatch, status):
	entry, lines = fetched(tmp_path, monkeypatch, status)
	assert str(status) in entry["error"] and lines is None


def test_only_the_territories_may_miss():
	assert not any(f"state-{s}.json" in fcc.FEED.may_miss for s in usstates.STATES if s not in usstates.MAY_BE_EMPTY)


def test_the_names_give_56_keys_of_their_own():
	assert len(usstates.keys()) == 56 and usstates.keys()["US-newyorkstations"] == "NY" and usstates.keys()["US-virginislandsstations"] == "VI"


# ---------------------------------------------------------------- two feeds, one list; and a feed that is not whole

def feed_file(folder, source, lines):
	(folder / "atsc").mkdir(parents=True, exist_ok=True)
	network_feed.write(str(folder / "atsc" / f"{source}.json"), lines, source, ATSC, "2026-12-22")


def atsc3(state, channel):
	"""The line of a channel with only ATSC 3.0 stations, as the feed of the TV Query has it."""
	line = usstates.line(state, channel)
	line.status, line.note = "unsupported", "ATSC 3.0"
	return line


def run(tmp_path, monkeypatch, name, full, low=None, previous=None, baseline=None, only3=()):
	"""A run of the generator for atsc.xml. full, low: [(state, channel)] of the two feeds; only3: those the second feed marks as
	only ATSC 3.0. -> ({state: [channel]}, report)."""
	monkeypatch.setenv("CABLES_TERRESTRIAL_FEEDS_VOTE", "on")
	base = tmp_path / "baseline.json"
	base.write_text(json.dumps({"networks": baseline or {}}))
	monkeypatch.setattr(guard, "BASELINE", str(base))
	folder = tmp_path / f"feeds-{name}"
	folder.mkdir()
	if full is not None:
		feed_file(folder, "us-fcc", [usstates.line(*x) for x in full])
	if low is not None:
		feed_file(folder, "us-fcctvq", [usstates.line(*x) for x in low] + [atsc3(*x) for x in only3])
	out, report = tmp_path / f"{name}.xml", tmp_path / f"{name}.md"
	args = ["networks", "--delivery", "atsc", "--source", f"channel-plan:channel-plan={atsc.PLAN_FILE}:2", "--feeds", str(folder),
		"--out", str(out), "--report", str(report), "--state-out", str(tmp_path / f"{name}-state.json"), "--remove-after-days", "1"]
	if previous:
		args += ["--previous", str(tmp_path / f"{previous}.xml"), "--state", str(tmp_path / f"{previous}-state.json")]
	assert main(args) == 0
	found = {}
	for net in networkxml.read(str(out), ATSC):
		if net.key in usstates.keys():
			found[usstates.keys()[net.key]] = [atsc.channel(tp) for tp in net.transponders]
	return found, report.read_text()


def test_the_feeds_make_one_list_per_state_with_every_channel_once(tmp_path, monkeypatch):
	found, _ = run(tmp_path, monkeypatch, "a", [("OH", 8), ("OH", 31), ("VT", 20)], [("OH", 31), ("OH", 15), ("UT", 5)], baseline=BASELINE)
	assert found == {"OH": [8, 15, 31], "UT": [5], "VT": [20]}
	names = [n.name for n in networkxml.read(str(tmp_path / "a.xml"), ATSC)]
	assert "United States: Ohio, stations" in names and "United States: all channels, scan list" in names


BASELINE = {"atsc/us-fcc.json": {"transponders": 3, "networks": 2}, "atsc/us-fcctvq.json": {"transponders": 2, "networks": 2}}
FULL, LOW = [("OH", 8), ("OH", 31), ("VT", 20)], [("OH", 15), ("UT", 5)]


@pytest.mark.parametrize("full, low, why", [
	(FULL, None, "atsc/us-fcctvq.json is missing"), (None, LOW, "atsc/us-fcc.json is missing"), (None, None, "is missing"),
	(FULL, LOW[:1], "atsc/us-fcctvq.json is not whole (1 lines in 1 states"), (FULL[1:], LOW, "atsc/us-fcc.json is not whole")])
def test_a_missing_or_half_feed_takes_no_line_away(tmp_path, monkeypatch, full, low, why):
	before, _ = run(tmp_path, monkeypatch, "a", FULL, LOW, baseline=BASELINE)
	now, report = run(tmp_path, monkeypatch, "b", full, low, previous="a", baseline=BASELINE)
	assert now == before and why in report
	again, _ = run(tmp_path, monkeypatch, "c", full, low, previous="b", baseline=BASELINE)
	assert again == before


def test_a_feed_without_a_lower_limit_is_only_reported(tmp_path, monkeypatch):
	found, report = run(tmp_path, monkeypatch, "a", FULL, LOW, baseline={"atsc/us-fcc.json": BASELINE["atsc/us-fcc.json"]})
	assert found == {"OH": [8, 31], "VT": [20]}
	(row,) = [x for x in report.splitlines() if "does not vote" in x and "us-fcctvq" in x]
	assert "no lower limit yet" in row and "would remove" not in row and "no line left in this run" not in report


def test_a_station_that_left_a_whole_feed_leaves_the_list(tmp_path, monkeypatch):
	run(tmp_path, monkeypatch, "a", FULL, LOW, baseline=BASELINE)
	now, report = run(tmp_path, monkeypatch, "b", FULL, [("OH", 16), ("UT", 5)], previous="a", baseline=BASELINE)
	assert now == {"OH": [8, 16, 31], "UT": [5], "VT": [20]} and "no line left in this run" not in report


def test_a_channel_with_only_atsc_3_stations_is_not_in_the_list(tmp_path, monkeypatch):
	"""The API does not say which stations send only ATSC 3.0, the TV Query does; the same channel in another state stays."""
	found, report = run(tmp_path, monkeypatch, "a", [*FULL, ("UT", 31)], LOW, baseline=BASELINE, only3=[("OH", 31), ("OH", 6)])
	assert found == {"OH": [8, 15], "UT": [5, 31], "VT": [20]}
	assert "only ATSC 3.0 stations, not in the lists per state: Ohio 6, 31." in report and "no line left in this run" not in report


def test_a_channel_with_an_atsc_1_station_too_stays(tmp_path, monkeypatch):
	found, report = run(tmp_path, monkeypatch, "a", FULL, [*LOW, ("OH", 31)], baseline=BASELINE, only3=[("OH", 31)])
	assert found == {"OH": [8, 15, 31], "UT": [5], "VT": [20]} and "not in the lists per state" not in report


def test_a_state_with_only_an_atsc_3_channel_does_not_hold_the_lists(tmp_path, monkeypatch):
	"""The feed of the API is whole, also when the mark of the other feed takes its only channel of a state."""
	run(tmp_path, monkeypatch, "a", FULL, LOW, baseline=BASELINE)
	now, report = run(tmp_path, monkeypatch, "b", FULL, LOW, previous="a", baseline=BASELINE, only3=[("VT", 20)])
	assert now == {"OH": [8, 15, 31], "UT": [5]} and "no line left in this run" not in report


def test_the_mark_of_a_feed_without_a_lower_limit_takes_nothing_away(tmp_path, monkeypatch):
	found, report = run(tmp_path, monkeypatch, "a", FULL, LOW, baseline={"atsc/us-fcc.json": BASELINE["atsc/us-fcc.json"]}, only3=[("OH", 31)])
	assert found == {"OH": [8, 31], "VT": [20]} and "not in the lists per state" not in report


def test_a_mark_in_the_feed_of_the_api_does_not_decide(tmp_path):
	"""The API marks a low power station on channel 6; it does not know the other low power stations on that channel."""
	limits = {"atsc/us-fcc.json": {}, "atsc/us-fcctvq.json": {}}
	assert usstates.atsc3_only([("atsc/us-fcc.json", {}, [atsc3("OH", 6)]), ("atsc/us-fcctvq.json", {}, [atsc3("OH", 31)])], limits) == {
		("US-ohiostations", atsc.centre(31))}


def test_both_feeds_have_a_lower_limit_of_every_state_that_has_a_station():
	limits = guard.read_baseline(guard.BASELINE)
	assert [limits[f.feed]["networks"] for f in (fcc.FEED, fcc.FEED_QUERY)] == [len(usstates.STATES) - len(usstates.MAY_BE_EMPTY), len(usstates.STATES)] == [54, 56]


def test_days_are_not_counted_while_a_group_is_held():
	old, tp = [Network("US-ohiostations", "Ohio", transponders=[AtscTransponder(atsc.centre(8), 6)])], date(2026, 12, 22)
	_, state, kept, _ = networks.retain(old, [], ATSC, {}, 3, tp, hold={"US-ohiostations"})
	assert state["missing"][0]["days"] == [] and kept[0]["days"] == 0
	_, state, kept, _ = networks.retain(old, [], ATSC, state, 3, tp)
	assert kept[0]["days"] == 1


def test_a_feed_of_the_maintainers_with_another_list_is_left_out(tmp_path):
	right = usstates.line("OH", 8)
	assert usstates.problems([right]) == []
	for wrong in (network_feed.make_line(ATSC, "US", "Ohio", right.values), network_feed.make_line(ATSC, "US", right.name,
			dict(right.values, frequency_hz=180000000)), network_feed.make_line(ATSC, "US", right.name, {"frequency_hz": atsc.centre(8)}),
			network_feed.make_line(ATSC, "US", right.name, dict(right.values, frequency_hz=atsc.centre(40)))):
		assert usstates.problems([wrong])
		feed_file(tmp_path, "us-fcctvq", [wrong])
		assert feeds.read_maintainers(str(tmp_path), out=lambda t: None) == {}
	feed_file(tmp_path, "us-fcctvq", [right])
	assert list(feeds.read_maintainers(str(tmp_path))) == ["atsc/us-fcctvq.json"]
