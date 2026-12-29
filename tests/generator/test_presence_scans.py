"""Scans of a program that repeats the values it was asked to tune ("tool": "tvheadend"): they show that a transponder is
there, with its TSID and ONID, and never vote on a value. So a value of our own list that a user put into the program never
comes back as a measurement."""
import json
from datetime import date

import pytest

from dvbgen import networks, services
from dvbgen.__main__ import main, receiver_texts
from dvbgen.combine import Config, combine
from dvbgen.model import CableTransponder, Observation, Service, TerrestrialTransponder, Transponder
from dvbgen.sources import lamedb

ROW = {"type": "s", "pos": 192, "tsid": 1002, "onid": 1, "nid": 1, "freq": 11229000, "pol": 1, "sr": 22000000, "fec": 2, "sys": 1, "mod": 2}
CHANNELS = [Service(sid=1, name="One", provider="P")]


def line(source, presence=False, ids=(1002, 1), found=(), **values):
	tp = dict(frequency=11229000, polarization=1, symbol_rate=22000000, fec_inner=2, system=1, modulation=2)
	tp.update(values)
	return Observation(source=source, position=192, satellite="Astra", transponder=Transponder(**tp), presence=presence,
		tsid=ids[0], onid=ids[1], services=list(found))


def config(lines, trusted=(), **kw):
	receivers = {o.source for o in lines if "/" in o.source}
	weights = {"kingofsat": 1.0, "oe-alliance": 1.5, "lyngsat": 1.5, **dict.fromkeys(receivers, 3.0)}
	return Config(weights=weights, min_sources=99, single_source_weight=2, groups=dict.fromkeys(receivers, "receivers"),
		trusted=set(trusted), **kw)


def one(lines, trusted=()):
	clusters = combine(lines, config(lines, trusted)).clusters
	assert len(clusters) == 1
	return clusters[0]


OTHER = {"frequency": 11229500, "symbol_rate": 21950000, "fec_inner": 3, "system": 0, "modulation": 1}


def test_a_value_of_our_own_list_does_not_come_back_as_a_measurement():
	"""The list had FEC 3 (now corrected to 2 by a source). Trusted and many accounts tuned with it: no weight at all."""
	scans = [line(f"{a}/tvh", True, **OTHER) for a in ("anna", "bob", "carl", "dora")]
	c = one([line("kingofsat")] + scans, trusted=["anna"])
	assert c.included
	for name, value in (("frequency", 11229000), ("symbol_rate", 22000000), ("fec_inner", 2), ("system", 1), ("modulation", 2)):
		assert getattr(c.transponder, name) == value, name
		assert c.provenance[name] == ["kingofsat"], name
	assert c.conflicts == {} and c.proposals == {}
	# the same lines of the plugin are a measurement
	assert one([line("kingofsat")] + [line("anna/box", **OTHER)], trusted=["anna"]).transponder.fec_inner == 3


def test_it_does_not_keep_a_wrong_value_of_the_list_alive_between_sources():
	lines = [line("oe-alliance", fec_inner=3), line("lyngsat"), line("kingofsat")]
	assert one(lines).transponder.fec_inner == 2
	votes = one(lines).conflicts
	assert one(lines + [line("anna/tvh", True, fec_inner=3)], trusted=["anna"]).conflicts == votes


def test_no_scrambling_of_the_list_comes_back():
	c = one([line("kingofsat", is_id=5), line("anna/tvh", True, is_id=5, pls_mode=1, pls_code=7)], trusted=["anna"])
	assert (c.transponder.pls_mode, c.transponder.pls_code) == (None, None)


def test_that_it_is_there_counts():
	alone = [line("kingofsat")]
	assert not one(alone).included
	assert not one(alone + [line("anna/tvh", True)]).included  # one account that is not trusted
	assert one(alone + [line("anna/tvh", True), line("bob/tvh", True)]).included
	assert one(alone + [line("anna/tvh", True)], trusted=["anna"]).included
	assert one(alone + [line("anna/tvh", True), line("bob/box")]).included  # with the plugin of another account


def test_it_adds_nothing_that_no_other_source_has():
	scans = [line(f"{a}/tvh", True) for a in ("anna", "bob", "carl")]
	c = one(scans, trusted=["anna", "bob"])
	assert not c.included and c.reason == "only scans that show that it is there, not its values"
	assert "included" in c.proposals  # in the report, for a maintainer
	# nor does it carry the values of one plugin account into the list
	assert not one([line("dora/box", fec_inner=5)] + scans).included


def test_it_does_not_choose_between_two_lines_by_its_values():
	"""Two carriers of one source near each other: the scan goes with the nearest one, not with the one of its FEC."""
	near, far = line("kingofsat"), line("kingofsat", frequency=11229400, fec_inner=3, system=0, modulation=1)
	scan = line("anna/tvh", True, frequency=11229100, fec_inner=3, system=0, modulation=1)
	clusters = combine([near, far, scan], config([scan], trusted=["anna"])).clusters
	assert [c.transponder.frequency for c in clusters if "anna/tvh" in c.sources] == [11229000]


def test_it_does_not_move_a_position():
	found = [line("kingofsat"), line("anna/tvh", True), line("bob/tvh", True)]
	for o in found[1:]:
		o.position = 193
	result = combine(found, config(found, reference_positions=[{"Ku": {192}}]))
	assert [s.position for s in result.satellites] == [192]


def test_lyngsat_lines_it_does_not_have_are_not_unseen():
	lines = [line("lyngsat", symbol_rate=23000000), line("kingofsat"), line("oe-alliance"), line("anna/tvh", True, frequency=11300000)]
	assert combine(lines, config(lines, trusted=["anna"])).unseen == []


# --- channels: the IDs help, the names and the namespace do not ---

def ids(lines, trusted=()):
	conf = config(lines, trusted)
	return [(e.tsid, e.onid, [s["name"] for s in e.services], e.stored) for e in services.entries(combine(lines, conf), conf)]


def test_the_ids_help_one_of_the_ids_the_sources_give():
	lines = [line(s, ids=(7, 1), found=CHANNELS) for s in ("oe-alliance", "kingofsat", "third")]
	lines += [line(s, found=CHANNELS) for s in ("lyngsat", "fourth")]
	assert [e[:3] for e in ids(lines)] == [(7, 1, ["One"])]
	assert [e[:3] for e in ids(lines + [line("anna/tvh", True)], ["anna"])] == [(1002, 1, ["One"])]
	# IDs only the scan gives do not take the channels away
	assert ids(lines + [line("anna/tvh", True, ids=(9, 9))], ["anna"]) == ids(lines)


def test_its_channels_do_not_count_yet():
	scan = line("anna/tvh", True, found=[Service(sid=1, name="Other", provider="X", lcn=5), Service(sid=2, name="Two")])
	scan.namespace = 0x00C00000
	lines = [line("oe-alliance", found=CHANNELS), line("kingofsat", found=CHANNELS)]
	assert ids(lines + [scan], ["anna"]) == ids(lines) == [(1002, 1, ["One"], [])]
	assert ids([line("kingofsat"), line("oe-alliance"), scan], ["anna"]) == []


def test_it_gives_no_voice_to_one_unknown_account():
	"""The plugin scan of one account that is not trusted stays without a say on IDs and channels next to such a scan."""
	lines = [line("oe-alliance"), line("kingofsat"), line("bob/box", ids=(7, 1), found=CHANNELS)]
	assert ids(lines + [line("anna/tvh", True)]) == ids(lines) == []


# --- cable and terrestrial ---

def network_line(source, tp, delivery, presence=False, unstated=()):
	return Observation(source=source, position=0, satellite="Net", transponder=tp, delivery=delivery, network="NL-net",
		presence=presence, unstated=unstated)


def test_cable_and_terrestrial_values_do_not_vote():
	conf = Config(weights={"open": 1.0, "anna/tvh": 3.0}, groups={"anna/tvh": "receivers"}, trusted={"anna"})
	cable = networks.combine([network_line("open", CableTransponder(330000, 6900000, 5), "cable"),
		network_line("anna/tvh", CableTransponder(330500, 6875000, 3, 2), "cable", True)], "cable", conf)
	assert cable.networks[0].transponders == [CableTransponder(330000, 6900000, 5)]
	assert cable.clusters[0].reason == "2 sources"
	tv = networks.combine([network_line("open", TerrestrialTransponder(474000000, system=1, plp_id=1), "terrestrial"),
		network_line("anna/tvh", TerrestrialTransponder(474000000, 0, 4, system=0), "terrestrial", True, ("plp_id",))], "terrestrial", conf)
	assert tv.networks[0].transponders == [TerrestrialTransponder(474000000, system=1, plp_id=1)]
	assert len(tv.clusters) == 1


def test_a_frequency_only_such_scans_have_makes_no_network():
	conf = Config(weights={"anna/tvh": 3.0, "bob/tvh": 3.0}, groups={"anna/tvh": "receivers", "bob/tvh": "receivers"}, trusted={"anna", "bob"})
	found = [network_line(s, CableTransponder(330000, 6900000, 5), "cable", True) for s in ("anna/tvh", "bob/tvh")]
	assert networks.combine(found, "cable", conf).networks == []


# --- from the files of a pull request ---

def upload(folder, account, tool, fec=3, **more):
	where = folder / account
	where.mkdir(exist_ok=True)
	(where / "tvh.lamedb5").write_text("eDVB services /5/\n"
		f"t:00c02bdd:03ea:0001,s:11229000:22000000:1:{fec}:192:2:0:1:1:0:2\nt:eeee01da:0001:0001,t:474000000:3:5:5:3:2:4:4:2:0:1:0\n")
	(where / "tvh.json").write_text(json.dumps({"scanned": date.today().isoformat(), "tool": tool, "region": "NL",
		"opt_in": ["terrestrial"], "terrestrial": {"country": "NL", "region": "Net"}, **more}))
	return f"lamedb:{account}/tvh={where / 'tvh'}.lamedb5:3"


def test_the_description_decides(tmp_path):
	for tool, presence in (("tvheadend", True), ("plugin", False), ("cron", False), (["tvheadend"], False), (None, False)):
		path = upload(tmp_path, "anna", tool).split("=", 1)[1].rsplit(":", 1)[0]
		found = lamedb.observations(path, "anna/tvh")
		assert [o.presence for o in found] == [presence] * 2, tool
		assert found[1].unstated == (("plp_id",) if presence else ())


@pytest.mark.parametrize("tool,fec,found", [("tvheadend", 2, 0), ("plugin", 3, 2)])
def test_the_command_line(tmp_path, tool, fec, found):
	"""A list that has the transponder with FEC 2, and two accounts with FEC 3."""
	(tmp_path / "open.xml").write_text('<satellites><sat name="Astra" flags="1" position="192"><transponder frequency="11229000" '
		'symbol_rate="22000000" polarization="1" fec_inner="2" system="1" modulation="2"/></sat></satellites>')
	sources = [upload(tmp_path, a, tool, si=[ROW], tuner="AVL6222") for a in ("anna", "bob")]
	assert len(receiver_texts(sources, None)) == found // 2
	args = ["combine", "--source", f"open={tmp_path / 'open.xml'}:1", "--out", str(tmp_path / "s.xml"), "--report", str(tmp_path / "r.md"),
		"--single-source-weight", "2", "--min-sources", "99"]
	for s in sources:
		args += ["--source", s]
	assert main(args) == 0
	assert f'fec_inner="{fec}"' in (tmp_path / "s.xml").read_text()
