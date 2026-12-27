"""The tune test of the setup screen: transponders known to lock first, the result names the tuner."""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
spec = importlib.util.spec_from_file_location("scanlogic_tune", os.path.join(ROOT, "clients", "enigma2", "plugin", "ChannelListsUpdate", "scanlogic.py"))
sl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sl)

SCAN = "eDVB services /5/\nt:00eb0000:0c82:0003,s:11739000:29900000:1:3:235:2:0:1:2:2:2\nt:00eb0000:0001:0003,s:12285000:30000000:1:2:235:2:0\nt:00c00000:03ea:0001,s:11229000:22000000:1:2:192:2:0\n"


def tps(*items):
	return [{"frequency": f * 1000, "polarisation": p, "symbol_rate": 27500000} for f, p in items]


def test_locked_before():
	assert sl.locked_before(235, SCAN) == {(11739, 1), (12285, 1)}
	assert sl.locked_before(192, SCAN) == {(11229, 1)}
	assert sl.locked_before(130, SCAN) == set()
	assert sl.locked_before(235, "") == set()


def test_a_western_position_knows_what_locked_before():
	"""The scan file has west as a negative number, the tuner setup as 3600 minus it."""
	scan = "eDVB services /5/\nt:0ce40000:0001:0001,s:12500000:27500000:1:3:-300:2:0\n"
	assert sl.locked_before(3300, scan) == {(12500, 1)} and sl.locked_before(300, scan) == set()
	chosen = sl.tune_test_transponders(3300, tps((11222, 0), (11300, 0), (11400, 0), (12500, 1)), scan)
	assert [t["frequency"] // 1000 for t in chosen] == [12500, 11222, 11300]


def test_two_carriers_on_one_frequency_are_both_tuned():
	"""A line with another symbol rate or PLS code is another transponder; the same line twice is one."""
	first = (0, 11229000, 22000000, 1, 2, 1, 2, 2, 0, 2, 5, 1, 0)
	lines = [first, first, first[:2] + (27500000,) + first[3:], first[:12] + (8192,), first[:11] + (0, 8192)]
	assert [(t["symbol_rate"], t["pls_mode"], t["pls_code"]) for t in sl.tune_list(192, lines)] == [
		(22000000, 1, 0), (27500000, 1, 0), (22000000, 1, 8192), (22000000, 0, 8192)]


def test_a_position_that_is_no_number_is_left_out():
	assert sl.parse_positions("infE,-infW,nanE,19.2E") == [192]


def test_transponders_that_locked_before_come_first():
	"""Before: the first three of satellites.xml (sorted), which may not be receivable at all with this dish."""
	listed = tps((10714, 0), (10758, 0), (10803, 0), (11739, 1), (12285, 1))
	chosen = sl.tune_test_transponders(235, listed, SCAN)
	assert [t["frequency"] // 1000 for t in chosen] == [11739, 12285, 10714]
	assert [t["frequency"] // 1000 for t in sl.tune_test_transponders(235, listed, "")] == [10714, 10758, 10803]


def test_message_names_the_tuner_and_what_was_tried():
	ok, text = sl.tune_test_message("23.5E", [(2, 11739000, 1, "locked")])
	assert ok and text.startswith("tuner C locked on 11739 V")
	ok, text = sl.tune_test_message("23.5E", [(0, 11739000, 1, "timeout"), (0, 12285000, 1, "failed")])
	assert not ok and "A 11739 V timeout" in text and "A 12285 V failed" in text
	ok, text = sl.tune_test_message("23.5E", [])
	assert not ok and "no free tuner" in text and "live TV is not interrupted" in text


def live(pos=192, freq=11914, pol=0, slot=0):
	return {"orbital_position": pos, "frequency": freq * 1000, "polarization": pol, "tuner_number": slot}


def at(pos, *items):
	out = tps(*items)
	for tp in out:
		tp["orbital_position"] = pos
	return out


def test_band_and_same_cable_signal():
	assert sl.band_name(11699000) == "low" and sl.band_name(11700000) == "high" and sl.band_name(3800000) == "low"
	tp = at(192, (12188, 0))[0]
	assert sl.same_cable_signal(tp, live(192, 11914, 0))  # same position, high band, H
	assert not sl.same_cable_signal(tp, live(192, 11914, 1))  # other polarisation
	assert not sl.same_cable_signal(tp, live(192, 11229, 0))  # other band
	assert not sl.same_cable_signal(tp, live(235, 11914, 0))  # other position
	assert sl.same_cable_signal(tp, None)  # no live TV: anything


def test_shares_cable():
	assert sl.shares_cable("equal") and sl.shares_cable("loopthrough") and sl.shares_cable("satposdepends")
	assert sl.shares_cable("simple", fbc_link=True) and sl.shares_cable("advanced", fbc_with_live=True)
	assert not sl.shares_cable("simple") and not sl.shares_cable("")


def test_plan_on_a_shared_cable_only_tries_what_the_live_tuner_allows():
	"""Box1: one cable, tuner B "equal" to A (FBC). With live TV on 19.2E high band H, B can only receive that."""
	listed = at(192, (11229, 1), (11494, 0), (12188, 0))
	plan, blocked = sl.tune_test_plan([1, 8], listed, live(192, 11914, 0), shared={1})
	assert plan[0] == (1, [listed[2]])  # shared: only 12188 H (high band, H)
	assert plan[1][0] == 8 and plan[1][1][0] == listed[2] and len(plan[1][1]) == 3  # independent: compatible first, then the rest
	assert blocked == []
	other = at(235, (11739, 1))
	plan, blocked = sl.tune_test_plan([1], other, live(192, 11914, 0), shared={1})
	assert plan == [] and blocked == [1]
	plan, blocked = sl.tune_test_plan([1, 2], listed, None, shared={1})  # standby: no live service, no limits
	assert [len(t) for s, t in plan] == [3, 3] and blocked == []


def test_message_when_live_tv_uses_the_cable():
	ok, text = sl.tune_test_message("23.5E", [], live(192, 11914, 0), cable_blocked=True)
	assert not ok and text == "the cable is in use by live TV (19.2E, high band, H); try again in standby"
	ok, text = sl.tune_test_message("23.5E", [(1, 11739000, 1, "timeout")], live(192, 11914, 0), cable_blocked=True)
	assert not ok and text.startswith("no lock on 23.5E (tried: B 11739 V timeout)")  # what was tried, not the cable
	ok, text = sl.tune_test_message("19.2E", [(1, 12188000, 0, "locked")], live(192, 11914, 0), cable_blocked=True)
	assert ok and text.startswith("tuner B locked on 12188 H")
	ok, text = sl.tune_test_message("23.5E", [(1, 11739000, 1, "timeout")])  # in standby: the old message
	assert not ok and text.startswith("no lock on 23.5E")


def test_with_live_tv_on_the_same_band_a_receivable_transponder_is_chosen():
	"""The retest: live TV on 19.2E, a shared tuner. The list was cut to three before the plan, so only 10.7 GHz H
	transponders were left and the shared tuner had nothing it could receive with live TV."""
	listed = at(192, (10729, 0), (10744, 0), (10773, 0), (10788, 1), (11362, 0), (11494, 0), (11954, 0), (12188, 0), (12603, 1))
	tv = live(192, 11954, 0)  # high band, H
	chosen = sl.tune_test_transponders(192, listed, "", live=tv)
	assert [t["frequency"] // 1000 for t in chosen] == [11954, 12188, 10729, 10744, 10773]
	compatible = [t for t in chosen if sl.same_cable_signal(t, tv)]
	assert [t["frequency"] // 1000 for t in compatible] == [11954, 12188]  # the live transponder first
	plan, blocked = sl.tune_test_plan([1], chosen, tv, shared={1})
	assert blocked == [] and [t["frequency"] // 1000 for t in plan[0][1]] == [11954, 12188]
	low = live(192, 11494, 0)  # low band, H: nearest first
	assert [t["frequency"] // 1000 for t in sl.tune_test_transponders(192, listed, "", live=low)][:3] == [11494, 11362, 10773]
	assert len(sl.tune_test_transponders(192, listed, "", live=low)) == 6  # three receivable with live TV, three others
	assert [t["frequency"] // 1000 for t in sl.tune_test_transponders(192, listed, "")] == [10729, 10744, 10773]  # standby


def test_live_tuner_locked_on_the_position_counts():
	"""When no other tuner can tune (the cable or the tuners are taken), the live tuner shows the position is received."""
	tv = dict(live(192, 11954, 0, slot=0), locked=True)
	ok, text = sl.tune_test_message("19.2E", [(1, 11954000, 0, "timeout")], tv, cable_blocked=False)
	assert ok and text == "tuner A (live TV) is locked on 11954 H (19.2E)"
	ok, text = sl.tune_test_message("23.5E", [], tv, cable_blocked=True)  # another position: not proof
	assert not ok and text.startswith("the cable is in use by live TV")
	ok, text = sl.tune_test_message("19.2E", [], dict(tv, locked=False), cable_blocked=True)
	assert not ok


def test_the_whole_message_is_translated(tmp_path):
	import sys
	sys.path.insert(0, os.path.join(ROOT, "clients", "common"))
	sys.path.insert(0, os.path.join(ROOT, "clients", "enigma2", "plugin", "ChannelListsUpdate"))
	import i18n
	import po_tools
	d = tmp_path / "nl" / "LC_MESSAGES"
	d.mkdir(parents=True)
	with open(po_tools.po_path("nl"), encoding="utf-8") as f:
		(d / "ChannelListsUpdate.mo").write_bytes(po_tools.compile_mo(po_tools.parse_po(f.read())))
	try:
		i18n.set_language("nl_NL", str(tmp_path))
		tr = i18n._
		ok, text = sl.tune_test_message("23.5E", [], live(192, 11914, 0), cable_blocked=True, tr=tr)
		assert text == "de kabel wordt gebruikt door live tv (19.2E, hoge band, H); probeer het opnieuw in standby"
		ok, text = sl.tune_test_message("19.2E", [(1, 12188000, 0, "timeout"), (1, 11954000, 0, "failed")], live(), tr=tr)
		assert text == "geen lock op 19.2E (geprobeerd: B 12188 H time-out, B 11954 H mislukt); een scan in standby kan nog wel lukken"
		ok, text = sl.tune_test_message("19.2E", [(1, 12188000, 0, "locked")], live(), tr=tr)
		assert ok and text == "tuner B heeft lock op 12188 H (19.2E)"
		ok, text = sl.tune_test_message("19.2E", [], tr=tr)
		assert text.startswith("geen vrije tuner voor 19.2E")
		assert "live TV" not in text and "cable" not in text
	finally:
		i18n.set_language(None)
