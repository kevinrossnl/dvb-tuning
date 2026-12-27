"""Sources that are enough alone (Config.enough_alone): a transponder they list goes in, whatever its weight and age; their
weight in the vote on a value stays the same."""
from datetime import date

from dvbgen.combine import Config, combine
from dvbgen.model import Observation, Transponder


def obs(source, freq=11700000, fec=3, **kw):
	return Observation(source, 192, "Astra", Transponder(frequency=freq, polarization=0, symbol_rate=27500000, fec_inner=fec,
		system=1, modulation=2), **kw)


def result(lines, enough=("lyngsat",)):
	found = combine(lines, Config(weights={"lyngsat": 1.5, "kingofsat": 1.0, "hans": 1.5}, min_sources=99, single_source_weight=2,
		enough_alone=set(enough), today=date(2026, 12, 24)))
	assert len(found.clusters) == 1
	return found.clusters[0]


def test_it_is_enough_alone_and_another_source_is_not():
	c = result([obs("lyngsat")])
	assert c.included and c.reason == "only lyngsat, enough alone"
	assert not result([obs("kingofsat")]).included and not result([obs("hans")]).included
	assert not result([obs("lyngsat")], enough=()).included


def test_the_age_of_the_line_does_not_put_it_out():
	assert result([obs("lyngsat", updated="2019-01-01")]).included


def test_two_others_still_outvote_it_on_a_value():
	c = result([obs("lyngsat", fec=3), obs("kingofsat", fec=4), obs("hans", fec=4)])
	assert c.included and c.transponder.fec_inner == 4
