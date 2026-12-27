"""oe-alliance and OpenPLi as one vote ("joint sources"): the members of a joint source vote together, as
one source with the weight of its heaviest member; for satellite and for cable/terrestrial."""
import pytest

from dvbgen import networks
from dvbgen.__main__ import main, parse_joint
from dvbgen.combine import Config, combine
from dvbgen.model import TERRESTRIAL, Observation, TerrestrialTransponder, Transponder

WEIGHTS = {"oe-alliance": 1.5, "openpli": 1.0, "lyngsat": 1.5, "kingofsat": 1.0}
JOINT = {"oe-alliance": "oe-alliance+openpli", "openpli": "oe-alliance+openpli"}


def obs(source, freq=11700000, sr=27500000, fec=3, position=192):
	return Observation(source, position, "Astra", Transponder(frequency=freq, polarization=0, symbol_rate=sr, fec_inner=fec,
		system=1, modulation=2))


def config(joint=JOINT, **kw):
	return Config(weights=dict(WEIGHTS), min_sources=99, single_source_weight=2, joint=dict(joint or {}), **kw)


def only(result):
	assert len(result.clusters) == 1
	return result.clusters[0]


def test_both_lists_alone_are_one_source_of_weight_1_5():
	o = [obs("oe-alliance"), obs("openpli")]
	assert only(combine(o, config(joint={}))).included  # two sources: 1.5 + 1 = 2.5
	c = only(combine(o, config()))
	assert not c.included and c.reason == "only oe-alliance+openpli"


def test_the_joint_vote_plus_another_source_goes_in():
	c = only(combine([obs("oe-alliance"), obs("openpli"), obs("kingofsat")], config()))
	assert c.included and c.reason == "2 sources, weight 2.5"
	c = only(combine([obs("openpli"), obs("kingofsat")], config()))  # OpenPLi alone also votes with the joint weight
	assert c.included and c.reason == "2 sources, weight 2.5"


def test_when_the_lists_disagree_the_heavier_member_gives_the_joint_value():
	"""oe-alliance says FEC 3/4, OpenPLi 5/6, KingOfSat 5/6: before, 3/4 (1.5) lost to 5/6 (1 + 1 = 2); as one vote the
	two lists give 3/4 with weight 1.5 against KingOfSat's 1."""
	o = [obs("oe-alliance", fec=3), obs("openpli", fec=4), obs("kingofsat", fec=4)]
	assert only(combine(o, config(joint={}))).transponder.fec_inner == 4
	c = only(combine(o, config()))
	assert c.transponder.fec_inner == 3 and c.provenance["fec_inner"] == ["oe-alliance"]
	votes = c.conflicts["fec_inner"]
	assert [(v.value, v.weight) for v in votes] == [(3, 1.5), (4, 1.0)]
	assert sorted(votes[1].sources) == ["kingofsat", "openpli"]  # OpenPLi is still named, without weight


def test_agreeing_members_are_both_in_the_provenance():
	c = only(combine([obs("oe-alliance"), obs("openpli"), obs("lyngsat")], config()))
	assert c.provenance["fec_inner"] == ["lyngsat", "oe-alliance", "openpli"] and not c.conflicts
	assert c.reason == "2 sources, weight 3"


def test_members_are_no_accounts_and_make_no_proposals():
	"""A joint source is no receiver group: its members are no accounts and never make proposals."""
	c = only(combine([obs("oe-alliance", fec=3), obs("openpli", fec=4)], config()))
	assert c.proposals == {} and c.transponder.fec_inner == 3


def test_joint_cable_terrestrial_networks():
	def ter(source, mhz, **kw):
		return Observation(source, 0, "Region", TerrestrialTransponder(int(mhz * 1000000), **kw), delivery=TERRESTRIAL,
			network="GB-a")
	o = [ter("oe-alliance", 474, system=-1), ter("openpli", 474, system=0), ter("dtv-scan-tables", 474, system=0)]
	plain = networks.combine(o, TERRESTRIAL, Config(weights={"oe-alliance": 1.5, "openpli": 1.0}))
	assert plain.networks[0].transponders[0].system == 0  # 1 + 1 against 1.5
	r = networks.combine(o, TERRESTRIAL, Config(weights={"oe-alliance": 1.5, "openpli": 1.0}, joint=dict(JOINT)))
	assert r.networks[0].transponders[0].system == -1  # the lists as one vote (1.5) against dtv-scan-tables (1)


def test_parse_joint():
	assert parse_joint(["oe-alliance+openpli=oe-alliance,openpli"], {"oe-alliance": 1, "openpli": 1}) == JOINT
	assert parse_joint(["j=oe-alliance,absent"], {"oe-alliance": 1}) == {"oe-alliance": "j"}  # absent members: ignored
	for bad in ("j", "j=", "=a,b", "j=a"):
		with pytest.raises(ValueError):
			parse_joint([bad], {"a": 1, "b": 1})


def test_command_line_joint(tmp_path):
	xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<satellites>\n\t<sat name="19.2E Astra" flags="1" position="192">\n'
		'\t\t<transponder frequency="11700000" symbol_rate="27500000" polarization="0" fec_inner="3" system="1" modulation="2" />\n'
		'\t</sat>\n</satellites>\n')
	(tmp_path / "a.xml").write_text(xml)
	(tmp_path / "b.xml").write_text(xml)
	out = tmp_path / "out.xml"
	args = ["combine", "--source", f"oe-alliance={tmp_path / 'a.xml'}:1.5", "--source", f"openpli={tmp_path / 'b.xml'}:1",
		"--min-sources", "99", "--single-source-weight", "2", "--out", str(out), "--report", str(tmp_path / "r.md")]
	main(args)
	assert 'frequency="11700000"' in out.read_text()
	main(args + ["--joint", "oe-alliance+openpli=oe-alliance,openpli"])
	assert 'frequency="11700000"' not in out.read_text()
