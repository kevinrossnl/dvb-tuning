"""dvbgen/feed.py: the generic feed format, the observations source and the feed command."""
import glob
import json
import os

import pytest

from dvbgen import __main__ as cli
from dvbgen import feed
from dvbgen.formats import satxml
from dvbgen.combine import Config, combine
from dvbgen.model import Observation, Transponder
from dvbgen.sources import observations, satxml_source

DATA = os.path.join(os.path.dirname(__file__), "..", "data")


def obs(freq, pol=0, sr=27500000, position=192, **extra):
	return Observation("lyngsat", position, "Astra 1KR/1L/1M/1N", Transponder(freq, pol, sr, 3, 1, 2, **extra))


def test_roundtrip_keeps_every_field():
	o = [obs(11229000, 1, 22000000, is_id=5, pls_mode=1, pls_code=262141, t2mi_plp_id=0, t2mi_pid=4098),
		obs(10773000).copy(updated="2026-11-30"), obs(4063000, 2, 5000000, position=31)]
	back = feed.loads(feed.dumps(o, "lyngsat", "2026-12-12", 1.5))
	assert sorted(repr((b.position, b.transponder, b.updated)) for b in back) == sorted(repr((a.position, a.transponder, a.updated)) for a in o)
	assert all(b.source == "lyngsat" and b.satellite == "Astra 1KR/1L/1M/1N" for b in back)


def test_roundtrip_of_a_real_satellites_xml():
	o = satxml_source.observations(os.path.join(DATA, "oe-alliance-satellites.xml"), "x")
	back = feed.loads(feed.dumps(o, "x", "2026-12-12"))
	assert len(back) == len(o)
	assert sorted(repr((b.position, b.satellite, b.transponder)) for b in back) == sorted(repr((a.position, a.satellite, a.transponder)) for a in o)


def test_values_are_written_as_text():
	text = feed.dumps([obs(11229000, 1, 22000000)], "lyngsat", "2026-12-12")
	r = json.loads(text)["observations"][0]
	assert r == {"position": 192, "satellite": "Astra 1KR/1L/1M/1N", "frequency": 11229000, "polarization": "V",
		"symbol_rate": 22000000, "fec": "3/4", "system": "DVB-S2", "modulation": "8PSK"}


def test_sorted_one_line_per_observation_so_changes_stay_small():
	a = [obs(12000000), obs(11000000), obs(11500000, position=130)]
	text = feed.dumps(a, "lyngsat", "2026-12-12")
	assert feed.dumps(list(reversed(a)), "lyngsat", "2026-12-12") == text  # order of the input does not matter
	lines = text.splitlines()
	assert lines[0].startswith('{"format": "dvb-tuning-satellite-feed", "version": 1') and lines[1] == ' "observations": ['
	assert [json.loads(line.strip().rstrip(","))["frequency"] for line in lines[2:-1]] == [11500000, 11000000, 12000000]
	changed = feed.dumps([obs(12000000), obs(11000000, sr=30000000), obs(11500000, position=130)], "lyngsat", "2026-12-12")
	assert sum(1 for x, y in zip(text.splitlines(), changed.splitlines()) if x != y) == 1


def test_empty_feed():
	assert feed.loads(feed.dumps([], "kingofsat", "2026-12-12")) == []


@pytest.mark.parametrize("change, message", [
	(lambda d: d.update(format="other"), "not a feed"),
	(lambda d: d.update(version=2), "unsupported feed version"),
	(lambda d: d.update(observations={}), "must be a list"),
	(lambda d: d["observations"][0].pop("frequency"), "missing frequency"),
	(lambda d: d["observations"][0].update(url="https://example.org"), "unknown url"),
	(lambda d: d["observations"][0].update(polarization="X"), "polarization"),
	(lambda d: d["observations"][0].update(fec="9/7"), "fec"),
	(lambda d: d["observations"][0].update(frequency="11229000"), "frequency"),
	(lambda d: d["observations"][0].update(frequency=True), "frequency"),
	(lambda d: d["observations"][0].update(position=4000), "position"),
	(lambda d: d["observations"][0].update(t2mi_pid=-1), "t2mi_pid"),
	(lambda d: d["observations"][0].update(satellite=["x"]), "satellite"),
])
def test_invalid_feeds_are_refused(change, message):
	data = json.loads(feed.dumps([obs(11229000)], "lyngsat", "2026-12-12"))
	change(data)
	with pytest.raises(feed.FeedError, match=message):
		feed.loads(json.dumps(data))


def test_not_json_is_refused():
	with pytest.raises(feed.FeedError, match="not valid JSON"):
		feed.loads("{")


def test_observations_source_reads_a_feed_under_its_own_name(tmp_path):
	path = tmp_path / "lyngsat.json"
	feed.write(str(path), [obs(11229000), obs(10773000)], "lyngsat", "2026-12-12", 1.5)
	o = observations.observations(str(path), "maintainer-lyngsat")
	assert [x.source for x in o] == ["maintainer-lyngsat"] * 2
	assert [x.index for x in o] == [0, 1]


def test_feed_command_and_combine_with_a_feed(tmp_path):
	sat = os.path.join(DATA, "openpli-satellites.xml")
	out = tmp_path / "openpli.json"
	assert cli.main(["feed", "--source", f"openpli={sat}", "--out", str(out), "--generated", "2026-12-12", "--weight-hint", "1"]) == 0
	data = json.loads(out.read_text())
	assert data["source"] == "openpli" and data["generated"] == "2026-12-12" and data["weight_hint"] == 1.0
	xml, report = tmp_path / "s.xml", tmp_path / "r.md"
	assert cli.main(["combine", "--source", f"observations:feed={out}", "--source", f"openpli={sat}", "--min-sources", "2",
		"--names-from", "openpli", "--out", str(xml), "--report", str(report)]) == 0
	flat = lambda sats: sorted(repr((x.position, t)) for x in sats for t in x.transponders)
	assert flat(satxml.read(str(xml))) == flat(satxml.read(sat))  # a feed and its own source agree on everything
	assert "with disagreements: 0" in report.read_text()


def test_feed_weighs_like_any_other_source():
	scan = Observation("receiver", 192, "Astra", Transponder(11229000, 1, 22000000, 3, 1, 2))
	o = feed.loads(feed.dumps([obs(11229000, 1, 27500000)], "lyngsat", "2026-12-12")) + [scan]
	result = combine(o, Config(weights={"lyngsat": 1.5, "receiver": 3}, min_sources=1))
	assert result.satellites[0].transponders[0].symbol_rate == 22000000


def test_register_adds_a_source_type(tmp_path):
	cli.register("test-only", lambda path, name: [obs(11229000).copy(source=name)])
	try:
		out = tmp_path / "f.json"
		assert cli.main(["feed", "--source", f"test-only:t={tmp_path}", "--out", str(out), "--generated", "2026-12-12"]) == 0
		assert json.loads(out.read_text())["source"] == "t"
	finally:
		del cli.LOADERS["test-only"]


def test_a_list_or_object_where_text_belongs_is_refused():
	"""Found by tests/generator/test_parser_properties.py: a list as polarization, fec, system or modulation raised TypeError
	(unhashable) instead of FeedError."""
	for key in ("polarization", "fec", "system", "modulation"):
		for value in ([], {}, ["H"]):
			record = {"position": 192, "satellite": "x", "frequency": 11229000, "polarization": "V", "symbol_rate": 22000000, key: value}
			text = json.dumps({"format": feed.FORMAT, "version": feed.VERSION, "source": "f", "observations": [record]})
			with pytest.raises(feed.FeedError, match=key):
				feed.loads(text)


# --- header of the maintainers' feeds: schema_version and source_fetched ---------------------------------

def _one():
	from dvbgen.model import Service
	o = Observation("x", 192, "Astra", Transponder(11229000, 1, 22000000, 2, 1, 2))
	o.tsid, o.onid = 1011, 1
	o.services = [Service(sid=28106, name="Das Erste HD", provider="ARD", service_type=25)]
	return o


def test_the_header_carries_source_fetched_and_schema_version():
	text = feed.dumps([_one()], "lyngsat", "2026-12-14", weight_hint=1.5, source_fetched="2026-12-13T13:41:19Z",
		schema_version=feed.SCHEMA_VERSION)
	first = text.split("\n", 1)[0]
	assert first == ('{"format": "dvb-tuning-satellite-feed", "version": 1, "source": "lyngsat", "generated": "2026-12-14", '
		'"source_fetched": "2026-12-13T13:41:19Z", "schema_version": 3, "weight_hint": 1.5,')
	meta = feed.meta(text)
	assert meta == {"source": "lyngsat", "generated": "2026-12-14", "source_fetched": "2026-12-13T13:41:19Z",
		"schema_version": 3}
	(o,) = feed.loads(text)
	assert (o.tsid, o.onid) == (1011, 1) and o.services[0].name == "Das Erste HD"  # services: an optional field
	assert feed.meta(feed.dumps([], "kingofsat", "2026-12-14")) == {"source": "kingofsat", "generated": "2026-12-14",
		"source_fetched": None, "schema_version": None}
	assert {"services", "source_fetched", "schema_version"} <= feed.FEATURES


def test_the_feeds_in_the_repository_are_read_with_their_header():
	paths = glob.glob(os.path.join(os.path.dirname(__file__), "..", "..", "inputs", "feeds", "*.json"))
	assert paths
	for path in paths:
		meta = feed.meta(open(path, encoding="utf-8").read())
		assert feed.read(path) and meta["generated"]
		assert 1 <= (meta["schema_version"] or 1) <= feed.SCHEMA_VERSION and (meta["source_fetched"] is None or meta["source_fetched"][:4].isdigit())


@pytest.mark.parametrize("head, message", [
	('"schema_version": "1"', "schema_version"), ('"schema_version": 0', "schema_version"),
	('"schema_version": true', "schema_version"), ('"source_fetched": 20261213', "source_fetched"),
	('"source_fetched": "yesterday"', "source_fetched")], ids=["text", "zero", "bool", "number", "not-a-date"])
def test_a_wrong_header_value_is_refused(head, message):
	text = feed.dumps([_one()], "lyngsat", "2026-12-14").replace('"generated": "2026-12-14"', '"generated": "2026-12-14", ' + head, 1)
	with pytest.raises(feed.FeedError, match=message):
		feed.loads(text)


def test_a_newer_schema_version_is_read_and_named():
	text = feed.dumps([_one()], "lyngsat", "2026-12-14", schema_version=feed.SCHEMA_VERSION + 1)
	assert len(feed.loads(text)) == 1
	assert "newer than this generator knows" in feed.age_note(feed.meta(text), "2026-12-14")


def test_the_age_of_the_source_is_noted():
	from datetime import date
	meta = {"source": "lyngsat", "generated": "2026-12-14", "source_fetched": "2026-11-20T08:00:00Z", "schema_version": 1}
	note = feed.age_note(meta, date(2026, 12, 14))
	assert note == "source read 2026-11-20 (24 days ago, older than 14 days: the maintainers' upload is due)"
	meta["source_fetched"] = "2026-12-13T13:41:19Z"
	assert feed.age_note(meta, date(2026, 12, 14)) == "source read 2026-12-13 (1 day ago)"
	meta["source_fetched"] = None
	assert feed.age_note(meta, date(2026, 12, 14)) == "date the source was read not given"
