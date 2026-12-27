"""Trust model of the receiver scans: one value per account, trusted accounts keep the
full group weight, other accounts weigh by how many agree, one other account alone only makes proposals, and a scan
counts for 90 days."""
import json
import os
from datetime import date
from pathlib import Path

from dvbgen import report
from dvbgen.combine import Config, combine
from dvbgen.model import Observation, Transponder

ROOT = Path(__file__).resolve().parents[2]


def obs(source, freq=11700000, sr=27500000, pol=0, position=192, fec=3, system=1):
	return Observation(source, position, "19.2E", Transponder(frequency=freq, polarization=pol, symbol_rate=sr,
		fec_inner=fec, system=system, modulation=2))


LISTS = {"list-a": 1.5, "list-b": 1.0, "lyngsat": 1.5, "kingofsat": 1.0}


def config(receivers, trusted=(), **kw):
	weights = dict(LISTS, **{r: 3.0 for r in receivers})
	return Config(weights=weights, groups={r: "receivers" for r in receivers}, trusted=set(trusted),
		min_sources=99, single_source_weight=2, **kw)


def test_one_account_with_up_to_five_receivers_does_not_outvote_two_lists():
	"""A symbol rate that still joins the same transponder; one account
	(1..5 receivers) against list-a + OpenPLi that agree: the lists win and the receiver's values are a proposal."""
	for n in range(1, 6):
		boxes = [f"evil/box{i}" for i in range(n)]
		o = [obs("list-a"), obs("list-b")] + [obs(b, freq=11701900, sr=30000000, fec=9, system=0) for b in boxes]
		c = combine(o, config(boxes)).clusters[0]
		assert (c.transponder.frequency, c.transponder.symbol_rate, c.transponder.fec_inner) == (11700000, 27500000, 3), n
		assert c.included
		assert set(c.proposals) >= {"frequency", "symbol_rate", "fec_inner", "system"}
		assert c.proposals["symbol_rate"][0].value == 30000000 and c.proposals["symbol_rate"][0].sources == sorted(boxes)


def test_two_accounts_that_agree_weigh_two_three_accounts_three():
	o = [obs("list-a"), obs("list-b")]
	two = ["anna/a", "bob/b"]
	c = combine(o + [obs(r, sr=30000000) for r in two], config(two)).clusters[0]
	assert c.transponder.symbol_rate == 27500000  # 2 < 2.5
	assert [v.weight for v in c.conflicts["symbol_rate"]] == [2.5, 2.0]
	three = ["anna/a", "bob/b", "carl/c"]
	c = combine(o + [obs(r, sr=30000000) for r in three], config(three)).clusters[0]
	assert c.transponder.symbol_rate == 30000000  # 3 > 2.5
	c = combine([obs("list-b")] + [obs(r, sr=30000000) for r in two], config(two)).clusters[0]
	assert c.transponder.symbol_rate == 30000000  # 2 > 1


def test_a_trusted_account_alone_keeps_the_full_weight():
	"""The correction on 28.2E: one trusted scan reports what the satellite really sends (11597 V 23000) where the lists
	have 11595 V 30000."""
	o = [obs("list-a", 11595000, 30000000, pol=1, position=282), obs("list-b", 11595000, 30000000, pol=1, position=282),
		obs("tester2/vusolo4k", 11597000, 23000000, pol=1, position=282)]
	c = combine(o, config(["tester2/vusolo4k"], trusted={"tester2"})).clusters[0]
	assert (c.transponder.frequency, c.transponder.symbol_rate) == (11597000, 23000000) and c.included
	assert not c.proposals
	c = combine(o, config(["tester2/vusolo4k"])).clusters[0]  # the same account, not trusted: a proposal
	assert (c.transponder.frequency, c.transponder.symbol_rate) == (11595000, 30000000)
	assert c.proposals["symbol_rate"][0].value == 23000000


def test_five_receivers_of_one_account_lose_against_two_accounts():
	"""The receivers of one account agree among themselves first: one value per account."""
	boxes = [f"evil/box{i}" for i in range(5)]
	good = ["good1/box", "good2/box"]
	o = [obs("list-a"), obs("list-b")] + [obs(g) for g in good] + [obs(b, sr=30000000) for b in boxes]
	c = combine(o, config(boxes + good)).clusters[0]
	assert c.transponder.symbol_rate == 27500000
	o = [obs("list-b", sr=22000000)] + [obs(g) for g in good] + [obs(b, sr=30000000) for b in boxes]
	c = combine(o, config(boxes + good, trusted={"evil"})).clusters[0]
	assert c.transponder.symbol_rate == 30000000  # trusted 3 against 2 accounts 2: still one value per account


def test_letter_case_variants_of_an_account_folder_are_one_account():
	"""SATBOX/box and satbox/box are one account (GitHub logins ignore letter case), so they are no second vote."""
	boxes = ["satbox/box", "SATBOX/box", "SatBox/box"]
	o = [obs("list-a"), obs("list-b")] + [obs(b, sr=30000000) for b in boxes]
	c = combine(o, config(boxes)).clusters[0]
	assert c.transponder.symbol_rate == 27500000 and "symbol_rate" in c.proposals


def test_one_account_that_is_not_trusted_adds_no_transponder():
	"""Next to the KingOfSat feed (1) a receiver used to tip a transponder over 2; one account that is not trusted no
	longer does: a proposal instead. A second account, or a trusted one, does."""
	c = combine([obs("kingofsat", 12999000), obs("anna/a", 12999000)], config(["anna/a"])).clusters[0]
	assert not c.included and c.proposals["included"][0].sources == ["anna/a"]
	c = combine([obs("kingofsat", 12999000), obs("anna/a", 12999000), obs("bob/b", 12999000)], config(["anna/a", "bob/b"])).clusters[0]
	assert c.included and not c.proposals
	c = combine([obs("kingofsat", 12999000), obs("anna/a", 12999000)], config(["anna/a"], trusted={"anna"})).clusters[0]
	assert c.included


def test_receivers_only_need_two_counted_accounts():
	cfg = config(["tester2/a", "anna/b", "bob/c"], trusted={"tester2"})
	c = combine([obs("tester2/a", 12999000), obs("anna/b", 12999000)], cfg).clusters[0]
	assert not c.included and "included" in c.proposals  # the trusted account plus one other account alone
	c = combine([obs("anna/b", 12999000), obs("bob/c", 12999000)], cfg).clusters[0]
	assert c.included and c.reason == "2 receiver accounts"


def test_one_account_that_is_not_trusted_makes_no_second_polarization():
	"""Before, the receiver group plus the KingOfSat feed made a V transponder next to the H one of the lists, and the
	polarization rule had to sort it out; one account that is not trusted no longer counts for it at all."""
	o = [obs("lyngsat"), obs("list-b"), obs("anna/a", pol=1), obs("kingofsat", pol=1)]
	cfg = config(["anna/a"])
	cfg.min_sources = 2
	result = combine(o, cfg)
	assert sorted((c.transponder.polarization, c.included) for c in result.clusters) == [(0, True), (1, False)]
	assert not result.polarization
	assert next(c for c in result.clusters if c.transponder.polarization == 1).proposals["included"]


def test_a_scan_counts_for_90_days():
	"""A receiver scan whose "scanned" date is more than 90 days old is left out; without a date it counts not at
	all on the command line (Config.scanned "") and is not aged in a Config without an entry."""
	receivers = ["tester2/a"]
	o = [obs("list-b", sr=22000000), obs("tester2/a", sr=30000000)]
	today = date(2026, 12, 14)
	for scanned, counts in (("2026-09-15", True), ("2026-09-14", False), ("", False), ("2026-12-15", True), ("2027-01-01", False)):
		result = combine(o, config(receivers, trusted={"tester2"}, scanned={"tester2/a": scanned}, today=today))
		assert (result.clusters[0].transponder.symbol_rate == 30000000) is counts, scanned
		assert (result.expired == []) is counts
	result = combine(o, config(receivers, trusted={"tester2"}, today=today))
	assert result.clusters[0].transponder.symbol_rate == 30000000


def test_the_report_lists_proposals_and_expired_scans():
	o = [obs("list-a", 11595000, 30000000, pol=1, position=282), obs("list-b", 11595000, 30000000, pol=1, position=282),
		obs("anna/box", 11597000, 23000000, pol=1, position=282), obs("old/box", 11597000, 23000000, pol=1, position=282)]
	result = combine(o, config(["anna/box", "old/box"], scanned={"old/box": "2020-01-01"}, today=date(2026, 12, 14)))
	text = report.markdown(result)
	assert "## Proposals from receivers (1)" in text
	row = next(line for line in text.splitlines() if line.startswith("| 28.2E Ku (282)"))
	assert "frequency 11597; symbol_rate 23000" in row and "frequency 11595; symbol_rate 30000" in row and "anna/box" in row
	assert "older than 90 days" in text and "old/box" in text


def test_the_trusted_list_is_the_maintainers_accounts():
	data = json.loads((ROOT / "curated" / "trusted-receivers.json").read_text())
	# the maintainer's own accounts; each entry is the account.json of its receiver folder
	assert len(data["accounts"]) == 2 and data["accounts"][0] == {"id": 116282141, "login": "kevinrossnl"}
	for entry in data["accounts"]:
		assert json.loads((ROOT / "inputs" / "receivers" / entry["login"] / "account.json").read_text()) == entry


def test_command_line_reads_the_trusted_list_and_the_scan_dates(tmp_path):
	from dvbgen import __main__ as cli
	scan = "eDVB services /5/\nt:011a0000:0001:0001,s:11597000:23000000:1:3:282:2:0\n"
	lists = tmp_path / "lists.xml"
	lists.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<satellites>\n\t<sat name="28.2E Astra" flags="0" position="282">\n'
		'\t\t<transponder frequency="11595000" symbol_rate="30000000" polarization="1" fec_inner="3" system="0" modulation="1"/>\n'
		'\t</sat>\n</satellites>\n')
	(tmp_path / "tester2").mkdir()
	(tmp_path / "tester2" / "box.lamedb5").write_text(scan)
	meta = {"scanned": date.today().isoformat()}
	(tmp_path / "tester2" / "box.json").write_text(json.dumps(meta))
	(tmp_path / "tester2" / "account.json").write_text(json.dumps({"id": 5550001, "login": "tester2"}))
	trusted = tmp_path / "trusted.json"
	trusted.write_text(json.dumps({"accounts": [{"id": 5550001, "login": "Tester2"}]}))
	out = tmp_path / "out.xml"
	args = ["combine", "--source", f"a={lists}:1.5", "--source", f"b={lists}:1", "--source",
		f"lamedb:tester2/box={tmp_path / 'tester2' / 'box.lamedb5'}:3", "--min-sources", "99",
		"--single-source-weight", "2", "--out", str(out), "--report", str(tmp_path / "r.md")]
	cli.main(args + ["--trusted", str(trusted)])
	assert 'frequency="11597000"' in out.read_text()
	cli.main(args)  # nobody trusted
	assert 'frequency="11595000"' in out.read_text() and "## Proposals from receivers (1)" in (tmp_path / "r.md").read_text()
	meta["scanned"] = "2020-01-01"
	(tmp_path / "tester2" / "box.json").write_text(json.dumps(meta))
	cli.main(args + ["--trusted", str(trusted)])
	assert 'frequency="11595000"' in out.read_text()
	os.remove(tmp_path / "tester2" / "box.json")  # no description: no date, not counted
	cli.main(args + ["--trusted", str(trusted)])
	assert 'frequency="11595000"' in out.read_text()


def test_lines_with_very_different_symbol_rates_are_not_one_transponder():
	"""11000.0 H 2000 kS/s (LyngSat) and 11001.5 H 30000 kS/s (KingOfSat) were one transponder, confirmed by two
	sources that agree on nothing. Now two lines, neither in the output."""
	o = [obs("lyngsat", 11000000, sr=2000000, pol=0), obs("kingofsat", 11001500, sr=30000000, pol=0)]
	result = combine(o, Config(weights=LISTS, min_sources=99, single_source_weight=2))
	assert len(result.clusters) == 2 and not any(c.included for c in result.clusters)
	# A narrow carrier: the tolerance follows its bandwidth (half of symbol rate x 1.35), not the 2 MHz of the band.
	o = [obs("lyngsat", 11000000, sr=1000000), obs("kingofsat", 11001000, sr=1100000)]
	assert len(combine(o, Config(weights=LISTS, min_sources=99, single_source_weight=2)).clusters) == 2
	# Usual rounding still matches: 27500 against 27500, 1.5 MHz apart; 22000 against 23000 (28.2E).
	o = [obs("lyngsat", 11000000), obs("kingofsat", 11001500)]
	assert len(combine(o, Config(weights=LISTS)).clusters) == 1
	o = [obs("lyngsat", 11595000, sr=30000000), obs("kingofsat", 11597000, sr=23000000)]
	assert len(combine(o, Config(weights=LISTS)).clusters) == 1
