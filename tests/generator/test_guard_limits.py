"""The limits that hold back a wrong list, each just at and just past its value. The values are written out here on
purpose: a limit that is changed by accident then fails a test."""
import sys
from datetime import date
from pathlib import Path

import pytest

from dvbgen import deliveries, retention
from dvbgen.combine import Config
from dvbgen.formats import networkxml
from dvbgen.model import AtscTransponder, Network, Observation, Satellite, Transponder
from dvbgen.official import guard, network_feed

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "checks"))
import previous  # noqa: E402


def cable(count, start=0, symbol_rate=6900000):
	"""count lines of one provider, every one on a frequency of its own."""
	return [network_feed.Line("cable", "XX-a", "A", {"frequency": 100000 + n * 5000, "symbol_rate": symbol_rate})
		for n in range(start, start + count)]


def counts(transponders, networks=20):
	return {"transponders": transponders, "networks": networks}


def test_a_feed_may_grow_by_a_quarter():
	assert guard.compare(counts(125), counts(100)) == ""
	assert "126 transponders instead of 100" in guard.compare(counts(126), counts(100))
	assert guard.compare(counts(100, 25), counts(100, 20)) == ""
	assert "26 networks instead of 20" in guard.compare(counts(100, 26), counts(100, 20))
	assert "more than 25% more" in guard.check("f", cable(126), cable(100))


@pytest.mark.parametrize("make, text", [
	(lambda n: cable(100 - n), "are gone"),
	(lambda n: cable(100 + n), "new transponders"),
	(lambda n: cable(100 - n) + cable(n, 100 - n, symbol_rate=5000000), "have other values")])
def test_a_tenth_of_a_feed_may_go_come_or_change(make, text):
	assert guard.check("f", make(10), cable(100)) == ""
	assert text in guard.check("f", make(11), cable(100))


def test_a_line_loses_half_its_weight_in_a_year():
	config = Config(today=date(2026, 12, 1))

	def age(updated):
		return config.age(Observation("source", 192, "Astra", Transponder(11229000, 0, 22000000), updated=updated))
	assert age("2026-12-01") == 1.0 and age(None) == 1.0
	assert age("2025-12-01") == 0.5
	assert age("2024-12-01") == pytest.approx(0.25, abs=0.001)


def test_a_missing_transponder_leaves_on_the_third_day():
	stays, leaves = Transponder(11229000, 0, 22000000), Transponder(11244000, 1, 27500000)
	old, new, state = [Satellite(192, "Astra", 1, [stays, leaves])], [Satellite(192, "Astra", 1, [stays])], None
	kept = []
	for day in (1, 2, 3):
		out, state, _, _ = retention.apply(old, new, state, today=date(2026, 12, day))
		kept.append(leaves in out[0].transponders)
	assert kept == [True, True, False]


@pytest.mark.parametrize("lists, lines, code", [(15, 4, 0), (14, 5, 1), (20, 3, 0), (20, 2, 1)])
def test_a_quarter_of_the_lists_or_transponders_may_leave_a_list_receivers_do_not_install(tmp_path, lists, lines, code):
	"""The previous version has 20 lists of 4 transponders; 14 lists of 5 have 70 of the 80 transponders left."""
	def write(name, lists, lines):
		path = tmp_path / name
		path.write_text(networkxml.format_atsc([Network(f"US-{i}", f"List {i}", "USA", 1,
			[AtscTransponder(57000000 + 6000000 * n, 6) for n in range(lines)]) for i in range(lists)]), encoding="utf-8")
		return str(path)
	old, new = write("old.xml", 20, 4), write("new.xml", lists, lines)
	said = []
	assert previous.check_other([new, old], deliveries.get("atsc"), lambda level, text: said.append(text), False) == code
	assert bool(said) == bool(code)
