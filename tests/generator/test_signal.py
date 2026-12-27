"""Signal values of receiver scans (dvbgen/signal.py): the margin table, reading description format 2, the weight of a
lock by its margin, "not seen" only with a good lock next to it, and the reception file per country and dish band."""
import json
from datetime import date

import pytest

from dvbgen import signal
from dvbgen.combine import Config, combine, unseen_by_receivers
from dvbgen.model import Observation, Transponder
from dvbgen.sources import lamedb


def tp(freq=11700000, pol=0, sr=27500000, fec=3, system=1, modulation=2, **kw):
	return Transponder(frequency=freq, polarization=pol, symbol_rate=sr, fec_inner=fec, system=system, modulation=modulation, **kw)


def obs(source, freq, sr=27500000, pol=0, position=192, **kw):
	return Observation(source, position, "19.2E", tp(freq, pol, sr, **kw))


def scan(entries, dishes=None, region="NL"):
	s = signal.Scan([signal.Entry(*e[:5], snr=e[5] if len(e) > 5 else None) for e in entries],
		dishes if dishes is not None else {192: "75-80"}, region)
	return s


def with_signal(observations, entries, dishes=None, region="NL"):
	return signal.attach(observations, scan(entries, dishes, region))


# --- the table of the SNR a carrier needs -----------------------------------------------------------------------------

def test_required_snr_follows_the_standards():
	assert signal.required_snr(tp(system=1, modulation=2, fec=2)) == 6.62  # DVB-S2 8PSK 2/3, EN 302 307-1 table 13
	assert signal.required_snr(tp(system=1, modulation=1, fec=9)) == 6.42  # QPSK 9/10
	assert signal.required_snr(tp(system=1, modulation=5, fec=9)) == 16.05  # 32APSK 9/10
	assert signal.required_snr(tp(system=0, modulation=1, fec=3)) == pytest.approx(6.91, abs=0.01)  # DVB-S QPSK 3/4
	assert signal.required_snr(tp(system=0, modulation=0, fec=1)) == pytest.approx(4.15, abs=0.01)  # auto = QPSK
	assert signal.required_snr(tp(system=1, modulation=2, fec=0)) is None  # FEC auto: unknown
	assert signal.required_snr(tp(system=1, modulation=2, fec=1)) is None  # 8PSK 1/2 does not exist


def test_margin():
	assert signal.margin(tp(system=1, modulation=2, fec=2), 10.0) == 3.4
	assert signal.margin(tp(fec=0), 10.0) is None
	assert signal.margin(tp(), None) is None


def test_lnb_band():
	assert signal.lnb_band(10714000) == "Ku-low" and signal.lnb_band(11720000) == "Ku-high"
	assert signal.lnb_band(3700000) == "C" and signal.lnb_band(19700000) == "Ka"


# --- reading the description ------------------------------------------------------------------------------------------

def meta(**kw):
	d = {"name": "box", "contributor": "anna", "region": "NL", "positions": [192], "scanned": "2026-12-17", "tool": "plugin",
		"format": 2, "version": "1.1", "dishes": [{"size": "75-80", "positions": [192]}],
		"signal": [{"pos": 192, "freq": 11700000, "pol": 0, "sr": 27500000, "lock": 1, "snr": 12.5, "sig": 70, "ber": 0},
			{"pos": 192, "freq": 11720000, "pol": 0, "sr": 27500000, "lock": 0, "sig": 20}]}
	d.update(kw)
	return d


def test_format_1_and_a_scan_without_signal_have_no_signal_values():
	assert signal.read(meta(format=1)) is None
	assert signal.read(meta(signal=[])) is None
	m = meta()
	del m["signal"]
	assert signal.read(m) is None


def test_read_format_2():
	s = signal.read(meta())
	assert s.region == "NL" and s.dish(192) == "75-80" and s.dish(130) == "unknown"
	assert [(e.frequency, e.locked, e.snr, e.strength) for e in s.entries] == [(11700000, True, 12.5, 70), (11720000, False, None, 20)]


def test_fine_values_are_read_coarse():
	"""The pull request check only lets coarse values in; a finer one is rounded as the plugin rounds."""
	s = signal.read(meta(signal=[{"pos": 192, "freq": 11700000, "pol": 0, "sr": 27500000, "lock": 1, "snr": 12.3, "sig": 68}]))
	assert (s.entries[0].snr, s.entries[0].strength) == (12.5, 70)


def test_unreadable_entries_are_skipped():
	s = signal.read(meta(signal=[{"pos": 192, "freq": "x", "pol": 0, "sr": 1, "lock": 1}, {"pos": 192, "freq": 11700000,
		"pol": 0, "sr": 27500000, "lock": True}, {"pos": 192, "freq": 11700000, "pol": 0, "sr": 27500000, "lock": 1, "snr": 99}]))
	assert len(s.entries) == 1 and s.entries[0].snr is None  # an SNR of 99 dB is no reading


def test_attach_from_a_receiver_upload(tmp_path):
	(tmp_path / "box.lamedb5").write_text("eDVB services /5/\n# Transponders\n"
		"t:00c00000:0001:0001,s:11700000:27500000:0:2:192:2:0:1:2:0:2\n", encoding="utf-8")
	(tmp_path / "box.json").write_text(json.dumps(meta()), encoding="utf-8")
	found = lamedb.observations(str(tmp_path / "box.lamedb5"), "anna/box")
	signal.attach(found, signal.read(lamedb.description(str(tmp_path / "box.lamedb5"))))
	assert found[0].signal.margin == round(12.5 - 6.62, 1)  # 8PSK 2/3


# --- the weight of a lock by its margin ------------------------------------------------------------------------------

GROUPS = {"anna/a": "receivers", "bob/b": "receivers"}


def cfg(**kw):
	return Config(weights={"anna/a": 3.0, "bob/b": 3.0, "lyngsat": 1.5, "list-a": 1.5}, groups=GROUPS, **kw)


def test_without_signal_values_nothing_changes():
	o = [obs("lyngsat", 11700000), obs("anna/a", 11700000, sr=30000000)]
	c = combine(o, cfg(trusted={"anna"})).clusters[0]
	assert c.transponder.symbol_rate == 30000000  # 3 against 1.5


def test_a_lock_on_the_edge_weighs_half():
	o = with_signal([obs("anna/a", 11700000, sr=30000000, fec=2)], [(192, 11700000, 0, 30000000, True, 7.0)])  # margin 0.4
	assert o[0].signal.margin == 0.4
	c = combine([obs("lyngsat", 11700000), obs("list-a", 11700000)] + o, cfg(trusted={"anna"})).clusters[0]
	assert c.transponder.symbol_rate == 27500000  # 1.5 against 3 (1.5 + 1.5)
	votes = {v.value: v.weight for v in c.conflicts["symbol_rate"]}
	assert votes[30000000] == 1.5


def test_a_lock_with_a_good_margin_weighs_full():
	o = with_signal([obs("anna/a", 11700000, sr=30000000, fec=2)], [(192, 11700000, 0, 30000000, True, 12.0)])
	c = combine([obs("lyngsat", 11700000)] + o, cfg(trusted={"anna"})).clusters[0]
	assert c.transponder.symbol_rate == 30000000


def test_a_lock_below_the_snr_needed_is_only_a_proposal():
	good = [12100000, 12200000, 12300000]  # most locks fit: the SNR readings of the scan are usable
	o = with_signal([obs("anna/a", 11700000, sr=30000000, fec=2)] + [obs("anna/a", f, fec=2) for f in good],
		[(192, 11700000, 0, 30000000, True, 5.0)] + [(192, f, 0, 27500000, True, 12.0) for f in good])
	c = combine([obs("lyngsat", 11700000)] + o, cfg(trusted={"anna"})).clusters
	first = next(x for x in c if x.transponder.frequency == 11700000)
	assert first.transponder.symbol_rate == 27500000
	assert first.proposals["symbol_rate"][0].value == 30000000


def test_an_account_with_only_locks_below_the_snr_needed_does_not_add_a_transponder():
	good = [12100000, 12200000, 12300000]
	a = with_signal([obs("anna/a", 12999000, fec=2)] + [obs("anna/a", f, fec=2) for f in good],
		[(192, 12999000, 0, 27500000, True, 5.0)] + [(192, f, 0, 27500000, True, 12.0) for f in good])
	b = [obs("bob/b", 12999000, fec=2)]
	c = next(c for c in combine(a + b, cfg(min_sources=99, single_source_weight=2)).clusters if c.transponder.frequency == 12999000)
	assert not c.included
	c = next(c for c in combine([obs("anna/a", 12999000, fec=2)] + b, cfg(min_sources=99, single_source_weight=2)).clusters)
	assert c.included  # the same without signal values: two accounts


def test_signal_values_never_raise_the_weight():
	"""Fake signal values (an excellent margin) of one account that is not trusted still change nothing."""
	o = with_signal([obs("mallory/a", 11700000, sr=30000000, fec=2)], [(192, 11700000, 0, 30000000, True, 40.0)])
	config = Config(weights={"mallory/a": 3.0, "lyngsat": 1.5}, groups={"mallory/a": "receivers"})
	c = combine([obs("lyngsat", 11700000)] + o, config).clusters[0]
	assert c.transponder.symbol_rate == 27500000
	assert signal.factor(o[0], config) == 1.0


def test_a_scan_whose_snr_does_not_fit_is_read_as_without_signal_values():
	o = with_signal([obs("anna/a", f, fec=2) for f in (11700000, 11800000, 11900000)],
		[(192, 11700000, 0, 27500000, True, 3.0), (192, 11800000, 0, 27500000, True, 2.0), (192, 11900000, 0, 27500000, True, 9.0)])
	assert o[0].signal.scan.uncalibrated
	assert signal.factor(o[0], cfg()) == 1.0


def test_the_edge_is_configurable():
	o = with_signal([obs("anna/a", 11700000, fec=2)], [(192, 11700000, 0, 27500000, True, 8.0)])  # margin 1.4
	assert signal.factor(o[0], cfg()) == 1.0
	assert signal.factor(o[0], cfg(signal_edge_db=2.0, signal_edge_factor=0.25)) == 0.25


# --- "not seen" only with a good lock next to it ---------------------------------------------------------------------

def unseen(receiver_obs, line_freq=11720000, pol=0, **kw):
	"""The LyngSat line line_freq is replaced by the 1.5 MHz higher frequency of the others; does it count as not seen?"""
	o = [obs("lyngsat", line_freq, pol=pol)] + [obs(s, line_freq + 1500, pol=pol) for s in ("list-a", "kingofsat", "list-b")]
	config = cfg(**kw)
	config.weights.update({"kingofsat": 1.0, "list-b": 1.0})
	result = combine(o + receiver_obs, config)
	return unseen_by_receivers(result.clusters, config)


def test_without_signal_values_not_seen_counts_as_before():
	assert len(unseen([obs("anna/a", 11500000)])) == 1


def test_not_seen_counts_with_a_good_lock_on_the_same_position_polarisation_and_band():
	o = with_signal([obs("anna/a", 11800000, fec=2)], [(192, 11800000, 0, 27500000, True, 12.0)])
	assert len(unseen(o)) == 1


def test_not_seen_does_not_count_without_a_good_lock_next_to_it():
	weak = with_signal([obs("anna/a", 11800000, fec=2)], [(192, 11800000, 0, 27500000, True, 8.0)])  # margin 1.4 < 3
	assert unseen(weak) == []
	other_pol = with_signal([obs("anna/a", 11800000, pol=1, fec=2)], [(192, 11800000, 1, 27500000, True, 14.0)])
	assert unseen(other_pol) == []
	other_band = with_signal([obs("anna/a", 11500000, fec=2)], [(192, 11500000, 0, 27500000, True, 14.0)])  # Ku low
	assert unseen(other_band) == []


def test_not_seen_margin_is_configurable():
	weak = with_signal([obs("anna/a", 11800000, fec=2)], [(192, 11800000, 0, 27500000, True, 8.0)])
	assert len(unseen(weak, absence_margin_db=1.0)) == 1


# --- the reception file ----------------------------------------------------------------------------------------------

def reception_run(accounts, dish="75-80", region="NL", snr=12.0):
	o = [obs("lyngsat", 11700000, fec=2), obs("list-a", 11700000, fec=2)]
	groups, weights = {}, {"lyngsat": 1.5, "list-a": 1.5}
	for i, name in enumerate(accounts):
		source = f"{name}/box{i}"
		groups[source], weights[source] = "receivers", 3.0
		o += with_signal([obs(source, 11700000, fec=2)], [(192, 11700000, 0, 27500000, True, snr + i)], {192: dish}, region)
	config = Config(weights=weights, groups=groups)
	result = combine(o, config)
	return signal.reception(result.clusters, config, "2026-12-17")


def test_reception_needs_three_accounts_per_cell():
	assert reception_run(["anna", "bob"])["cells"] == []
	assert reception_run(["anna", "anna", "bob"])["cells"] == []  # three boxes, two accounts
	cells = reception_run(["anna", "bob", "carl"])["cells"]
	assert cells == [{"position": 192, "frequency": 11700, "polarization": "H", "symbol_rate": 27500, "country": "NL",
		"dish": "65-80 cm", "accounts": 3, "boxes": 3, "locked": 3, "median_margin_db": 6.5}]


def test_reception_has_nothing_per_box():
	data = reception_run(["anna", "bob", "carl"])
	text = json.dumps(data)
	assert "anna" not in text and "/box" not in text and "scanned" not in text and "2026-12-17" in text  # only the run date


def test_reception_leaves_out_an_unknown_dish():
	assert reception_run(["anna", "bob", "carl"], dish="unknown")["cells"] == []


def test_reception_markdown():
	text = signal.reception_markdown(reception_run(["anna", "bob", "carl"]))
	assert "| NL | 65-80 cm | 1 | 19.2E Ku (192) |" in text
	assert "No cell" in signal.reception_markdown(reception_run(["anna"]))


# --- the command line ------------------------------------------------------------------------------------------------

LINE = "t:00c00000:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:2:0:2\n"  # DVB-S2 8PSK 2/3


def receiver(folder, account, snr, fmt=2):
	path = folder / account
	path.mkdir()
	(path / "box.lamedb5").write_text("eDVB services /5/\n" + LINE, encoding="utf-8")
	m = {"name": "box", "contributor": account, "region": "NL", "positions": [192], "scanned": date.today().isoformat(), "tool": "plugin",
		"format": fmt, "version": "1.1"}
	if fmt == 2:
		m["dishes"] = [{"size": "60", "positions": [192]}]
		m["signal"] = [{"pos": 192, "freq": 11229000, "pol": 1, "sr": 22000000, "lock": 1, "snr": snr}]
	(path / "box.json").write_text(json.dumps(m), encoding="utf-8")
	return f"lamedb:{account}/box={path / 'box.lamedb5'}:3"


def run_combine(tmp_path, fmt):
	from dvbgen.__main__ import main
	sources = [receiver(tmp_path, a, snr, fmt) for a, snr in (("anna", 10.0), ("bob", 11.0), ("carl", 12.0))]
	argv = ["combine", "--min-sources", "99", "--single-source-weight", "2", "--out", str(tmp_path / "s.xml"),
		"--report", str(tmp_path / "r.md"), "--reception", str(tmp_path / "satellites-reception.json")]
	for s in sources:
		argv += ["--source", s]
	assert main(argv) == 0
	return (json.loads((tmp_path / "satellites-reception.json").read_text()), (tmp_path / "r.md").read_text(),
		(tmp_path / "s.xml").read_text(), (tmp_path / "satellites-reception.md").read_text())


def test_command_line_writes_the_reception_file_and_the_report_section(tmp_path):
	data, report_text, xml, md = run_combine(tmp_path, 2)
	assert [(c["country"], c["dish"], c["accounts"], c["median_margin_db"]) for c in data["cells"]] == [("NL", "up to 60 cm", 3, 4.5)]
	assert "## Signal values of receiver scans" in report_text and "11229000" in xml
	assert "| NL | up to 60 cm | 1 | 19.2E Ku (192) |" in md


def test_command_line_without_signal_values(tmp_path):
	data, report_text, xml, _ = run_combine(tmp_path, 1)
	assert data["cells"] == [] and "Signal values of receiver scans" not in report_text and "11229000" in xml
