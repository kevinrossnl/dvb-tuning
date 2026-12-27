"""An exact tie in the vote of a field: the value of LyngSat wins (Config.tie_break, the command line default
--tie-break lyngsat), as most transponders have their values from it. An explicit tie-break on the
source, not a higher weight: inclusion, and every vote that is not an exact tie, stay as they were."""
from dvbgen import provenance
from dvbgen.__main__ import main
from dvbgen.combine import Config, combine
from dvbgen.corrections import SOURCE as CORRECTIONS, WEIGHT as CORRECTIONS_WEIGHT
from dvbgen.model import PLS_GOLD, Observation, Transponder, normalize_pls
from test_satellite_pages import pages_of

WEIGHTS = {"list-a": 1.5, "list-b": 1.0, "lyngsat": 1.5, "kingofsat": 1.0, "channels": 1.5, "dtv": 0.5}
JOINT = {"list-a": "copies", "list-b": "copies"}


def obs(source, fec=3, t2mi_pid=None, position=192, freq=11700000):
	return Observation(source, position, "Astra", Transponder(frequency=freq, polarization=0, symbol_rate=27500000,
		fec_inner=fec, system=1, modulation=2, t2mi_pid=t2mi_pid))


def config(tie_break=("lyngsat",), **kw):
	weights = dict(WEIGHTS)
	weights.update(kw.pop("weights", {}))
	return Config(weights=weights, min_sources=2, single_source_weight=99, joint=kw.pop("joint", dict(JOINT)), tie_break=tie_break, **kw)


def only(result):
	assert len(result.clusters) == 1
	return result.clusters[0]


def test_lyngsat_wins_a_tie_with_the_joint_vote_of_two_copies():
	# 1.5 against 1.5; as text "2" < "9", so before the joint vote won
	o = [obs("list-a", fec=2), obs("list-b", fec=2), obs("lyngsat", fec=9)]
	assert only(combine(o, config(tie_break=()))).transponder.fec_inner == 2
	c = only(combine(o, config()))
	assert c.transponder.fec_inner == 9 and c.provenance["fec_inner"] == ["lyngsat"]
	assert c.tie_breaks == {"fec_inner": "lyngsat"}
	assert [v.value for v in c.conflicts["fec_inner"]] == [9, 2]


def test_lyngsat_wins_a_tie_with_another_source_per_field():
	o = [obs("channels", fec=2, t2mi_pid=4096), obs("lyngsat", fec=9, t2mi_pid=4097), obs("kingofsat", fec=5, t2mi_pid=4097)]
	c = only(combine(o, config()))
	# fec: lyngsat 1.5, channels 1.5, kingofsat 1 -> tie of lyngsat and channels; t2mi_pid: 4097 with 2.5, no tie
	assert c.transponder.fec_inner == 9 and c.transponder.t2mi_pid == 4097
	assert c.tie_breaks == {"fec_inner": "lyngsat"}
	o = [obs("channels", fec=2, t2mi_pid=4096), obs("lyngsat", fec=2, t2mi_pid=8191)]
	c = only(combine(o, config()))
	assert c.transponder.fec_inner == 2 and c.transponder.t2mi_pid == 8191
	assert c.tie_breaks == {"t2mi_pid": "lyngsat"}


def test_sums_decide_first_and_an_exact_tie_of_sums_goes_to_lyngsat():
	# 9: lyngsat 1.5 + kingofsat 1 = 2.5; 2: channels 1.5 + the joint vote 1.5 = 3 -> no tie, 2 wins
	o = [obs("lyngsat", fec=9), obs("kingofsat", fec=9), obs("channels", fec=2), obs("list-a", fec=2)]
	c = only(combine(o, config()))
	assert c.transponder.fec_inner == 2 and c.tie_breaks == {}
	# channels 1 instead: 2.5 against 2.5 -> LyngSat's value
	c = only(combine(o, config(weights={"channels": 1.0})))
	assert c.transponder.fec_inner == 9 and c.tie_breaks == {"fec_inner": "lyngsat"}


def test_a_tie_without_lyngsat_keeps_the_old_rule():
	o = [obs("channels", fec=3), obs("kingofsat", fec=2), obs("dtv", fec=2)]  # 1.5 against 1.5
	# a three-way tie with LyngSat in it: LyngSat
	assert only(combine(o + [obs("lyngsat", fec=9)], config())).transponder.fec_inner == 9
	# LyngSat lighter than the tie: the old rule (the value as text) decides, no tie-break noted
	c = only(combine(o + [obs("lyngsat", fec=7)], config(weights={"lyngsat": 1.0})))
	assert c.transponder.fec_inner == 2 and c.tie_breaks == {}
	# no LyngSat at all
	c = only(combine(o, config()))
	assert c.transponder.fec_inner == 2 and c.tie_breaks == {}


def test_lyngsat_with_weight_0_or_missing_changes_nothing():
	o = [obs("list-a", fec=2), obs("kingofsat", fec=9), obs("dtv", fec=9), obs("lyngsat", fec=9)]
	c = only(combine(o, config(weights={"lyngsat": 0.0})))
	assert c.transponder.fec_inner == 2 and c.tie_breaks == {}
	c = only(combine([obs("list-a", fec=2), obs("kingofsat", fec=9), obs("dtv", fec=9)], config()))
	assert c.transponder.fec_inner == 2 and c.tie_breaks == {}


def test_receivers_and_corrections_stay_above_lyngsat():
	# the receiver group (3) against lyngsat + the joint vote (1.5 + 1.5): an exact tie, but receivers are not overruled
	o = [obs("tester2/box1", fec=4), obs("lyngsat", fec=9), obs("list-a", fec=9)]
	c = only(combine(o, config(groups={"tester2/box1": "receivers"}, trusted={"tester2"}, weights={"tester2/box1": 3.0})))
	assert c.transponder.fec_inner == 4 and c.tie_breaks == {}
	o = [obs(CORRECTIONS, fec=4), obs("lyngsat", fec=9), obs("list-a", fec=9)]
	c = only(combine(o, config(weights={CORRECTIONS: CORRECTIONS_WEIGHT}, kinds={CORRECTIONS: "corrections"})))
	assert c.transponder.fec_inner == 4 and c.tie_breaks == {}
	# even when a correction would weigh exactly as much as LyngSat's side
	c = only(combine(o, config(weights={CORRECTIONS: 3.0}, kinds={CORRECTIONS: "corrections"})))
	assert c.transponder.fec_inner == 4 and c.tie_breaks == {}


def test_inclusion_does_not_change():
	c = only(combine([obs("lyngsat")], config()))
	assert not c.included


def test_provenance_and_report_name_the_tie_break(tmp_path):
	result = combine([obs("list-a", fec=2), obs("list-b", fec=2), obs("lyngsat", fec=9)], config())
	entry, = provenance.satellites(result)
	assert entry["tie_break"] == {"fec_inner": "lyngsat"}
	(row,) = pages_of(result, tmp_path)["19.2e"]["disagree"]
	assert "tie: lyngsat decides" in row[3]
	result = combine([obs("list-a", fec=2), obs("lyngsat", fec=2)], config())
	assert "tie_break" not in provenance.satellites(result)[0]


def test_command_line_default_is_lyngsat(tmp_path):
	def xml(fec):
		return ('<?xml version="1.0" encoding="UTF-8"?>\n<satellites>\n\t<sat name="19.2E Astra" flags="1" position="192">\n'
			f'\t\t<transponder frequency="11700000" symbol_rate="27500000" polarization="0" fec_inner="{fec}" system="1" modulation="2" />\n'
			'\t</sat>\n</satellites>\n')
	(tmp_path / "a.xml").write_text(xml(2))
	(tmp_path / "l.xml").write_text(xml(9))
	out = tmp_path / "out.xml"
	args = ["combine", "--source", f"settings-openpli-community={tmp_path / 'a.xml'}:1.5", "--source", f"lyngsat={tmp_path / 'l.xml'}:1.5",
		"--out", str(out), "--report", str(tmp_path / "r.md")]
	main(args)
	assert 'fec_inner="9"' in out.read_text()
	main(args + ["--tie-break", ""])
	assert 'fec_inner="2"' in out.read_text()


def test_a_value_that_lyngsat_does_not_give_wins_no_tie():
	"""LyngSat without a T2MI PID against the joint vote with PID 64 (40.5W 4019 R in December 2026): an empty field is
	no value; the old rule keeps 64 (a T2MI stream cannot be decoded without its PID)."""
	o = [obs("list-a", t2mi_pid=64), obs("list-b", t2mi_pid=64), obs("lyngsat", t2mi_pid=None)]
	c = only(combine(o, config()))
	assert c.transponder.t2mi_pid == 64 and c.tie_breaks == {}


def pls_obs(source, pls_code=None):
	"""A multistream line as the sources give it after model.normalize_pls: gold 0 (the default) is no PLS at all."""
	return Observation(source, 90, "Eutelsat 9B", normalize_pls(Transponder(frequency=12341000, polarization=1,
		symbol_rate=31400000, fec_inner=2, system=1, modulation=4, is_id=33, pls_mode=PLS_GOLD, pls_code=pls_code or 0)))


def test_no_pls_of_lyngsat_is_a_value_and_wins_a_tie():
	"""No PLS is not an empty field: model.normalize_pls writes gold code 0 (and root code 1), the default, as no PLS, so
	it is a value like any other. LyngSat and the joint vote of two copies give gold 0 for 9.0E 12341 V MIS
	33, a channel list gold 262140 (the code of the multistreams next to it): 1.5 against 1.5, LyngSat's value wins.
	Before, the tie-break skipped LyngSat's "empty" value and the value as text decided ("262140" < "None")."""
	o = [pls_obs("list-a"), pls_obs("list-b"), pls_obs("lyngsat"), pls_obs("channels", 262140)]
	c = only(combine(o, config(joint={n: "family" for n in ("list-a", "list-b", "lyngsat")})))
	assert (c.transponder.pls_mode, c.transponder.pls_code) == (None, None)
	assert c.tie_breaks == {"pls_mode": "lyngsat", "pls_code": "lyngsat"}
	# between separate sources the same
	c = only(combine([pls_obs("lyngsat"), pls_obs("channels", 262140)], config()))
	assert (c.transponder.pls_mode, c.transponder.pls_code) == (None, None)
	assert c.tie_breaks == {"pls_mode": "lyngsat", "pls_code": "lyngsat"}
	# and the other way round, as before: LyngSat's code wins against a list without PLS
	c = only(combine([pls_obs("lyngsat", 262140), pls_obs("channels")], config()))
	assert (c.transponder.pls_mode, c.transponder.pls_code) == (PLS_GOLD, 262140)
