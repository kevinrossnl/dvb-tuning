"""Confirming sources (Config.confirm_only, the feed sat-si: the operators' own lists from the signal): they confirm what
another source says, add nothing by themselves and their weight alone wins no value."""
import pytest

from dvbgen import report
from dvbgen.__main__ import main
from dvbgen.combine import Config, combine
from dvbgen.model import Observation, Transponder

WEIGHTS = {"lyngsat": 1.5, "kingofsat": 1.0, "sat-si": 1.5, "anna/box": 3.0, "bob/box": 3.0}


def obs(source, freq=11700000, fec=3, position=192, satellite="Astra", **kw):
	return Observation(source, position, satellite, Transponder(frequency=freq, polarization=0, symbol_rate=27500000,
		fec_inner=fec, system=1, modulation=2), **kw)


def config(**kw):
	kw.setdefault("confirm_only", {"sat-si"})
	return Config(weights=dict(WEIGHTS), min_sources=99, single_source_weight=2,
		groups={"anna/box": "receivers", "bob/box": "receivers"}, **kw)


def only(result):
	assert len(result.clusters) == 1
	return result.clusters[0]


@pytest.mark.parametrize("weight", (1.5, 50.0))
def test_it_never_adds_a_transponder_by_itself(weight):
	c = config()
	c.weights["sat-si"] = weight
	one = only(combine([obs("sat-si")], c))
	assert not one.included and one.reason == "only sat-si, which only confirms"
	assert one.transponder.frequency == 11700000  # the values are still there, for the report


def test_it_confirms_a_line_of_another_source():
	assert not only(combine([obs("kingofsat")], config())).included
	c = only(combine([obs("kingofsat"), obs("sat-si")], config()))
	assert c.included and c.reason == "2 sources, weight 2.5"


def test_an_account_that_is_not_trusted_is_no_other_source():
	c = config()
	c.weights["sat-si"] = 50.0
	one = only(combine([obs("anna/box", fec=4), obs("sat-si")], c))
	assert not one.included


@pytest.mark.parametrize("weight", (1.5, 50.0))
def test_a_value_only_it_gives_does_not_win(weight):
	c = config()
	c.weights["sat-si"] = weight
	one = only(combine([obs("kingofsat", fec=3), obs("sat-si", fec=4)], c))
	assert one.transponder.fec_inner == 3
	assert [(v.value, v.weight, v.sources) for v in one.conflicts["fec_inner"]] == [(3, 1.0, ["kingofsat"]), (4, 0.0, ["sat-si"])]


def test_a_value_another_source_gives_too_gets_its_weight():
	one = only(combine([obs("lyngsat", fec=3), obs("kingofsat", fec=4), obs("sat-si", fec=4)], config()))
	assert one.transponder.fec_inner == 4 and one.provenance["fec_inner"] == ["kingofsat", "sat-si"]
	assert one.conflicts["fec_inner"][0].weight == 2.5


def test_its_own_rounding_of_the_frequency_is_not_used():
	one = only(combine([obs("sat-si", freq=11700250), obs("kingofsat", freq=11700000)], config()))
	assert one.transponder.frequency == 11700000 and "frequency" not in one.conflicts


def test_a_stray_second_line_is_not_added_twice():
	"""The sources say 11305, one receiver has 11305 and 11307 (one transponder, the frequency rounded differently), and
	the operator says 11307: the second line would go in with the receiver plus the operator."""
	c = config(trusted={"anna"})
	lines = [obs("lyngsat", freq=11305000), obs("kingofsat", freq=11305000), obs("anna/box", freq=11305000),
		obs("anna/box", freq=11307000), obs("sat-si", freq=11307000)]
	result = combine(lines, c)
	assert [t.frequency for t in result.satellites[0].transponders] == [11305000]
	assert "the same transponder as 11305 H" in [x.reason for x in result.clusters]
	# without the first line the operator confirms the receiver
	result = combine(lines[3:], c)
	assert [t.frequency for t in result.satellites[0].transponders] == [11307000]


def test_it_names_no_satellite_and_is_not_listed_as_missing():
	lines = [obs("kingofsat"), obs("sat-si", satellite="From the signal"),
		obs("lyngsat", position=130, satellite="Hotbird"), obs("kingofsat", position=130, satellite="Hotbird")]
	result = combine(lines, config())
	assert [s.name for s in result.satellites] == ["Hotbird", "Astra"]
	text = report.markdown(result).split("## Positions missing in a source", 1)
	assert len(text) == 1 or "sat-si" not in text[1].split("## ")[0]


def test_without_a_confirming_source_nothing_changes():
	lines = [obs("kingofsat", fec=4), obs("lyngsat", fec=3), obs("anna/box"), obs("bob/box")]
	a, b = combine(lines, config()), combine(lines, config(confirm_only=set()))
	assert a.satellites == b.satellites and [c.reason for c in a.clusters] == [c.reason for c in b.clusters]


def test_command_line(tmp_path):
	from dvbgen import feed
	for name, freqs in (("kingofsat", (11700000,)), ("sat-si", (11700000, 11800000))):
		feed.write(str(tmp_path / f"{name}.json"), [obs(name, freq=f) for f in freqs], name, "2026-12-22")
	args = ["combine", "--min-sources", "99", "--single-source-weight", "1", "--out", str(tmp_path / "out.xml")]
	args += ["--source", f"observations:kingofsat={tmp_path}/kingofsat.json:1", "--source", f"observations:sat-si={tmp_path}/sat-si.json:9"]
	assert main(args) == 0 and "11800000" in (tmp_path / "out.xml").read_text()
	assert main(args + ["--confirm-only", "sat-si", "--confirm-only", "not-there"]) == 0
	text = (tmp_path / "out.xml").read_text()
	assert "11700000" in text and "11800000" not in text
