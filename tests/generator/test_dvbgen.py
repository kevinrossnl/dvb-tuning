"""The generator from file to file: reading and writing satellites.xml, matching, the vote, the positions and the report."""
import os

from dvbgen import provenance, report
from dvbgen.formats import satxml
from dvbgen.combine import Config, combine
from dvbgen.model import Observation, Transponder
from dvbgen.sources import satxml_source
from test_satellite_pages import pages_of

DATA = os.path.join(os.path.dirname(__file__), "..", "data")


def obs(source, freq, sr=27500000, pol=0, position=192, **kw):
	return Observation(source, position, "19.2E Astra 1KR/1L/1M/1N", Transponder(frequency=freq, polarization=pol, symbol_rate=sr, fec_inner=3, system=1, modulation=2, **kw))


def test_roundtrip_is_byte_for_byte():
	path = os.path.join(DATA, "oe-alliance-satellites.xml")
	text = open(path, encoding="utf-8").read()
	assert satxml.format(satxml.parse(text), header=satxml.header_line(text)) == text


def test_same_file_twice_has_no_differences():
	path = os.path.join(DATA, "oe-alliance-satellites.xml")
	o = satxml_source.observations(path, "a") + satxml_source.observations(path, "b")
	result = combine(o)
	assert not any(c.conflicts for c in result.clusters)
	assert all(c.included for c in result.clusters)
	text = open(path, encoding="utf-8").read()
	assert satxml.format(result.satellites, header=satxml.header_line(text)) == text


def test_frequency_within_tolerance_is_one_transponder():
	result = combine([obs("a", 11700000), obs("b", 11701000)])
	assert len(result.clusters) == 1
	assert "frequency" not in result.clusters[0].conflicts  # 1 MHz rounding is not reported
	result = combine([obs("a", 11700000), obs("b", 11701500)])
	assert len(result.clusters) == 1 and "frequency" in result.clusters[0].conflicts


def test_frequency_outside_tolerance_is_two_transponders():
	result = combine([obs("a", 11700000), obs("b", 11703000)], Config(min_sources=1))
	assert len(result.clusters) == 2


def test_c_band_tolerance_is_smaller():
	result = combine([obs("a", 4000000, position=31), obs("b", 4001500, position=31)], Config(min_sources=1))
	assert len(result.clusters) == 2


def test_symbol_rate_rounding_is_not_a_conflict():
	result = combine([obs("a", 11700000, sr=27500000), obs("b", 11700000, sr=27500100)])
	assert "symbol_rate" not in result.clusters[0].conflicts


def test_weighted_vote_picks_the_heavier_source():
	o = [obs("lyngsat", 11700000, sr=27500000), obs("kingofsat", 11700000, sr=30000000), obs("scan", 11700000, sr=30000000)]
	result = combine(o, Config(weights={"lyngsat": 1.5, "kingofsat": 1.0, "scan": 2.0}))
	c = result.clusters[0]
	assert c.transponder.symbol_rate == 30000000
	assert c.provenance["symbol_rate"] == ["kingofsat", "scan"]
	assert [v.value for v in c.conflicts["symbol_rate"]] == [30000000, 27500000]


def test_single_source_needs_trust():
	assert not combine([obs("a", 11700000)]).clusters[0].included
	assert combine([obs("a", 11700000)], Config(weights={"a": 3.0})).clusters[0].included


def test_old_lines_weigh_less():
	from datetime import date
	config = Config(today=date(2026, 12, 1))
	new = obs("a", 11700000, sr=27500000).copy(updated="2026-11-30")
	old = obs("b", 11700000, sr=22000000).copy(updated="2023-11-30")
	assert combine([new, old], config).clusters[0].transponder.symbol_rate == 27500000


def test_missing_t2mi_pid_means_default():
	result = combine([obs("a", 11700000, t2mi_plp_id=0), obs("b", 11700000, t2mi_plp_id=0, t2mi_pid=4096)])
	assert "t2mi_pid" not in result.clusters[0].conflicts


def test_the_page_lists_conflicts_and_singles(tmp_path):
	result = combine([obs("a", 11700000, sr=27500000), obs("b", 11700000, sr=30000000), obs("a", 12000000)])
	page = pages_of(result, tmp_path)["19.2e"]
	assert [row[2:] for row in page["disagree"]] == [["symbol rate", "**27500** (1; a) · 30000 (1; b)"]]
	assert [row[1][:7] for row in page["left_out"]] == ["12000 H"]
	assert provenance.satellites(result)[0]["disputed"] == ["symbol_rate"]


def test_positions_are_aligned_to_the_heaviest_source():
	a = obs("a", 11700000, position=48)
	b = obs("b", 11700000, position=49)
	result = combine([a, b], Config(weights={"a": 2.0}))
	assert result.moved == {("b", 49): 48}
	assert len(result.clusters) == 1 and len(result.clusters[0].sources) == 2
	assert b.position == 49  # the input is not changed


def test_lamedb5():
	from dvbgen.sources import lamedb
	text = "eDVB services /5/\nt:00c00000:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:2:0:2\nt:00c00000:03eb:0001,s:11244000:22000000:0:4:192:2:0\nt:ffff0000:0001:0001,c:394000:6875000:2:5:0:0:0\n"
	o = lamedb.parse(text, "receiver")
	assert [x.position for x in o] == [192, 192]
	assert o[0].transponder == Transponder(frequency=11229000, polarization=1, symbol_rate=22000000, fec_inner=2, system=1, modulation=2)
	assert (o[1].transponder.system, o[1].transponder.modulation) == (0, 1)


# --- receiver scans vote as one group (protection against fake accounts) ---------------------------------------------

RECEIVERS = {"mallory/a": "receivers", "mallory2/b": "receivers"}
WEIGHTS = {"oe-alliance": 1.5, "lyngsat": 1.5, "openpli": 1.0, "mallory/a": 3.0, "mallory2/b": 3.0}


def test_two_fake_accounts_cannot_outvote_the_other_sources():
	"""Before: 3 + 3 = 6 for the fake symbol rate against 1.5 + 1.5 + 1 = 4. As one group, by the number of accounts
	that agree, the two receivers weigh 2 < 4 (tests/receiver_pr/test_trust.py)."""
	o = [obs("oe-alliance", 11700000), obs("lyngsat", 11700000), obs("openpli", 11700000),
		obs("mallory/a", 11700000, sr=30000000), obs("mallory2/b", 11700000, sr=30000000)]
	c = combine(o, Config(weights=WEIGHTS, groups=RECEIVERS)).clusters[0]
	assert c.transponder.symbol_rate == 27500000
	votes = c.conflicts["symbol_rate"]
	assert votes[0].weight == 4.0 and votes[1].weight == 2.0 and sorted(votes[1].sources) == ["mallory/a", "mallory2/b"]


def test_receivers_still_win_against_a_single_other_source():
	o = [obs("openpli", 11700000, sr=27500000), obs("anna/a", 11700000, sr=30000000), obs("bob/b", 11700000, sr=30000000)]
	c = combine(o, Config(weights={"openpli": 1.0, "anna/a": 3.0, "bob/b": 3.0}, groups={"anna/a": "receivers", "bob/b": "receivers"})).clusters[0]
	assert c.transponder.symbol_rate == 30000000


def test_split_receivers_give_no_group_vote():
	o = [obs("openpli", 11700000, sr=27500000), obs("anna/a", 11700000, sr=30000000), obs("bob/b", 11700000, sr=22000000)]
	c = combine(o, Config(weights={"openpli": 1.0, "anna/a": 3.0, "bob/b": 3.0}, groups={"anna/a": "receivers", "bob/b": "receivers"})).clusters[0]
	assert c.transponder.symbol_rate == 27500000


def test_one_account_cannot_add_a_transponder_two_accounts_can():
	groups = {"mallory/a": "receivers", "mallory/b": "receivers", "bob/c": "receivers"}
	cfg = Config(weights={k: 3.0 for k in groups}, groups=groups, min_sources=99, single_source_weight=2)
	c = combine([obs("mallory/a", 12999000), obs("mallory/b", 12999000)], cfg).clusters[0]
	assert not c.included and "only receivers of mallory" in c.reason
	c = combine([obs("mallory/a", 12999000), obs("bob/c", 12999000)], cfg).clusters[0]
	assert c.included and c.reason == "2 receiver accounts"
	c = combine([obs("mallory/a", 12999000), obs("kingofsat", 12999000)], Config(weights=dict(cfg.weights, kingofsat=1.0),
		groups=groups, min_sources=99, single_source_weight=2)).clusters[0]
	assert not c.included and c.proposals["included"]  # one account that is not trusted only proposes
	c = combine([obs("mallory/a", 12999000), obs("kingofsat", 12999000)], Config(weights=dict(cfg.weights, kingofsat=1.0),
		groups=groups, min_sources=99, single_source_weight=2, trusted={"mallory"})).clusters[0]
	assert c.included  # one trusted receiver plus another source: 3 + 1


def test_a_receiver_cannot_move_positions():
	"""The heaviest source is a receiver (3) with 19.3E: positions are aligned to the reference, not to the receiver."""
	o = [obs("oe-alliance", 11700000, position=192), obs("openpli", 11700000, position=192), obs("zzzz/a", 11700000, position=193)]
	result = combine(o, Config(weights={"oe-alliance": 1.5, "openpli": 1.0, "zzzz/a": 3.0}, groups={"zzzz/a": "receivers"},
		kinds={"oe-alliance": "satxml", "openpli": "satxml", "zzzz/a": "lamedb"}))
	assert result.moved == {("zzzz/a", 193): 192}
	assert [s.position for s in result.satellites] == [192]


def test_feeds_are_no_alignment_reference_and_align_to_wins():
	o = [obs("openpli", 11700000, position=48), obs("lyngsat", 11700000, position=49)]
	result = combine(o, Config(weights={"openpli": 1.0, "lyngsat": 1.5}, kinds={"openpli": "satxml", "lyngsat": "observations"}))
	assert result.moved == {("lyngsat", 49): 48}
	result = combine(o, Config(weights={"openpli": 1.0, "lyngsat": 1.5}, reference_positions=[{"Ku": {49}}]))
	assert result.moved == {("openpli", 48): 49}


def test_align_to_on_the_command_line(tmp_path):
	from dvbgen import __main__ as cli
	ref = tmp_path / "previous.xml"
	sats = [s for s in satxml.read(os.path.join(DATA, "oe-alliance-satellites.xml")) if s.position == 192]
	ref.write_text(satxml.format(sats))
	scan = tmp_path / "scan.lamedb5"
	scan.write_text("eDVB services /5/\nt:00c10000:03ea:0001,s:11229000:22000000:1:2:193:2:0:1:2:0:2\n")
	out = tmp_path / "out.xml"
	cli.main(["combine", "--source", "openpli=" + os.path.join(DATA, "openpli-satellites.xml"), "--source", "lamedb:zzzz/a=%s:3" % scan,
		"--align-to", "file:" + str(ref), "--min-sources", "1", "--out", str(out), "--report", str(tmp_path / "r.md")])
	assert 193 not in {s.position for s in satxml.read(str(out))}


def test_report_escapes_table_characters():
	o = [Observation("a|b", 192, "Astra | `x`", Transponder(11700000, 0, 27500000)), Observation("c", 192, "Astra", Transponder(11700000, 0, 27500000))]
	text = report.markdown(combine(o))
	assert "Astra \\| \\`x\\`" in text and "a\\|b" in text


def test_report_folds_long_sections_and_counts_rows():
	o = [Observation("a", 10 * i, "Astra", Transponder(11000000, 0, 27500000)) for i in range(13)]
	o += [Observation("b", 1000, "Astra", Transponder(12000000, 0, 27500000))]
	text = report.markdown(combine(o))
	assert "## Positions missing in a source (14)" in text
	part = text.split("## Positions missing in a source (14)")[1]
	assert "<details>" in part and "<summary>Show the 14 rows</summary>" in part and "</details>" in part
	assert part.index("<summary>") < part.index("| Position | Name | Missing in |") < part.index("</details>")
	short = report.markdown(combine([Observation("a", 192, "Astra", Transponder(11700000, 0, 27500000))]))
	assert "## Positions missing in a source (0)" in short and "None." in short and "<details>" not in short


def test_report_escapes_html():
	o = [Observation("a", 192, "Astra <b>x</b> & y", Transponder(11700000, 0, 27500000)), Observation("c", 192, "Astra", Transponder(11700000, 0, 27500000))]
	text = report.markdown(combine(o))
	assert "Astra &lt;b&gt;x&lt;/b&gt; &amp; y" in text and "<b>" not in text


def test_arrange_puts_run_first_with_files_and_contents():
	text = "# Title\n\nSources: a.\n\n## Per source\n\n| x |\n\n## Fields the sources disagree on (3)\n\nrows\n\n## Run\n\n- Date: today\n"
	out = report.arrange(text, [("satellites.xml", "the output"), ("CHANGES.md", "since the previous run")])
	assert out.index("Sources: a.") < out.index("Files: ") < out.index("Contents: ") < out.index("## Run") < out.index("## Per source")
	assert "[satellites.xml](satellites.xml) (the output) · [CHANGES.md](CHANGES.md) (since the previous run)" in out
	assert "Contents: [Run](#run) · [Per source](#per-source) · [Fields the sources disagree on (3)](#fields-the-sources-disagree-on-3)" in out
	assert out.count("## Run") == 1 and out.endswith("rows\n") and "- Date: today" in out
	assert report.arrange(out.replace("Files: ", "x"), None).count("## Run") == 1
	lic = report.arrange(text, [("satellites.xml", "the output")], "the data is CC0 1.0")
	assert lic.index("Files: ") < lic.index("Licence: the data is CC0 1.0") < lic.index("Contents: ")


def test_anchor_like_github():
	assert report._anchor("Satellite names that differ (95)") == "satellite-names-that-differ-95"
	assert report._anchor("Run") == "run"


def _included(result):
	return sorted((c.transponder.frequency, c.transponder.polarization) for c in result.clusters if c.included)


def test_wrong_polarization_from_one_heavy_source_is_a_conflict(tmp_path):
	# Three sources give 11700 H; one heavy source gives the same transponder as V: it would go in on its own.
	o = [obs("a", 11700000), obs("b", 11700000), obs("c", 11701000), obs("scan", 11700000, pol=1)]
	result = combine(o, Config(weights={"scan": 3.0}))
	assert _included(result) == [(11700000, 0)]
	[p] = result.polarization
	assert p.left_out.transponder.polarization == 1 and p.left_out.sources == ["scan"]
	assert "polarization conflict" in p.left_out.reason
	(row,) = pages_of(result, tmp_path)["19.2e"]["left_out"]
	assert row[1].startswith("11700 V") and row[2].startswith("other polarization: ") and row[3] == "scan: 3"


def test_co_frequent_pair_reported_by_several_sources_stays(tmp_path):
	o = [obs(s, 11700000, pol=pol) for s in ("a", "b") for pol in (0, 1)]
	result = combine(o)
	assert _included(result) == [(11700000, 0), (11700000, 1)]
	assert result.polarization == []
	assert set(pages_of(result, tmp_path)["19.2e"]) == {"overview"}


def test_pair_from_one_source_only_loses_the_side_only_it_gives():
	# a lists H and V, b only H: V is carried by one source.
	o = [obs("a", 11700000), obs("a", 11700000, pol=1), obs("b", 11700000)]
	result = combine(o, Config(weights={"a": 3.0}))
	assert _included(result) == [(11700000, 0)]
	assert result.polarization[0].both == ["a"]


def test_circular_polarizations_pair_too():
	o = [obs("a", 11700000, pol=2), obs("b", 11700000, pol=2), obs("scan", 11700000, pol=3)]
	result = combine(o, Config(weights={"scan": 3.0}))
	assert _included(result) == [(11700000, 2)]


def test_other_symbol_rate_or_frequency_is_no_pair():
	o = [obs("a", 11700000), obs("b", 11700000), obs("scan", 11700000, sr=22000000, pol=1), obs("scan", 11710000, pol=1)]
	result = combine(o, Config(weights={"scan": 3.0}))
	assert len(_included(result)) == 3 and result.polarization == []


def test_two_single_sources_the_lighter_side_goes_equal_weight_both_stay():
	o = [obs("x", 11700000), obs("y", 11700000, pol=1)]
	result = combine(o, Config(weights={"x": 4.0, "y": 3.0}))
	assert _included(result) == [(11700000, 0)]
	result = combine(o, Config(weights={"x": 3.0, "y": 3.0}))
	assert len(_included(result)) == 2 and result.polarization[0].left_out is None


def test_receiver_group_is_one_vote_in_a_polarization_conflict():
	groups = {"anna/box": "receivers", "bert/box": "receivers"}
	o = [obs("a", 11700000), obs("b", 11700000), obs("anna/box", 11700000, pol=1), obs("bert/box", 11700000, pol=1)]
	result = combine(o, Config(weights={"anna/box": 3.0, "bert/box": 3.0}, groups=groups))
	assert _included(result) == [(11700000, 0)]


def test_clustering_order_uses_the_weight_with_age():
	# The heaviest line forms the group the others join. "old" has the higher static weight, but its line is years
	# old: "new" weighs more and its line (11700) is the start, so 11703.6 is too far away to join.
	from datetime import date
	o = [obs("old", 11701800).copy(updated="2018-01-01"), obs("new", 11700000).copy(updated="2026-11-30"), obs("c", 11703600)]
	config = Config(min_sources=1, weights={"old": 2.0, "new": 1.5}, today=date(2026, 12, 1))
	result = combine(o, config)
	assert sorted(c.sources for c in result.clusters) == [["c"], ["new", "old"]]
