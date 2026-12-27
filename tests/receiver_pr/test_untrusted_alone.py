"""One receiver account that is not trusted (curated/trusted-receivers.json) changes nothing in the output,
not through the vote, not through the grouping of lines into transponders (clustering), not through the order of the
accounts in the receiver group and not through the position of a new satellite: what it reports is only a proposal."""
import json
import random
from datetime import date

from dvbgen import gate, networks, services
from dvbgen.formats import networkxml, satxml
from dvbgen.combine import Config, combine
from dvbgen.model import CABLE, CableTransponder, Observation, Service, Transponder

LISTS = {"list-a": 1.5, "list-b": 1.0, "lyngsat": 1.5, "kingofsat": 1.0}
CREATED = date(2026, 12, 18)


def obs(source, freq, sr=27500000, fec=3, pol=0, position=192, system=1, **kw):
	return Observation(source, position, f"{position / 10:.1f}E", Transponder(frequency=freq, polarization=pol,
		symbol_rate=sr, fec_inner=fec, system=system, modulation=2), **kw)


def config(receivers, trusted=(), **kw):
	return Config(weights=dict(LISTS, **{r: 3.0 for r in receivers}), groups={r: "receivers" for r in receivers},
		trusted=set(trusted), **kw)


def output(result):
	return satxml.format(result.satellites, created=CREATED)


def test_one_untrusted_line_does_not_split_a_transponder_of_two_lists():
	"""LyngSat 11700 and KingOfSat 11702 are one transponder in the output; one line of
	an account that is not trusted at 11698.5 used to start the group, so the two lists fell apart and it was gone."""
	base = [obs("lyngsat", 11700000), obs("kingofsat", 11702000)]
	before = combine(base, config([]))
	after = combine(base + [obs("zz/box", 11698500)], config(["zz/box"]))
	assert output(after) == output(before)
	assert [len(s.transponders) for s in after.satellites] == [1]


def test_the_value_of_a_trusted_account_wins_over_the_alphabetical_order():
	"""Within the receiver group the value of the account that comes first used to represent all accounts that agree
	within the tolerance, so "aaa" (not trusted) could move a value that only the trusted account confirms."""
	b = [obs("lyngsat", 11700000, sr=27500000)]
	alone = combine(b + [obs("alice/box", 11700000, sr=27000000)], config(["alice/box"], ["alice"]))
	with_aaa = combine(b + [obs("alice/box", 11700000, sr=27000000), obs("aaa/box", 11700000, sr=27050000)],
		config(["alice/box", "aaa/box"], ["alice"]))
	assert output(with_aaa) == output(alone)
	assert with_aaa.satellites[0].transponders[0].symbol_rate == 27000000


def test_a_stronger_untrusted_lock_does_not_raise_the_weight_of_a_trusted_value():
	"""The weight of a value of trusted accounts comes from their own lines only."""
	from dvbgen.combine import accounts_weight
	cfg = config(["alice/box", "aaa/box"], ["alice"])
	cfg.weights["alice/box"] = 1.5
	alice, aaa = obs("alice/box", 11700000), obs("aaa/box", 11700000)
	assert accounts_weight({"alice", "aaa"}, [alice, aaa], cfg) == 1.5


def test_untrusted_lines_do_not_choose_the_position_of_a_new_satellite():
	"""The position a new satellite gets is chosen among the positions the sources report; lines of one account
	that is not trusted are no candidate."""
	ref = gate.Reference(objects=[45.1], filings=[])
	new = [obs("lyngsat", 11700000, position=450), obs("kingofsat", 11700000, position=450)]
	kw = dict(min_sources=2, position_reference=ref, previous_positions={192}, reference_positions=[{"Ku": {192}}],
		anchor_after=1)
	before = combine(new, config([], **kw))
	assert [s.position for s in before.satellites] == [450]
	lines = [obs("zz/box", f, position=451) for f in (10800000, 11000000, 11200000, 11700000)]
	after = combine(new + lines, config(["zz/box"], **kw))
	assert output(after) == output(before)
	# Two accounts that are not trusted do count, as for every other vote.
	two = lines + [obs("yy/box", 11700000, position=451)]
	assert [s.position for s in combine(new + two, config(["zz/box", "yy/box"], **kw)).satellites] == [451]


def test_an_untrusted_name_does_not_name_a_satellite():
	trusted = obs("alice/box", 11700000, position=600)
	trusted.satellite = "Trusted name"
	other = obs("zz/box", 11700000, position=600)
	other.satellite = "Other name"
	second = obs("anna/box", 11700000, position=600)
	second.satellite = "Trusted name"
	cfg = config(["alice/box", "anna/box", "zz/box"], ["alice", "anna"])
	assert combine([other, trusted, second], cfg).satellites[0].name == "Trusted name"


def test_an_untrusted_account_changes_no_service():
	"""The services of a transponder: an account that is not trusted adds no logical channel number, no stored
	namespace and no confirmation."""
	def line(source, lcn=None, namespace=None):
		o = obs(source, 11700000, tsid=1, onid=1, namespace=namespace)
		o.services = [Service(10, "Channel", "Provider", 1, lcn)]
		return o
	base = [line("lyngsat"), line("kingofsat")]
	cfg0 = config([], min_sources=2)
	before = services.build(combine(base, cfg0), cfg0, today=CREATED)
	cfg = config(["zz/box"], min_sources=2)
	after = services.build(combine(base + [line("zz/box", lcn=7, namespace=0x00C00000)], cfg), cfg, today=CREATED)
	assert sorted(before) == sorted(after) and before
	assert json.dumps(list(after.values()), sort_keys=True) == json.dumps(list(before.values()), sort_keys=True)


def _random_base(rng):
	lines = []
	for position in (192, 235, 282):
		for i in range(rng.randint(3, 8)):
			freq = 10700000 + rng.randrange(0, 2000) * 1000
			pol, sr, fec = rng.randrange(2), rng.choice([22000000, 27500000, 30000000]), rng.choice([2, 3, 4])
			for source in rng.sample(["list-a", "list-b", "lyngsat", "kingofsat", "alice/box"], rng.randint(1, 4)):
				lines.append(obs(source, freq + rng.choice([0, 0, 500, -1000, 1500]), sr=sr, fec=fec, pol=pol,
					position=position, index=i))
	return lines


def _random_scan(rng, base, account="zz/box"):
	out = []
	for _ in range(rng.randint(1, 12)):
		kind = rng.random()
		if kind < 0.6 and base:
			o = rng.choice(base)
			t = o.transponder
			out.append(obs(account, t.frequency + rng.randint(-3000, 3000), sr=rng.choice([t.symbol_rate,
				t.symbol_rate + 50000, 23000000]), fec=rng.choice([t.fec_inner, 9]), pol=t.polarization,
				position=o.position + rng.choice([0, 0, 0, 1, -1]), system=rng.choice([0, 1]), index=rng.randrange(20)))
		else:
			out.append(obs(account, 10700000 + rng.randrange(0, 2000) * 1000, pol=rng.randrange(2),
				position=rng.choice([192, 235, 282, 300, 451]), index=rng.randrange(20)))
	return out


def _mix(rng, base, scan):
	"""The lines of the scan at random places between the lines of the sources (whose order stays)."""
	out = list(base)
	for o in scan:
		out.insert(rng.randint(0, len(out)), o)
	return out


def test_property_one_untrusted_account_never_changes_satellites_xml():
	"""Random scans of one account that is not trusted (lines near the lines of the
	sources, other values, new lines, neighbouring positions) next to random sources with a trusted account: the output
	is byte for byte the same, wherever its lines are in the input."""
	for seed in range(300):
		rng = random.Random(seed)
		base = _random_base(rng)
		cfg_args = dict(min_sources=2)
		before = output(combine(base, config(["alice/box"], ["alice"], **cfg_args)))
		scan = _random_scan(rng, base) + (_random_scan(rng, base, "zz/other") if rng.random() < 0.3 else [])
		mixed = _mix(rng, base, scan)
		after = output(combine(mixed, config(["alice/box", "zz/box", "zz/other"], ["alice"], **cfg_args)))
		assert after == before, seed


def cab(source, freq, sr=6900000, modulation=5, network="DE-musterkabel"):
	return Observation(source, 0, "Musterkabel", CableTransponder(freq, sr, modulation=modulation, fec_inner=0),
		delivery=CABLE, network=network)


def test_property_one_untrusted_account_never_changes_cables_xml():
	"""The same for cable (one scan used to split a voted QAM256 line into QAM256 and QAM64)."""
	for seed in range(200):
		rng = random.Random(seed)
		base = []
		for _ in range(rng.randint(2, 8)):
			f = 114000 + 8000 * rng.randrange(80)
			for source in rng.sample(["oe-alliance", "dtv-scan-tables", "alice/box"], rng.randint(1, 3)):
				base.append(cab(source, f + rng.choice([0, 0, 250]), modulation=rng.choice([3, 5])))
		scan = [cab("zz/box", rng.choice(base).transponder.frequency + rng.choice([-750, -500, 0, 500, 750]),
			sr=rng.choice([6900000, 6875000, 6111000]), modulation=rng.choice([3, 5])) for _ in range(rng.randint(1, 6))]
		weights = {"oe-alliance": 1.5, "dtv-scan-tables": 1.0, "alice/box": 3.0, "zz/box": 3.0}
		cfg0 = Config(weights=weights, groups={"alice/box": "receivers"}, trusted={"alice"})
		cfg1 = Config(weights=weights, groups={"alice/box": "receivers", "zz/box": "receivers"}, trusted={"alice"})
		mixed = _mix(rng, base, scan)
		before = networkxml.format_cables(networks.combine(base, CABLE, cfg0).networks, created=CREATED)
		after = networkxml.format_cables(networks.combine(mixed, CABLE, cfg1).networks, created=CREATED)
		assert after == before, seed


def test_a_new_line_of_one_account_is_a_proposal_trusted_or_not():
	"""A line that only the receivers of one account report is not in the output (two accounts are needed, also
	when the account is trusted: one box also sees ghost carriers), but it is listed under "Proposals from receivers"
	as a line that would be added; the output does not change."""
	from dvbgen import report
	base = [obs("lyngsat", 11700000)]
	for trusted in ((), ("alice",)):
		cfg = config(["alice/box"], trusted)
		result = combine(base + [obs("alice/box", 11500000, pol=1)], cfg)
		assert output(result) == output(combine(base, config([])))
		new = next(c for c in result.clusters if c.transponder.frequency == 11500000)
		assert not new.included and new.proposals["included"][0].sources == ["alice/box"]
		text = report.markdown(result)
		assert "## Proposals from receivers (1)" in text, trusted
		row = next(line for line in text.splitlines() if line.startswith("| 19.2E Ku (192) 11500 V"))
		assert "would add it" in row and "alice/box" in row


def test_no_proposal_is_cut_off():
	"""Every other value and every line receivers would add is a row."""
	from dvbgen import report
	base = [obs("lyngsat", 10700000 + 10000 * i, sr=27500000) for i in range(5)]
	scan = [obs("zz/box", 10700000 + 10000 * i, sr=30000000) for i in range(5)]
	scan += [obs("zz/box", 12700000 + 10000 * i, pol=1) for i in range(3)]
	result = combine(base + scan, config(["zz/box"], single_source_weight=1))
	rows = report.proposal_rows(result)
	assert sum("would add it" in r for r in rows) == 3 and len(rows) == 8
