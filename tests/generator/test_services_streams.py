"""Channels of multistream transponders (dvbgen/services.py confirmed_streams): a source that does not name the stream only
confirms the channels of a stream another source names, by the IDs."""
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from dvbgen import feed, left_out, services, status
from dvbgen.__main__ import main
from dvbgen.combine import Config, combine
from dvbgen.formats import dvbv5, lamedb5, vdr
from dvbgen.model import Observation, Service, Transponder

ROOT = Path(__file__).resolve().parents[2]
DAY = date(2026, 12, 28)


def config(**kw):
	return Config(weights={"lyngsat": 1.5, "kingofsat": 1.0, "other": 1.5}, min_sources=99, single_source_weight=2, enough_alone={"lyngsat", "other"}, **kw)


def line(source="lyngsat", is_id=4, tsid=203, sids=(1551,), freq=12536000, position=-50, onid=8572, pls=(1, 131070), name="Rai 1", pol=0, **kw):
	tp = Transponder(freq, pol, 35300000, 2, 1, 2, is_id=is_id, pls_mode=pls[0], pls_code=pls[1], **kw)
	return Observation(source, position, "Eutelsat 5 West B", tp, tsid=tsid, onid=onid, services=[Service(s, name, "RAI", 25) for s in sids])


def unnamed(source="kingofsat", freq=12535000, name="RAI 1", **kw):
	"""A line of a source that does not name the stream."""
	o = line(source, None, freq=freq, pls=(None, None), name=name, **kw)
	o.status = status.STREAM
	return o


def build(lines, streams, cfg=None):
	cfg = cfg or config()
	return services.build(combine(lines, cfg), cfg, today=DAY, streams=streams)


def found(groups):
	return [(tp["is_id"] if "is_id" in tp else None, s["sid"]) for data in groups.values() for tp in data["transponders"] for s in tp["services"]]


def test_one_stream_fits():
	lines = [line(), line(is_id=1, tsid=153, sids=(1301,))]
	assert build(lines, []) == {}
	groups = build(lines, [unnamed()])
	(tp,) = groups[("satellite", "5.0W")]["transponders"]
	assert (tp["is_id"], tp["pls_mode"], tp["pls_code"], tp["frequency"], tp["tsid"], tp["onid"]) == (4, 1, 131070, 12536000, 203, 8572)
	(s,) = tp["services"]
	assert (s["sid"], s["name"], s["confirmations"]) == (1551, "Rai 1", {"kingofsat": 1, "lyngsat": 1})


def test_two_streams_with_these_ids_give_nothing():
	assert build([line(), line(is_id=5)], [unnamed()]) == {}
	assert build([line(), line(is_id=5, sids=(9,))], [unnamed()]) == {}  # also when only one has the channel
	assert build([line(), line(is_id=None, pls=(None, None))], [unnamed()]) == {}  # or when the other names no stream
	assert build([line(), line(is_id=4, t2mi_plp_id=0)], [unnamed()]) == {}


@pytest.mark.parametrize("other", [{"tsid": 204}, {"onid": 8573}, {"sids": (1552,)}, {"position": -80}, {"pol": 1}, {"freq": 12530000}])
def test_other_ids_or_another_carrier_give_nothing(other):
	assert build([line()], [unnamed(**other)]) == {}


def test_it_adds_no_channel_and_no_transponder():
	groups = build([line()], [unnamed(sids=(1551, 1552)), unnamed(tsid=999)])
	assert found(groups) == [(4, 1551)]
	assert build([], [unnamed()]) == {}
	# two sources without the stream confirm each other's channel, but the one that names the stream does not have it
	assert build([line()], [unnamed(sids=(7,)), unnamed("other", sids=(7,))]) == {}
	# only a source of STREAM_LISTS names a stream here
	assert build([line("other")], [unnamed()]) == {}


def test_t2mi_stays_out():
	assert build([line(t2mi_plp_id=0, t2mi_pid=4096)], [unnamed()]) == {}
	assert build([line(is_id=None, pls=(None, None), t2mi_plp_id=0)], [unnamed()]) == {}


def test_the_same_source_counts_once():
	groups = build([line()], [unnamed(), unnamed(freq=12536000)])
	assert groups[("satellite", "5.0W")]["transponders"][0]["services"][0]["confirmations"] == {"kingofsat": 1, "lyngsat": 1}


def test_the_position_follows_the_vote_of_the_lists():
	"""A source that rounds the position differently is aligned (Result.moved), and so are its lines without a stream."""
	cfg = config(reference_positions=[{"Ku": {-50}}])
	normal = Observation("kingofsat", -48, "5W", Transponder(12535000, 0, 35294000, 2, 1, 2))
	assert found(build([line(), normal], [unnamed(position=-48)], cfg)) == [(4, 1551)]


def test_the_namespace_of_the_other_transponders_stays():
	"""A normal transponder with the same IDs keeps the short namespace, also on a higher frequency."""
	plain = [line(s, None, freq=12600000, pls=(None, None), sids=(5,)) for s in ("lyngsat", "kingofsat")]
	before = build(plain, [])[("satellite", "5.0W")]["transponders"]
	after = build(plain + [line()], [unnamed()])[("satellite", "5.0W")]["transponders"]
	assert [tp for tp in after if "is_id" not in tp] == before and len(after) == 2
	assert len({tp["namespace"] for tp in after}) == 2


def test_two_transponders_never_get_one_key():
	"""Three with the same IDs, two of them on one frequency: enigma2 has two namespaces for them, so the stream stays out."""
	plain = [line(s, None, freq=f, pls=(None, None), sids=(5,)) for s in ("other", "third") for f in (12400000, 12536000)]
	data = build(plain + [line()], [unnamed()])[("satellite", "5.0W")]
	assert [(tp["frequency"], tp.get("is_id")) for tp in data["transponders"]] == [(12400000, None), (12536000, None)]


@pytest.mark.parametrize("is_id, pls", [(4, (1, 131070)), (0, (None, None)), (12, (None, None))])
def test_every_format_has_the_stream_and_the_pls(is_id, pls, tmp_path):
	groups = build([line(is_id=is_id, pls=pls)], [unnamed()])
	data = groups[("satellite", "5.0W")]
	code = pls[1] or 0
	assert f",MIS/PLS:{is_id}:{code}:1\n" in lamedb5.dumps(data)
	(_, values), = lamedb5.read(lamedb5.dumps(data)).channels.values()
	assert (values["is_id"], values["pls_mode"], values["pls_code"], values["t2mi_plp_id"]) == (is_id, 1, code, -1)
	text = dvbv5.service_channels(data)
	assert f"\tSTREAM_ID = {is_id}\n" in text and (f"\tPLS_CODE = {code}\n\tPLS_MODE = 1\n" in text) == bool(code)
	conf = vdr.service_channels(data).splitlines()[1:]
	assert conf == [] if code else f"P{is_id}" in conf[0].split(":")[2]  # VDR has no PLS
	services.write_all(groups, str(tmp_path / "services"))
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "checks" / "services.py"), str(tmp_path / "services")], capture_output=True, text=True)
	assert r.returncode == 0, r.stdout


def feeds(tmp_path, streams):
	(tmp_path / "feeds").mkdir(exist_ok=True)
	normal = Observation("kingofsat", -50, "5W", Transponder(12535000, 0, 35294000, 2, 1, 2))
	feed.write(str(tmp_path / "feeds" / "lyngsat.json"), [line()], "lyngsat", "2026-12-28")
	feed.write(str(tmp_path / "feeds" / "kingofsat.json"), [normal] + streams, "kingofsat", "2026-12-28", schema_version=feed.SCHEMA_VERSION)
	return tmp_path / "feeds"


def test_the_command_reads_them_and_the_list_stays_the_same(tmp_path):
	out = []
	for name, streams in (("plain", []), ("streams", [unnamed()])):
		folder = feeds(tmp_path, streams)
		assert main(["combine", "--source", f"observations:lyngsat={folder}/lyngsat.json:1.5", "--source", f"observations:kingofsat={folder}/kingofsat.json:1",
			"--min-sources", "99", "--single-source-weight", "2", "--enough-alone", "lyngsat", "--out", str(tmp_path / f"{name}.xml"),
			"--services", str(tmp_path / name)]) == 0
		out.append((tmp_path / f"{name}.xml").read_text().split("-->", 1)[1])
	assert out[0] == out[1] and not (tmp_path / "plain").exists()
	data = json.loads((tmp_path / "streams" / "satellites" / "5.0w" / "services.json").read_text())
	assert data["transponders"][0]["is_id"] == 4


def test_the_feed_format(tmp_path):
	text = feed.dumps([unnamed()], "kingofsat", "2026-12-28", schema_version=4)
	assert feed.loads(text) == [] and len(feed.loads(text, statuses=(status.STREAM,))) == 1
	def changed(**change):
		data = json.loads(text)
		data["observations"][0].update(change)
		return json.dumps(data)
	with pytest.raises(feed.FeedError):
		feed.loads(text.replace('"schema_version": 4', '"schema_version": 3'))  # a reader of version 3 does not know it
	with pytest.raises(feed.FeedError):
		feed.loads(changed(is_id=4))  # the stream is named: then it is a normal line
	with pytest.raises(feed.FeedError):
		feed.loads(changed(services=[]))


def test_they_are_not_reported_as_left_out(tmp_path):
	assert left_out.collect(str(feeds(tmp_path, [unnamed()]))) == []
