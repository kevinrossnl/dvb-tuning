"""Equivalent PLS values are one value: enigma2 reads a root code as the gold code root2gold(code) and the
default is gold code 0, so "gold 0", "root 1" and no PLS at all are the same signal, in every source. Without one
normalisation the same transponder gets two values: a false conflict, and the votes are split."""
import json

from dvbgen import __main__ as cli
from dvbgen import feed
from dvbgen.combine import Config, combine
from dvbgen.formats.enigma2 import root2gold
from dvbgen.model import Observation, Transponder, normalize_pls
from dvbgen.sources import lamedb, satxml_source

S2 = "11229000:22000000:1:2:192:2:0:1:2:0:2"
XML = ('<?xml version="1.0" encoding="UTF-8"?>\n<satellites>\n\t<sat name="19.2E" flags="1" position="192">\n'
	'\t\t<transponder frequency="11229000" symbol_rate="22000000" polarization="1" fec_inner="2" system="1" modulation="2"{} />\n'
	"\t</sat>\n</satellites>\n")


def lamedb_tp(is_id, code, mode):
	return lamedb.transponder(f"{S2}:{is_id}:{code}:{mode}")[1]


def xml_tp(tmp_path, attrs, name="x"):
	path = tmp_path / f"{name}.xml"
	path.write_text(XML.format(attrs))
	return satxml_source.observations(str(path), name)[0].transponder


def feed_tp(**pls):
	record = {"position": 192, "satellite": "19.2E", "frequency": 11229000, "polarization": "V", "symbol_rate": 22000000,
		"fec": "2/3", "system": "DVB-S2", "modulation": "8PSK", "is_id": 5, **pls}
	text = json.dumps({"format": feed.FORMAT, "version": feed.VERSION, "source": "f", "generated": "2026-12-14",
		"observations": [record]})
	return feed.loads(text)[0].transponder


def test_gold_zero_and_root_one_are_the_same_in_lamedb():
	assert lamedb_tp(5, 0, 1) == lamedb_tp(5, 1, 0)
	assert (lamedb_tp(5, 0, 1).pls_mode, lamedb_tp(5, 0, 1).pls_code) == (None, None)


def test_a_root_code_becomes_its_gold_code_in_lamedb():
	tp = lamedb_tp(5, 8, 0)
	assert (tp.pls_mode, tp.pls_code) == (1, root2gold(8))
	assert lamedb_tp(5, 8, 0) == lamedb_tp(5, root2gold(8), 1)


def test_the_three_ways_to_write_the_default_give_the_same_transponder(tmp_path):
	plain = xml_tp(tmp_path, ' is_id="5"', "plain")
	assert xml_tp(tmp_path, ' is_id="5" pls_mode="1" pls_code="0"', "gold") == plain
	assert xml_tp(tmp_path, ' is_id="5" pls_mode="0" pls_code="1"', "root") == plain
	assert lamedb_tp(5, 0, 1) == lamedb_tp(5, 1, 0) == plain
	assert feed_tp(pls_mode=1, pls_code=0) == feed_tp(pls_mode=0, pls_code=1) == feed_tp() == plain


def test_root_and_gold_of_a_real_code_agree_across_sources(tmp_path):
	gold = root2gold(16416)
	a = xml_tp(tmp_path, ' is_id="5" pls_mode="0" pls_code="16416"', "a")
	b = xml_tp(tmp_path, f' is_id="5" pls_mode="1" pls_code="{gold}"', "b")
	assert a == b == lamedb_tp(5, 16416, 0) == feed_tp(pls_mode=1, pls_code=gold)
	assert (a.pls_mode, a.pls_code) == (1, gold)


def test_no_conflict_between_sources_that_write_the_default_differently(tmp_path):
	found = []
	for name, attrs in (("oe", ' is_id="5"'), ("pli", ' is_id="5" pls_mode="1" pls_code="0"'), ("other", ' is_id="5" pls_mode="0" pls_code="1"')):
		path = tmp_path / f"{name}.xml"
		path.write_text(XML.format(attrs))
		found += satxml_source.observations(str(path), name)
	result = combine(found, Config(weights={"oe": 1.5, "pli": 1, "other": 1}))
	assert len(result.clusters) == 1 and not result.clusters[0].conflicts


def test_every_loader_of_the_command_line_is_normalised(tmp_path):
	"""A source type another package registers (dvbgen.__main__.register) gets the same normalisation."""
	def loader(path, name):
		return [Observation(source=name, position=192, satellite="19.2E", transponder=Transponder(11229000, 1, 22000000,
			fec_inner=2, system=1, modulation=2, is_id=5, pls_mode=0, pls_code=1))]
	cli.register("test-root", loader)
	try:
		tp = cli.load("test-root", "unused", "x")[0].transponder
	finally:
		del cli.LOADERS["test-root"]
	assert (tp.pls_mode, tp.pls_code) == (None, None)


def test_normalize_pls_follows_enigma2():
	def n(mode, code):
		tp = normalize_pls(Transponder(11229000, 1, 22000000, system=1, is_id=5, pls_mode=mode, pls_code=code))
		return tp.pls_mode, tp.pls_code
	assert n(None, None) == (None, None)
	assert n(1, 0) == n(0, 1) == n(None, 0) == n(1, None) == (None, None)  # enigma2: mode Gold and code 0 by default
	assert n(1, 8) == (1, 8) and n(None, 8) == (1, 8)
	assert n(0, 8) == (1, root2gold(8))
	assert n(2, 5) == (2, 5)  # combo code: kept as given


def feed_obs(source, records):
	base = {"position": 192, "satellite": "19.2E", "polarization": "V", "symbol_rate": 22000000, "fec": "2/3",
		"system": "DVB-S2", "modulation": "8PSK"}
	text = json.dumps({"format": feed.FORMAT, "version": feed.VERSION, "source": source, "generated": "2026-12-21",
		"observations": [dict(base, **r) for r in records]})
	return feed.loads(text)


def test_a_feed_that_gives_pls_on_no_line_does_not_vote_about_pls(tmp_path):
	"""A feed without pls_mode/pls_code on any line (such as one read from pages that never show the PLS) does not know
	the PLS: after normalize_pls its empty field would be the vote "gold 0" on every line and outvote a source that
	does give the code. It still votes about every other field and confirms the transponder."""
	path = tmp_path / "list.xml"
	path.write_text(XML.format(""))
	found = satxml_source.observations(str(path), "list")  # no PLS, weight 1
	found += feed_obs("lyngsat", [{"frequency": 11229000, "pls_mode": 1, "pls_code": 174526}, {"frequency": 11300000}])
	blind = feed_obs("kingofsat", [{"frequency": 11229000}, {"frequency": 11300000}])
	assert not any(o.pls_known for o in blind)
	assert all(o.pls_known for o in found)  # a feed with PLS on one line knows it on its other lines too
	config = Config(weights={"list": 1, "lyngsat": 1.5, "kingofsat": 1})
	c = next(c for c in combine(found + blind, config).clusters if c.transponder.frequency == 11229000)
	assert (c.transponder.pls_mode, c.transponder.pls_code) == (1, 174526)
	assert "kingofsat" not in c.provenance["pls_code"] and "kingofsat" in c.provenance["symbol_rate"]
	assert "kingofsat" in [o.source for o in c.observations]
	# alone (or with other feeds that do not know it either) the line keeps no PLS
	only = combine(feed_obs("kingofsat", [{"frequency": 11229000}]), Config(weights={"kingofsat": 1})).clusters[0]
	assert (only.transponder.pls_mode, only.transponder.pls_code) == (None, None)
	# an explicit gold 0 on a line is knowing the PLS
	assert feed_obs("f", [{"frequency": 11229000, "pls_mode": 1, "pls_code": 0}])[0].pls_known
