"""When a transponder leaves satellites.xml (dvbgen/retention.py, scripts/satellites/keep_missing.py)."""
import json
import shutil
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

from dvbgen import retention
from dvbgen.formats import satxml
from dvbgen.model import Satellite, Transponder

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_compare import ct_inputs, run, sample_satellites, workdir  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
A, B = Transponder(11229000, 0, 22000000), Transponder(11244000, 1, 27500000)
DAY = date(2026, 12, 13)


def sats(*tps, position=192, name="19.2E Astra"):
	return [Satellite(position, name, 1, list(tps))]


def freqs(satellites):
	return [(s.position, t.frequency) for s in satellites for t in s.transponders]


def test_missing_transponder_is_kept_until_its_days_are_over():
	state = None
	for n in range(1, 3):  # day 1 and 2: kept
		out, state, kept, removed = retention.apply(sats(A, B), sats(A), state, 3, DAY + timedelta(days=n - 1))
		assert freqs(out) == [(192, 11229000), (192, 11244000)] and kept[0]["days"] == n and not removed
	out, state, kept, removed = retention.apply(sats(A, B), sats(A), state, 3, DAY + timedelta(days=2))
	assert freqs(out) == [(192, 11229000)] and not kept and removed[0]["transponder"] == "11244 V"
	assert state["missing"] == []


def test_a_day_counts_once_and_a_return_resets_the_count():
	_, state, _, _ = retention.apply(sats(A, B), sats(A), None, 2, DAY)
	_, state, kept, _ = retention.apply(sats(A, B), sats(A), state, 2, DAY)  # second run on the same day
	assert kept[0]["days"] == 1
	_, state, _, _ = retention.apply(sats(A, B), sats(A, B), state, 2, DAY + timedelta(days=1))  # back
	assert state["missing"] == []
	_, _, kept, removed = retention.apply(sats(A, B), sats(A), state, 2, DAY + timedelta(days=2))
	assert kept[0]["days"] == 1 and not removed


def test_small_frequency_shift_is_not_missing_and_a_satellite_is_kept_with_its_name():
	moved = Transponder(11230000, 0, 22000000)
	out, _, kept, _ = retention.apply(sats(A), sats(moved), None, 3, DAY)
	assert freqs(out) == [(192, 11230000)] and not kept
	# The whole satellite is missing: it stays, with its name, until its last transponder leaves.
	out, _, kept, _ = retention.apply(sats(A) + sats(B, position=130, name="13.0E Hot Bird"), sats(A), None, 3, DAY)
	assert [(s.position, s.name) for s in out] == [(130, "13.0E Hot Bird"), (192, "19.2E Astra")]


def test_days_one_removes_at_once_and_first_run_keeps_nothing():
	out, _, kept, removed = retention.apply(sats(A, B), sats(A), None, 1, DAY)
	assert freqs(out) == [(192, 11229000)] and len(removed) == 1
	out, _, kept, _ = retention.apply([], sats(A), None, 3, DAY)
	assert freqs(out) == [(192, 11229000)] and not kept


def test_markdown_blocks():
	kept = [{"position": 192, "satellite": "Astra <x>", "transponder": "11244 V", "days": 1}]
	text = retention.changes_markdown(kept, 3)
	assert "Kept for now: 1 transponders" in text and "&lt;x&gt;" in text and "(day 1 of 3)" in text
	assert retention.changes_markdown([], 3) == ""
	assert "## Kept for now (1)" in "\n".join(retention.report_markdown(kept, [], 3))


def test_compare_keeps_a_transponder_that_left(tmp_path):
	"""The previous output has a transponder no source has any more: it is kept, listed, and in satellites-retention.json."""
	work = workdir(tmp_path)
	sample_satellites(work)
	run(work)
	previous = satxml.read(str(work / "out" / "satellites.xml"))
	astra = next(s for s in previous if s.position == 192)
	astra.transponders.append(Transponder(12345000, 1, 27500000, 3, 1, 2))
	(work / "open" / "previous.xml").write_text(satxml.format(previous))
	report = run(work, REMOVE_AFTER_DAYS="2")
	out = satxml.read(str(work / "out" / "satellites.xml"))
	assert 12345000 in [t.frequency for s in out if s.position == 192 for t in s.transponders]
	assert "## Kept for now (1)" in report
	assert "Kept for now: 1 transponders" in (work / "out" / "CHANGES.md").read_text()
	data = json.loads((work / "out" / "satellites-changes.json").read_text())
	assert not (work / "out" / "changes.json").exists()  # no copy under the name of before
	assert data["kept"] == 1 and data["remove_after_days"] == 2 and data["counts"]["removed_transponders"] == 0
	state = json.loads((work / "out" / "satellites-retention.json").read_text())
	assert len(state["missing"]) == 1 and len(state["missing"][0]["days"]) == 1
	prov = json.loads((work / "out" / "satellites-provenance.json").read_text())
	assert any(p.get("kept_days") == 1 and p["transponder"] == "12345 V" for p in prov)
	# The next day it is missing for the second day: removed, and CHANGES.md says so.
	state["missing"][0]["days"] = ["2000-01-01"]
	(work / "open" / "satellites-retention.json").write_text(json.dumps(state))
	run(work, REMOVE_AFTER_DAYS="2")
	out = satxml.read(str(work / "out" / "satellites.xml"))
	assert 12345000 not in [t.frequency for s in out for t in s.transponders]
	changes = (work / "out" / "CHANGES.md").read_text()
	assert "- Removed: 12345 V (DVB-S2, 27500). No source lists it any more.\n" in changes


def test_a_results_run_keeps_a_transponder_three_days_when_nothing_is_set(tmp_path):
	work = workdir(tmp_path)
	ct_inputs(work)
	run(work, REMOVE_AFTER_DAYS="")
	for name in ("satellites", "cables", "terrestrial"):
		state = json.loads((work / "out" / f"{name}-retention.json").read_text())
		assert state["remove_after_days"] == 3, name


def test_command_line_usage():
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "satellites" / "keep_missing.py")], capture_output=True, text=True)
	assert r.returncode == 2


def test_without_the_state_of_before_the_days_start_again_and_nothing_leaves():
	"""A results branch without state/ (the first run with it, or a state that was lost): a line on its last day gets all
	its days again, never fewer."""
	prev, new = sats(A, B), sats(A)
	state = {"missing": [{"position": 192, "satellite": "Astra", "transponder": vars(B), "days": ["2026-12-22", "2026-12-23"]}]}
	assert retention.apply(prev, new, state, 3, date(2026, 12, 24))[3]  # its last day: removed
	for days in range(1, 4):
		out, state, kept, removed = retention.apply(prev, new, None if days == 1 else state, 3, DAY + timedelta(days=days - 1))
		assert (len(kept), len(removed)) == ((1, 0) if days < 3 else (0, 1))


def test_lines_on_nearly_the_same_frequency_are_paired_one_to_one():
	"""12224 R at 20000 and at 21500 kS/s. One of them left: it stays until day 3 (a remaining neighbour on the
	same frequency used to hide it). Both left: both stay (only the first came back, while both were listed as kept).
	The number of kept lines is the number of lines added back."""
	def r(sr):
		return Transponder(12224000, 3, sr, 3, 1, 2)
	prev = sats(r(20000000), r(21500000))
	for new, gone in ((sats(r(21500000)), 1), (sats(Transponder(12300000, 3, 27500000)), 2)):
		state = None
		for day in range(2):
			out, state, kept, removed = retention.apply(prev, new, state, 3, DAY + timedelta(days=day))
			srs = sorted(t.symbol_rate for s in out for t in s.transponders if t.frequency == 12224000)
			assert srs == [20000000, 21500000] and len(kept) == gone == len(state["missing"]) and not removed, (gone, day)
			assert sum(len(s.transponders) for s in out) == sum(len(s.transponders) for s in new) + len(kept)
		out, state, kept, removed = retention.apply(prev, new, state, 3, DAY + timedelta(days=2))
		assert len(removed) == gone and not kept


def test_a_line_with_a_very_different_symbol_rate_is_another_line():
	"""The symbol-rate rule of the clustering (more than 1.5 times apart: two carriers) also holds here."""
	prev = sats(Transponder(11000000, 0, 2000000))
	out, _, kept, _ = retention.apply(prev, sats(Transponder(11001000, 0, 30000000)), None, 3, DAY)
	assert len(kept) == 1 and len(out[0].transponders) == 2


def test_a_line_does_not_get_the_days_of_its_neighbour():
	"""11700 H is missing for two days when its neighbour 11701 H leaves too: that one starts at day 1, also on the day
	11700 H comes back."""
	a, b = Transponder(11700000, 0, 27500000), Transponder(11701000, 0, 22000000)
	for last, removed_labels in ((sats(A), ["11700 H"]), (sats(a, A), [])):
		prev, state = sats(a, b, A), None
		for day in range(2):
			prev, state, _, _ = retention.apply(prev, sats(b, A), state, 3, DAY + timedelta(days=day))
		_, state, kept, removed = retention.apply(prev, last, state, 3, DAY + timedelta(days=2))
		assert [(k["transponder"], k["days"]) for k in kept] == [("11701 H", 1)]
		assert [r["transponder"] for r in removed] == removed_labels


def test_a_kept_line_that_is_written_differently_keeps_its_days():
	"""The state names a line as it was; the previous output has it with another value (a rule changed in between)."""
	_, state, _, _ = retention.apply(sats(A, B), sats(A), None, 3, DAY)
	other = Transponder(11244000, 1, 27500000, fec_inner=4)
	_, state, kept, _ = retention.apply(sats(A, other), sats(A), state, 3, DAY + timedelta(days=1))
	assert kept[0]["days"] == 2
