"""ca-ised (dvbgen/official/parsers/atsc_ca_ised.py) and the lists per province of atsc.xml (dvbgen/official/stationlists.py)."""
import csv
import io
import json
import zipfile

import pytest

from dvbgen.__main__ import main
from dvbgen.formats import networkxml
from dvbgen.model import ATSC
from dvbgen.official import feeds, fetch, guard, network_feed, stationlists, usstates
from dvbgen.official.common import Stats
from dvbgen.official.parsers import atsc_ca_ised as ised
from dvbgen.sources import atsc

from official_samples import folder_files, opener

SAMPLES = {"ca-ised": "ca-ised"}  # the television rows of five provinces and territories, as reduce() leaves them
CA = stationlists.CANADA


def row(**values):
	"""A row of the extract (61 columns) for a digital station in use; values: column number (c33="...") -> text."""
	cells = [""] * 61
	cells[0] = "TX"
	base = {"c1": "473", "c7": "14", "c11": "6M00C7W", "c33": "CAAA-DT", "c35": "BT", "c39": "MB", "c51": "G", "c56": "OP",
		"c54": "A Person", "c55": "1 Some Street"}
	for name, text in {**base, **values}.items():
		cells[int(name[1:])] = text
	return cells


def extract(*rows, name="TAFL_Broadcast-LTAF_RadioDiff.csv"):
	text, data = io.StringIO(), io.BytesIO()
	csv.writer(text).writerows(rows)
	with zipfile.ZipFile(data, "w") as z:
		z.writestr(name, ("\ufeff" + text.getvalue()).encode("utf-8"))
	return data.getvalue()


def parsed(tmp_path, *rows):
	path = tmp_path / ised.FILE
	path.write_bytes(ised.reduce(extract(*rows)))
	stats = Stats()
	return ised.parse({ised.FILE: str(path)}, stats), stats


def channels(lines, network):
	return sorted({n for n in CA.channels() for x in lines if x.network == network and x.values["frequency_hz"] == atsc.centre(n)})


def test_the_sample_gives_the_channels_per_province():
	stats = Stats()
	lines = network_feed.unique(ised.parse(folder_files("ca-ised"), stats))
	assert {x.name for x in lines} == {"Canada: Manitoba, stations", "Canada: Newfoundland and Labrador, stations",
		"Canada: Prince Edward Island, stations"}
	assert channels(lines, "CA-manitobastations") == [7, 9, 13, 14, 19, 27, 32, 35]
	assert channels(lines, "CA-newfoundlandandlabradorstations") == [8, 21]
	assert channels(lines, "CA-princeedwardislandstations") == [8, 13, 25]
	assert not CA.problems(lines)
	# Yukon has only an analogue station, Nunavut none: no list
	assert ("CA-yukonstations", "analogue") in {(x.network, x.status) for x in stats.rest}


def test_what_a_receiver_can_not_find_is_kept_apart(tmp_path):
	lines, stats = parsed(tmp_path, row(), row(c1="477.25", c7="15", c11="5M45C3FNN", c33="CAAB-TV"), row(c1="485", c7="16", c56="AX"),
		row(c1="491", c7="17", c56="AU"), row(c1="497", c7="18", c11="6M00X7W"), row(c1="503", c7="19", c51="16"))
	assert channels(lines, "CA-manitobastations") == [14]
	assert sorted((atsc.centre(n), s) for n, s in ((15, "analogue"), (16, "inactive"), (17, "inactive"), (18, "unlisted"), (19, "inactive"))) == \
		sorted((x.values["frequency_hz"], x.status) for x in stats.rest)


def test_a_channel_that_is_not_the_one_of_the_frequency_is_left_out(tmp_path):
	lines, stats = parsed(tmp_path, row(), row(c1="605", c7="35"), row(c1="617", c7="38"), row(c39="XX"))
	assert len(lines) == 1 and sum(v for k, v in stats.items() if k.startswith("stations left out")) == 3


@pytest.mark.parametrize("data", [b"<html></html>", extract(row(), name="other.txt"), extract(["TX", "99.9"]), extract(row(c35="BC"))],
	ids=["a page", "another file", "short rows", "no television"])  # the bytes of a zip have the time: no ids for xdist
def test_another_file_is_refused(data):
	with pytest.raises(ValueError):
		ised.reduce(data)


def test_no_station_in_use_is_refused(tmp_path):
	with pytest.raises(ValueError, match="no stations"):
		parsed(tmp_path, row(c56="AX"))


def test_no_licensee_is_written_to_disk(tmp_path, monkeypatch):
	(_, url), = ised.FEED.file_entries()
	open_url, asked = opener({"https://www.ic.gc.ca/robots.txt": 404, url: extract(row(), row(c35="BC", c33="CAAA-FM"))})
	monkeypatch.setattr(feeds.registry, "WORKFLOW", (ised.FEED,))
	index = feeds.fetch(str(tmp_path / "raw"), fetch.Fetcher(open_url=open_url, sleep=lambda s: None, out=lambda t: None), out_print=lambda t: None)
	assert "error" not in index["sources"]["ca-ised"] and len(asked) == 2
	written = "".join(p.read_text() for p in (tmp_path / "raw").rglob("*") if p.is_file())
	assert "CAAA-DT" in written and not any(x in written for x in ("A Person", "Some Street", "CAAA-FM"))


def test_the_names_give_keys_of_their_own():
	assert len(CA.keys()) == 13 and CA.keys()["CA-ontariostations"] == "ON" and not set(CA.keys()) & set(usstates.keys())


def test_a_feed_with_the_lists_of_another_country_is_refused():
	assert stationlists.of("CA") is CA and stationlists.of("US").line("OH", 8) == usstates.line("OH", 8)
	assert CA.problems([CA.line("ON", 8)]) == [] and CA.problems([usstates.line("OH", 8)]) and usstates.problems([CA.line("ON", 8)])


# ---------------------------------------------------------------- the feeds of two countries

BASELINE = {"atsc/us-fcc.json": {"transponders": 2, "networks": 1}, "atsc/ca-ised.json": {"transponders": 2, "networks": 1}}


def run(tmp_path, monkeypatch, name, us, ca, previous=None):
	"""A run of the generator for atsc.xml. us, ca: [(area, channel)] of the feeds, None: no feed. -> ({name: [channel]}, report)."""
	monkeypatch.setenv("CABLES_TERRESTRIAL_FEEDS_VOTE", "on")
	base = tmp_path / "baseline.json"
	base.write_text(json.dumps({"networks": BASELINE}))
	monkeypatch.setattr(guard, "BASELINE", str(base))
	folder = tmp_path / f"feeds-{name}"
	(folder / "atsc").mkdir(parents=True)
	for source, lists, lines in (("us-fcc", stationlists.UNITED_STATES, us), ("ca-ised", CA, ca)):
		if lines is not None:
			network_feed.write(str(folder / "atsc" / f"{source}.json"), [lists.line(*x) for x in lines], source, ATSC, "2026-12-23")
	out, report = tmp_path / f"{name}.xml", tmp_path / f"{name}.md"
	args = ["networks", "--delivery", "atsc", "--source", f"channel-plan:channel-plan={atsc.PLAN_FILE}:2", "--feeds", str(folder),
		"--out", str(out), "--report", str(report), "--state-out", str(tmp_path / f"{name}-state.json"), "--remove-after-days", "1"]
	if previous:
		args += ["--previous", str(tmp_path / f"{previous}.xml"), "--state", str(tmp_path / f"{previous}-state.json")]
	assert main(args) == 0
	return {n.name: [atsc.channel(tp) for tp in n.transponders] for n in networkxml.read(str(out), ATSC) if n.name.endswith(", stations")}, \
		report.read_text()


OHIO, ONTARIO = "United States: Ohio, stations", "Canada: Ontario, stations"
US, ON = [("OH", 8), ("OH", 31)], [("ON", 9), ("ON", 20)]


def test_a_missing_feed_holds_the_lists_of_its_own_country_only(tmp_path, monkeypatch):
	before, _ = run(tmp_path, monkeypatch, "a", US, ON)
	assert before == {OHIO: [8, 31], ONTARIO: [9, 20]}
	now, report = run(tmp_path, monkeypatch, "b", [("OH", 8), ("OH", 30)], None, previous="a")
	assert now == {OHIO: [8, 30], ONTARIO: [9, 20]}
	assert "Canada: no line left in this run, because atsc/ca-ised.json is missing" in report and "US: no line left" not in report
	now, report = run(tmp_path, monkeypatch, "c", None, [("ON", 9), ("ON", 21)], previous="a")
	assert now == {OHIO: [8, 31], ONTARIO: [9, 21]} and "US: no line left in this run" in report
