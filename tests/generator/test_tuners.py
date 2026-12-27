"""Tuner types that find the modulation and system themselves (dvbgen/tuners.py): their locks weigh less in the vote on
those fields, and nothing else changes."""
import json
from datetime import date

import pytest

from dvbgen import signal, tuners
from dvbgen.__main__ import main
from dvbgen.combine import Config, combine
from dvbgen.model import Observation, Transponder

AVL = "Vuplus DVB-S NIM(AVL6222)"
FBC = "Vuplus DVB-S NIM(7376 FBC)"


def obs(source, fec=3, tuner=None, freq=11700000, sr=27500000, mod=2, **kw):
	o = Observation(source, 192, "Astra", Transponder(frequency=freq, polarization=0, symbol_rate=sr, fec_inner=fec, system=1,
		modulation=mod), **kw)
	o.searched = tuners.searched(tuner)
	return o


def config(**kw):
	kw.setdefault("trusted", {"anna"})
	return Config(weights={"lyngsat": 1.5, "kingofsat": 1.0, "anna/a": 3.0, "anna/b": 3.0, "bob/a": 3.0, "carl/a": 3.0},
		min_sources=99, single_source_weight=2, groups={s: "receivers" for s in ("anna/a", "anna/b", "bob/a", "carl/a")}, **kw)


def only(result):
	assert len(result.clusters) == 1
	return result.clusters[0]


def test_types_are_found_by_the_chip_in_the_name():
	assert tuners.searched(AVL) == tuners.searched("avl6222") == ("system", "modulation")
	for name in (FBC, "AVL62220", "", None, 6222, "AVL6222\n", "x" * 41):
		assert tuners.searched(name) == ()
	assert tuners.valid(AVL) and not tuners.valid("a<b>") and not tuners.valid(["AVL6222"])


def test_a_searching_tuner_does_not_outvote_a_source_on_the_modulation():
	assert only(combine([obs("anna/a", mod=1, tuner=FBC), obs("lyngsat")], config())).transponder.modulation == 1
	for other in ("lyngsat", "kingofsat"):
		c = only(combine([obs("anna/a", mod=1, tuner=AVL), obs(other)], config()))
		assert c.transponder.modulation == 2 and c.conflicts["modulation"][1].weight == 0.75


def test_the_fec_it_measures_counts_in_full():
	"""AVL6222 reports the real FEC after a lock with a wrong one."""
	c = only(combine([obs("anna/a", fec=4, tuner=AVL), obs("lyngsat", fec=3), obs("kingofsat", fec=3)], config()))
	assert c.transponder.fec_inner == 4 and c.conflicts["fec_inner"][0].weight == 3.0


def test_the_lock_confirms_the_transponder_as_before():
	c = only(combine([obs("anna/a", tuner=AVL), obs("kingofsat")], config()))
	assert c.included and c.reason == "2 sources, weight 4"
	# the symbol rate is not one of the fields it finds itself
	c = only(combine([obs("anna/a", tuner=AVL, sr=30000000), obs("lyngsat")], config()))
	assert c.transponder.symbol_rate == 30000000


def test_within_an_account_a_strict_tuner_decides():
	c = only(combine([obs("anna/a", mod=1, tuner=AVL), obs("anna/b", mod=4, tuner=FBC), obs("lyngsat")], config()))
	assert c.transponder.modulation == 4 and c.provenance["modulation"] == ["anna/b"]
	c = only(combine([obs("anna/a", tuner=AVL), obs("anna/b", tuner=FBC)], config()))
	assert c.provenance["modulation"] == ["anna/a", "anna/b"]


def test_accounts_that_are_not_trusted():
	c = only(combine([obs("bob/a", mod=1, tuner=AVL), obs("carl/a", mod=1, tuner=AVL), obs("kingofsat")], config()))
	assert c.transponder.modulation == 2 and c.conflicts["modulation"][1].weight == 0.5  # 2 of 3 accounts, a quarter


def description(**kw):
	d = {"format": 2, "scanned": date.today().isoformat(), "region": "NL", "dishes": [{"size": "75-80", "positions": [192]}],
		"signal": [{"pos": 192, "freq": 11700000, "pol": 0, "sr": 27500000, "lock": 1, "snr": 5.0},
			{"pos": 192, "freq": 11720000, "pol": 0, "sr": 27500000, "lock": 1, "snr": 12.0}]}
	d.update(kw)
	return d


def attached(meta):
	found = [obs("anna/a"), obs("anna/a", freq=11720000)]
	return signal.attach(found, signal.read(meta), meta.get("tuner"))


def test_the_tuner_of_a_lock_goes_before_that_of_the_scan():
	meta = description(tuner=AVL)
	meta["signal"][1]["tuner"] = FBC
	first, second = attached(meta)
	assert first.searched and not second.searched
	# 5.0 dB is less than 8PSK 3/4 needs (7.91): no vote. Of a searching tuner the modulation, so the need, is not known.
	assert first.signal.entry.margin is None and signal.factor(first, Config()) == 1.0
	assert second.signal.margin == pytest.approx(4.1)


def test_a_scan_without_a_tuner_is_read_as_before():
	first, second = attached(description())
	assert first.searched == second.searched == () and first.signal.entry.margin == pytest.approx(-2.9)
	meta = description()
	meta["signal"][0]["tuner"] = "<b>"  # not a name: left out by the generator, refused by the pull request check
	assert attached(meta)[0].searched == ()


def test_command_line_reads_it_from_the_description(tmp_path):
	from dvbgen import feed
	folder = tmp_path / "anna"
	folder.mkdir()
	(folder / "box.lamedb5").write_text("eDVB services /5/\nt:00c00000:03ea:0001,s:11700000:27500000:0:3:192:2:0:1:1:0:2\n")
	(folder / "account.json").write_text('{"id": 5, "login": "anna"}')
	(tmp_path / "trusted.json").write_text('{"accounts": [{"id": 5, "login": "anna"}]}')
	feed.write(str(tmp_path / "kingofsat.json"), [obs("kingofsat")], "kingofsat", "2026-12-22")
	for tuner, modulation in ((None, 1), (FBC, 1), (AVL, 2)):
		about = {"format": 2, "scanned": date.today().isoformat(), "region": "NL", "dishes": [{"size": "60", "positions": [192]}]}
		if tuner:
			about["tuner"] = tuner
		(folder / "box.json").write_text(json.dumps(about))  # no signal values: a full scan
		assert main(["combine", "--min-sources", "99", "--single-source-weight", "2", "--trusted", str(tmp_path / "trusted.json"),
			"--source", f"observations:kingofsat={tmp_path}/kingofsat.json:1", "--source", f"lamedb:anna/box={folder}/box.lamedb5:3",
			"--out", str(tmp_path / "out.xml")]) == 0
		assert f'modulation="{modulation}"' in (tmp_path / "out.xml").read_text(), tuner
