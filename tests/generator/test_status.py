"""The status of a feed line (dvbgen/status.py): a feed keeps everything its source gives, the lists are made from the normal
lines only."""
import json
from dataclasses import replace

import pytest

from dvbgen import feed, status
from dvbgen.__main__ import main
from dvbgen.formats import registry
from dvbgen.model import CABLE, TERRESTRIAL, Observation, Transponder
from dvbgen.official import feeds, network_feed
from dvbgen.official.common import Stats, left_out


def obs(freq=11700000, **kw):
	return Observation("x", 192, "Astra", Transponder(freq, 0, 27500000, 3, 1, 2), **kw)


def line_with_status():
	return obs(12207000, tsid=7500, onid=318, status="test", note="test services only", more={"rolloff": "0.20",
		"first_seen": "2026-12-22", "extra": {"lock": True, "tables": ["nit 1", "nit 2"], "muxes": 9}})


def test_a_satellite_feed_keeps_the_line_and_the_reader_gives_the_normal_ones():
	text = feed.dumps([line_with_status(), obs()], "x", "2026-12-22", schema_version=feed.SCHEMA_VERSION)
	assert [o.transponder.frequency for o in feed.loads(text)] == [11700000]
	every = feed.loads(text, statuses=None)
	assert [(o.status, o.note) for o in every] == [(None, None), ("test", "test services only")]
	assert every[1].more == line_with_status().more
	assert [o.status for o in feed.loads(text, statuses=("test",))] == ["test"]
	assert feed.dumps(every, "x", "2026-12-22", schema_version=feed.SCHEMA_VERSION) == text  # stable


def test_the_normal_lines_are_read_as_without_the_others():
	"""Also what counts over the whole feed: the order (index), and whether the feed knows the PLS."""
	pls = replace(line_with_status(), transponder=replace(line_with_status().transponder, pls_mode=1, pls_code=5))
	alone, together = (feed.loads(feed.dumps(lines, "x", "2026-12-22")) for lines in ([obs(), obs(12600000)],
		[obs(), pls, obs(12600000)]))
	assert alone == together and [o.pls_known for o in together] == [False, False]
	assert [o.index for o in together] == [0, 1]


def test_normal_is_not_written():
	assert "status" not in feed.dumps([obs(status="normal")], "x", "2026-12-22")
	data = json.loads(feed.dumps([obs()], "x", "2026-12-22"))
	data["observations"][0]["status"] = "normal"
	assert feed.loads(json.dumps(data))[0] == feed.loads(feed.dumps([obs()], "x", "2026-12-22"))[0]


@pytest.mark.parametrize("change", [{"status": "odd"}, {"status": ["test"]}, {"note": ""}, {"note": "x" * 201}, {"note": "a\nb"},
	{"last_seen": "yesterday"}, {"rolloff": 0.2}, {"extra": []}, {"extra": {"A b": 1}}, {"extra": {"a": {"b": 1}}},
	{"extra": {"a": "x" * 101}}, {"extra": {"a": 1.5}}, {"extra": {f"k{i}": 1 for i in range(17)}}])
def test_a_wrong_field_is_refused_also_on_a_line_that_is_not_read(change):
	data = json.loads(feed.dumps([line_with_status()], "x", "2026-12-22"))
	data["observations"][0].update(change)
	with pytest.raises(feed.FeedError):
		feed.loads(json.dumps(data))
	line = network_feed.make_line(TERRESTRIAL, "NL", "Lopik", {"centre_frequency": 674000000})
	line.status = "test"
	data = json.loads(network_feed.dumps([line], "x", TERRESTRIAL, "2026-12-22"))
	data["observations"][0].update(change)
	with pytest.raises(network_feed.FeedError):
		network_feed.loads(json.dumps(data))


def test_a_newer_version_with_new_fields_and_statuses_breaks_nothing():
	data = json.loads(feed.dumps([obs(), obs(11800000)], "x", "2026-12-22", schema_version=feed.SCHEMA_VERSION + 1))
	data["observations"][0]["orbit"] = {"inclined": True}
	data["observations"][1]["status"] = "occasional"
	assert [o.transponder.frequency for o in feed.loads(json.dumps(data))] == [11700000]  # an unknown status is not normal
	assert len(feed.loads(json.dumps(data), statuses=None)) == 2
	line = network_feed.make_line(CABLE, "NL", "Ziggo", {"frequency": 474000, "symbol_rate": 6875000})
	data = json.loads(network_feed.dumps([line], "x", CABLE, "2026-12-22"))
	data.update(schema_version=max(network_feed.READ_VERSIONS) + 1, licence_url="x")
	data["observations"][0]["power"] = 5
	assert len(network_feed.loads(json.dumps(data))[1]) == 1
	data["schema_version"] = network_feed.STATUS_VERSION  # this version knows its fields: a mistake
	with pytest.raises(network_feed.FeedError):
		network_feed.loads(json.dumps(data))


def test_a_network_feed_is_version_4_only_with_such_a_line():
	def lines():
		return [network_feed.make_line(TERRESTRIAL, "NL", name, {"centre_frequency": 674000000}) for name in ("Lopik", "Goes")]
	plain = network_feed.dumps(lines(), "x", TERRESTRIAL, "2026-12-22")
	assert '"schema_version": 3' in plain and "status" not in plain
	mixed = lines()
	mixed[1].status, mixed[1].note = "inactive", "stopped"
	text = network_feed.dumps(mixed, "x", TERRESTRIAL, "2026-12-22")
	assert '"schema_version": 4' in text
	assert [line.name for line in network_feed.loads(text)[1]] == ["Lopik"]
	assert [line.status for line in network_feed.loads(text, statuses=None)[1]] == ["inactive", None]


def test_a_planned_line_makes_a_feed_of_version_5():
	"""A reader of before does not know the status: it takes it from a newer version only, as not normal (loads, newer)."""
	lines = [network_feed.make_line(TERRESTRIAL, "NL", name, {"centre_frequency": 674000000}) for name in ("Lopik", "Goes", "Smilde")]
	lines[1].status, lines[1].note = "planned", "still to be assigned"
	lines[2].status = "inactive"
	text = network_feed.dumps(lines, "x", TERRESTRIAL, "2026-12-23")
	assert '"schema_version": 5' in text and 5 in network_feed.READ_VERSIONS
	assert [line.name for line in network_feed.loads(text)[1]] == ["Lopik"]
	assert [line.name for line in network_feed.loads(text, statuses=("planned",))[1]] == ["Goes"]
	assert "planned" not in status.LISTS
	with pytest.raises(network_feed.FeedError):  # a line with it in a feed that says it is older
		network_feed.loads(text.replace('"schema_version": 5', '"schema_version": 4'), statuses=None)


def test_the_generator_leaves_the_other_lines_out(tmp_path):
	args = ["combine", "--min-sources", "1"]
	out = []
	for name, lines in (("plain", [obs()]), ("mixed", [obs(), line_with_status()])):
		feed.write(str(tmp_path / f"{name}.json"), lines, "x", "2026-12-22")
		assert main(args + ["--source", f"observations:x={tmp_path}/{name}.json", "--out", str(tmp_path / f"{name}.xml")]) == 0
		out.append((tmp_path / f"{name}.xml").read_text().split("-->", 1)[1])
	assert out[0] == out[1] and "11700000" in out[0]


def test_every_format_takes_the_normal_lines_unless_it_says_otherwise():
	assert all(f.statuses == status.LISTS for f in registry.FORMATS)
	meter = registry.Format("meter", "meter", "", statuses=("normal", "test"))
	text = feed.dumps([obs(), line_with_status()], "x", "2026-12-22")
	assert len(feed.loads(text, statuses=meter.statuses)) == 2


def test_the_steps_of_the_workflow_keep_the_lines(tmp_path):
	"""export writes them, the zip and unpack keep them, the guard and read_folder do not see them."""
	source = feeds.registry.BY_NAME["nl-rdi"]
	raw = tmp_path / "raw"
	raw.mkdir()
	(raw / source.raw).write_text("x")

	def parse(data, stats):
		normal = [network_feed.make_line(TERRESTRIAL, "NL", f"Site {i}", {"centre_frequency": 474000000}) for i in range(20)]
		for i in range(20):
			line = network_feed.make_line(TERRESTRIAL, "NL", f"Old {i}", {"centre_frequency": 482000000})
			left_out(stats, "rows left out: stopped", "inactive", line, "stopped")
		left_out(stats, "rows left out: stopped", "inactive", normal[0].__class__(**vars(normal[0])), "the same as a normal line")
		left_out(stats, "rows left out: stopped", "inactive", network_feed.make_line(TERRESTRIAL, "NL", "Low", {"centre_frequency": 5}))
		return normal
	fake = replace(source, parse=parse)
	lines, stats = feeds.parse_source(fake, str(raw))
	assert (len(lines), len(stats.rest)) == (20, 20)
	assert stats["rows left out: stopped"] == 22 and stats["lines left out that the feed can not hold"] == 1
	path = tmp_path / "feeds" / source.feed
	path.parent.mkdir(parents=True)
	network_feed.write(str(path), lines + stats.rest, source.name, TERRESTRIAL, "2026-12-22")
	(tmp_path / "feeds" / "index.json").write_text("{}")
	feeds.write_zip(str(tmp_path / "f.zip"), str(tmp_path / "feeds"))
	assert feeds.unpack(str(tmp_path / "f.zip"), str(tmp_path / "open")) == 1
	(_, _, normal), = feeds.read_folder(str(tmp_path / "open"))
	(_, _, every), = feeds.read_folder(str(tmp_path / "open"), statuses=None)
	assert (len(normal), len(every)) == (20, 40)
	assert len(feeds.normal(every)) == 20


def test_left_out_without_a_place_to_keep_the_line():
	from collections import Counter
	line = network_feed.make_line(TERRESTRIAL, "NL", "Lopik", {"centre_frequency": 674000000})
	counter = Counter()
	left_out(counter, "why", "test", line)
	assert counter == {"why": 1}  # a caller that only counts
	stats = Stats()
	left_out(stats, "why", "test", line, "a test licence", multiplex="MUX 1", empty="")
	assert stats == {"why": 1} and stats.rest[0].more == {"extra": {"multiplex": "MUX 1"}}
