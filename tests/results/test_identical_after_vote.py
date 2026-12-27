"""Two groups of lines that the vote turns into the same transponder are one line in the output (satellites.xml,
cables.xml and terrestrial.xml), with the sources of both. The matching joins every line of a source to a different
group, so a source with two lines near one frequency (an old and a new line, or one line twice with another rounding)
starts a second group; when the vote gives that group the same values as the first, the output had the line twice."""
from dvbgen import networks, provenance
from dvbgen.combine import Config, combine
from dvbgen.model import CABLE, TERRESTRIAL, CableTransponder, Observation, TerrestrialTransponder, Transponder
from test_satellite_pages import pages_of

LISTS = {"list-a": 1.5, "list-b": 1.0, "lyngsat": 1.5, "kingofsat": 1.0, "settings-openpli-community": 1.5}
OLD = dict(freq=11595000, sr=30000000, fec=4, system=0, modulation=1)  # what the lists still have
NEW = dict(freq=11597000, sr=23000000, fec=2, system=1, modulation=2)  # what the satellite sends now


def sat(source, freq, sr, fec, system, modulation, pol=1, position=100, index=0):
	return Observation(source, position, "10.0E Test", Transponder(frequency=freq, polarization=pol, symbol_rate=sr,
		fec_inner=fec, system=system, modulation=modulation), index=index)


def config(receivers=(), trusted=()):
	return Config(weights=dict(LISTS, **{r: 3.0 for r in receivers}), groups={r: "receivers" for r in receivers},
		trusted=set(trusted), min_sources=99, single_source_weight=2)


def lines(result, position=100):
	return [(t.frequency, t.symbol_rate, t.polarization, t.fec_inner, t.system, t.modulation)
		for s in result.satellites if s.position == position for t in s.transponders]


def replaced_line():
	"""The lists give the old and the new line, the other sources and a trusted receiver only the new one."""
	o = []
	for i, source in enumerate(("list-a", "list-b", "lyngsat")):
		o += [sat(source, **OLD, index=2 * i), sat(source, **NEW, index=2 * i + 1)]
	o += [sat(s, **NEW, index=10) for s in ("kingofsat", "settings-openpli-community", "anna/box")]
	return o


def test_a_replaced_line_that_the_vote_makes_equal_to_the_new_one_is_one_line():
	r = combine(replaced_line(), config(["anna/box"], trusted={"anna"}))
	assert lines(r) == [(11597000, 23000000, 1, 2, 1, 2)]
	included = [c for c in r.clusters if c.included]
	assert len(included) == 1
	c = included[0]
	assert c.sources == ["anna/box", "kingofsat", "list-a", "list-b", "lyngsat", "settings-openpli-community"]
	# The sources of both groups gave the chosen value: the provenance has them all.
	assert c.provenance["symbol_rate"] == ["anna/box", "kingofsat", "list-a", "list-b", "lyngsat", "settings-openpli-community"]
	entry = next(e for e in provenance.satellites(r) if e["position"] == 100)
	assert entry["sources"] == c.sources
	assert sum(1 for e in provenance.satellites(r) if e["position"] == 100) == 1


def test_one_source_with_the_same_line_twice_in_another_rounding_gives_one_line():
	o = [sat("settings-openpli-community", 11565000, 29900000, 3, 1, 2, pol=0, index=1),
		sat("settings-openpli-community", 11566000, 29900000, 3, 1, 2, pol=0, index=2),
		sat("anna/box", 11565000, 29900000, 3, 1, 2, pol=0), sat("lyngsat", 11566000, 29900000, 3, 1, 2, pol=0),
		sat("list-a", 11566000, 29900000, 3, 1, 2, pol=0), sat("list-b", 11566000, 29900000, 3, 1, 2, pol=0)]
	r = combine(o, config(["anna/box"], trusted={"anna"}))
	assert len(lines(r)) == 1


def test_lines_that_stay_different_after_the_vote_both_stay():
	"""Not a duplicate: two transponders on one frequency that several sources each give (the lists' old and new line
	without other sources) keep their own line."""
	o = []
	for i, source in enumerate(("list-a", "list-b", "lyngsat")):
		o += [sat(source, **OLD, index=2 * i), sat(source, **NEW, index=2 * i + 1)]
	r = combine(o, config())
	assert lines(r) == [(11595000, 30000000, 1, 4, 0, 1), (11597000, 23000000, 1, 2, 1, 2)]


def cab(source, mhz, modulation, index=0):
	return Observation(source, 0, "Test cable", CableTransponder(int(mhz * 1000), 6900000, modulation=modulation),
		index=index, delivery=CABLE, network="XX-test")


def test_cable_line_of_two_groups_with_the_same_vote_is_one_line():
	"""dtv-scan-tables gives 586 MHz with QAM64 and with QAM256; oe-alliance only QAM256."""
	o = [cab("oe-alliance", 586, 5), cab("dtv-scan-tables", 586, 3, index=1), cab("dtv-scan-tables", 586, 5, index=2)]
	r = networks.combine(o, CABLE, Config(weights={"oe-alliance": 1.5}))
	(net,) = r.networks
	assert [(t.frequency, t.modulation) for t in net.transponders] == [(586000, 5)]
	(c,) = [c for c in r.clusters if c.included]
	assert c.provenance["modulation"] == ["dtv-scan-tables", "oe-alliance"]


def test_terrestrial_line_of_two_groups_with_the_same_vote_is_one_line():
	def ter(source, bandwidth, index=0):
		return Observation(source, 0, "Test region", TerrestrialTransponder(474000000, bandwidth=bandwidth), index=index,
			delivery=TERRESTRIAL, network="XX-test")
	o = [ter("oe-alliance", 1), ter("dtv-scan-tables", 0, index=1), ter("dtv-scan-tables", 1, index=2)]
	r = networks.combine(o, TERRESTRIAL, Config(weights={"oe-alliance": 1.5}))
	(net,) = r.networks
	assert [(t.centre_frequency, t.bandwidth) for t in net.transponders] == [(474000000, 1)]


# --- report: lines of LyngSat that no receiver sees (information only) ---

def test_a_replaced_line_no_receiver_sees_is_listed_as_a_candidate_to_check(tmp_path):
	o = replaced_line() + [sat("bob/box", **NEW, index=11)]
	r = combine(o, config(["anna/box", "bob/box"], trusted={"anna"}))
	assert lines(r) == [(11597000, 23000000, 1, 2, 1, 2)]  # the output does not change
	(u,) = r.unseen
	assert (u.position, u.line.frequency, u.line.symbol_rate, u.output.symbol_rate) == (100, 11595000, 30000000, 23000000)
	assert u.sources == ["lyngsat"]
	assert (u.trusted, u.others) == (["anna/box"], 1)
	(row,) = pages_of(r, tmp_path)["10.0e"]["check"]
	assert row == ["10.0E Ku (100)", "11597 V 23000 DVB-S2 8PSK 2/3", "no receiver sees the line LyngSat has here",
		"lyngsat: 11595 V 30000 DVB-S QPSK 5/6; 2 receiver scans of this position"]


def test_no_candidate_without_a_receiver_on_the_position_or_when_a_receiver_sees_the_line():
	o = replaced_line()
	for x in o:
		if x.source == "anna/box":
			x.position = 130  # the receiver scanned another position
	r = combine(o, config(["anna/box"], trusted={"anna"}))
	assert r.unseen == []
	o = replaced_line() + [sat("anna/box2", **OLD, index=12)]  # a receiver of the account still locks the old line
	r = combine(o, config(["anna/box", "anna/box2"], trusted={"anna"}))
	assert [u for u in r.unseen if u.line.frequency == 11595000] == []


def test_no_such_row_without_receiver_scans(tmp_path):
	o = [x for x in replaced_line() if x.source != "anna/box"]
	r = combine(o, config())
	assert r.unseen is None
	assert "check" not in pages_of(r, tmp_path)["10.0e"]
