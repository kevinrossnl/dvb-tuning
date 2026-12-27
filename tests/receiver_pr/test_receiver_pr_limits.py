"""The limits of a receiver scan (scripts/checks/receiver_pr.py), each just at and just past its value, with the values
written out, so that a limit that is changed by accident fails a test."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "checks"))
import receiver_pr  # noqa: E402

HEAD = "eDVB services /5/\n"


def transponders(count, sr=22000000):
	return [f"t:00c00000:{n + 1:04x}:0001,s:{11000000 + n * 100}:{sr}:1:2:192:2:0:1:2:0:2" for n in range(count)]


def file_problems(lines):
	problems = []
	receiver_pr.check_lamedb((HEAD + "\n".join(lines) + "\n").encode(), problems)
	return problems


def test_at_most_5000_transponders():
	assert not [p for p in file_problems(transponders(5000)) if "more than" in p]
	assert "5001 transponders, more than 5000" in file_problems(transponders(5001))


def test_at_most_20000_services():
	# 50 transponders with 400 services each: below the limit per transponder
	services = [f's:{n % 400 + 1:04x}:00c00000:{n // 400 + 1:04x}:0001:1:0:0,"TV"' for n in range(20001)]
	lines = transponders(51)
	assert not [p for p in file_problems(lines + services[:20000]) if "more than" in p]
	assert "20001 services, more than 20000" in file_problems(lines + services)


def description(dishes=1, signal=0):
	meta = {"format": 2, "dishes": [{"size": "75-80", "positions": [192 + n]} for n in range(dishes)]}
	if signal:
		meta["signal"] = [{"pos": 192, "freq": 11229000, "pol": 0, "sr": 22000000, "lock": 1}] * signal
	problems = []
	receiver_pr.check_dishes(meta, problems)
	return problems


def test_at_most_16_dishes():
	assert description(dishes=16) == []
	assert any("1 to 16 dishes" in p for p in description(dishes=17))


def test_at_most_10000_signal_values():
	assert description(signal=10000) == []
	assert any("1 to 10000 tuned transponders" in p for p in description(signal=10001))


@pytest.mark.parametrize("changed, reviewed", [(20, False), (21, True)])
def test_a_scan_with_more_than_half_of_its_lines_changed_is_reviewed(changed, reviewed):
	new = transponders(40, sr=27500000)[:changed] + transponders(40)[changed:]
	assert bool(receiver_pr.count_reasons(transponders(40), new)) == reviewed
