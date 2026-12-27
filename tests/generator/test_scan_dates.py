"""A scan date in the future does not escape the 90-day limit: the pull request check refuses a "scanned" more
than a day ahead, and the generator leaves such a scan out as if it had no readable date."""
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from dvbgen.__main__ import receiver_texts
from dvbgen.combine import Config, combine, expired
from dvbgen.model import Observation, Transponder

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "checks"))
import receiver_pr as check_receiver_pr  # noqa: E402

TODAY = date(2026, 12, 18)


def meta(scanned):
	return json.dumps({"name": "vusolo4k", "contributor": "satbox-test", "region": "NL", "dish": "80cm",
		"positions": [192], "scanned": scanned, "tool": "plugin", "format": 1, "version": "1.0"})


def problems(scanned):
	out = []
	check_receiver_pr.check_json(meta(scanned), "vusolo4k", "satbox-test", out, today=TODAY)
	return [p for p in out if "scanned" in p]


def test_the_check_accepts_today_and_tomorrow_and_refuses_later():
	assert problems("2026-12-18") == []
	assert problems("2026-12-19T23:59:00+01:00") == []  # time zones: a day ahead is fine
	assert problems("2026-12-20")
	assert "future" in problems("2027-12-18")[0]


def obs(source, sr):
	return Observation(source, 192, "19.2E", Transponder(frequency=11700000, polarization=0, symbol_rate=sr))


def test_a_scan_dated_in_the_future_is_left_out():
	cfg = Config(weights={"openpli": 1.0, "tester2/a": 3.0}, groups={"tester2/a": "receivers"}, trusted={"tester2"},
		today=TODAY)
	o = [obs("openpli", 22000000), obs("tester2/a", 30000000)]
	for scanned, counts in (("2026-12-19", True), (str(TODAY + timedelta(days=2)), False), ("2027-12-18", False)):
		cfg.scanned = {"tester2/a": scanned}
		assert (expired(o, cfg) == []) is counts, scanned
		assert (combine(o, cfg).clusters[0].transponder.symbol_rate == 30000000) is counts, scanned


def test_the_broadcast_texts_of_a_scan_follow_the_same_rule(tmp_path):
	row = {"type": "s", "pos": 192, "tsid": 1, "onid": 1, "nid": 1, "freq": 11700000, "pol": 0, "sr": 27500000, "fec": 3, "sys": 1, "mod": 2}
	for scanned, counts in (("2026-12-18", 1), ("2026-12-19", 1), ("2026-12-20", 0), ("2099-01-01", 0), ("2026-09-19", 1),
			("2026-09-18", 0), ("", 0)):
		sources = []
		for account in ("tester1", "tester2"):
			(tmp_path / account).mkdir(exist_ok=True)
			(tmp_path / account / "a.lamedb5").write_text("eDVB services /5/\n")
			(tmp_path / account / "a.json").write_text(json.dumps({"scanned": scanned, "si": [row]}))
			sources.append(f"lamedb:{account}/a={tmp_path / account / 'a.lamedb5'}:3")
		assert len(receiver_texts(sources, None, today=TODAY)) == counts, scanned
