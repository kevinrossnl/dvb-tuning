"""Properties of the vote (dvbgen/combine.py), on random observations of a few transponders close together: with fixed seeds,
so a failure is always the same case. The examples of the rules are in the other tests of this folder; this one finds the
combinations of rules nobody thought of."""
import random
from datetime import date

from dvbgen.combine import Config, combine
from dvbgen.model import Observation, Transponder

SEEDS = 500
WEIGHTS = {"list-a": 1.5, "list-b": 1.0, "lyngsat": 1.5, "kingofsat": 1.0, "settings-x": 1.5, "sat-si": 1.5, "receiver-si": 1.5,
	"t1/a": 3.0, "t1/b": 3.0, "t2/a": 3.0, "u1/a": 3.0, "u1/b": 3.0}
STRANGER = ("u1/a", "u1/b")  # the receivers of the one account that is not trusted
NO_PLS = ("kingofsat", "sat-si")  # as the feeds that give the PLS on none of their lines


def config():
	receivers = {s for s in WEIGHTS if "/" in s}
	return Config(weights=dict(WEIGHTS), min_sources=99, single_source_weight=2, groups={s: "receivers" for s in receivers},
		kinds={s: "lamedb" if s in receivers or s == "settings-x" else "satxml" if s in ("list-a", "list-b") else "observations"
			for s in WEIGHTS},
		trusted={"t1", "t2"}, joint={"list-a": "tuxbox", "list-b": "tuxbox", "sat-si": "text", "receiver-si": "text"},
		tie_break=("lyngsat",), confirm_only={"sat-si", "receiver-si"}, today=date(2026, 12, 23))


def line(rnd, source, index):
	tp = Transponder(rnd.choice([11700000, 11701000, 11702000, 11703000]), rnd.choice([0, 0, 0, 1]),
		rnd.choice([27500000, 27500000, 22000000, 30000000]), rnd.choice([2, 3, 4]), rnd.choice([0, 1, 1]), rnd.choice([1, 2]))
	if rnd.random() < .5:
		tp.is_id = 5
		if source not in NO_PLS:
			tp.pls_mode, tp.pls_code = rnd.choice([(None, None), (1, 99), (1, 100)])
	return Observation(source, rnd.choice([192, 192, 192, 193]), f"name of {source}", tp, index=index, pls_known=source not in NO_PLS)


def case(seed):
	"""The random generator of this seed and the lines of the sources that are in this case."""
	rnd = random.Random(seed)
	sources = [s for s in WEIGHTS if s not in STRANGER and rnd.random() < .4]
	return rnd, [line(rnd, s, i) for s in sources for i in range(rnd.choice([1, 1, 2]))]


def output(observations):
	"""What the run publishes: position, name and the lines in their order."""
	found = combine([o.copy() for o in observations], config())
	return [(s.position, s.name, [tuple(vars(t).items()) for t in s.transponders]) for s in found.satellites]


def failures(change):
	"""The seeds for which change(random generator, observations) -> observations gives another output."""
	bad = []
	for seed in range(SEEDS):
		rnd, observations = case(seed)
		if observations and output(observations) != output(change(rnd, observations)):
			bad.append(seed)
	return bad


def test_one_account_that_is_not_trusted_changes_nothing():
	def with_stranger(rnd, observations):
		return observations + [line(rnd, s, i) for s in STRANGER[:rnd.choice([1, 2])] for i in range(rnd.choice([1, 2]))]
	assert failures(with_stranger) == []


def test_the_order_of_the_sources_changes_nothing():
	def shuffled(rnd, observations):
		sources = sorted({o.source for o in observations})
		rnd.shuffle(sources)
		return [o for s in sources for o in observations if o.source == s]
	assert failures(shuffled) == []


# --- examples of what this file found ------------------------------------------------------------------------------------

def tp(**values):
	return Transponder(**{**dict(frequency=11700000, polarization=0, symbol_rate=27500000, fec_inner=3, system=1, modulation=2), **values})


def test_what_two_trusted_accounts_disagree_on_is_not_decided_by_another_account():
	lists = [Observation(s, 192, "", tp()) for s in ("list-a", "lyngsat")]
	scans = [Observation("t1/a", 192, "", tp(fec_inner=2)), Observation("t2/a", 192, "", tp(fec_inner=4))]
	for stranger in ([], [Observation("u1/a", 192, "", tp(fec_inner=4))]):
		assert combine(lists + scans + stranger, config()).clusters[0].transponder.fec_inner == 3


def test_a_stream_of_sources_without_pls_does_not_get_the_pls_of_one_account():
	lists = [Observation(s, 192, "", tp(is_id=5), pls_known=False) for s in NO_PLS]
	stranger = Observation("u1/a", 192, "", tp(is_id=5, pls_mode=1, pls_code=99))
	c = combine(lists + [stranger], config()).clusters[0]
	assert c.transponder.pls_code is None and [v.value for v in c.proposals["pls_code"]] == [99]
	text = Observation("receiver-si", 192, "", tp(is_id=5, pls_mode=1, pls_code=98), needs_outside=True)
	assert combine(lists + [stranger, text], config()).clusters[0].transponder.pls_code is None
	text.needs_outside = False  # the text of a trusted account
	for more in ([], [stranger]):
		assert combine(lists + [text] + more, config()).clusters[0].transponder.pls_code == 98
