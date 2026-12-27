"""Signal values and dishes in the plugin (scanlogic.py): what the transponder check keeps per tuned transponder, the
weak transponders after a scan, and the dishes derived from the tuner configuration."""
import hashlib
import importlib.util
import json
import os

from dvbgen import signal as gen_signal
from dvbgen.model import Transponder

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
spec = importlib.util.spec_from_file_location("scanlogic_signal", os.path.join(ROOT, "clients", "enigma2", "plugin", "ChannelListsUpdate", "scanlogic.py"))
sl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sl)


def tp(freq, pol=0, pos=192, sr=27500000, **kw):
	d = {"type": 0, "frequency": freq, "symbol_rate": sr, "polarisation": pol, "fec": 2, "system": 1, "modulation": 2,
		"inversion": 2, "rolloff": 0, "pilot": 2, "is_id": -1, "pls_mode": 1, "pls_code": 0, "t2mi_plp_id": -1,
		"t2mi_pid": 4096, "orbital_position": pos}
	d.update(kw)
	return d


def status(snr=None, power=None, ber=None):
	d = {"tuner_state": "LOCKED"}
	if snr is not None:
		d["tuner_signal_quality_db"] = snr
	if power is not None:
		d["tuner_signal_power"] = power
	if ber is not None:
		d["tuner_bit_error_rate"] = ber
	return d


def test_the_table_is_the_one_of_the_generator():
	assert set(sl.REQUIRED_SNR) == set(gen_signal.REQUIRED_SNR)
	for key, value in sl.REQUIRED_SNR.items():
		assert abs(value - gen_signal.REQUIRED_SNR[key]) < 0.01, key


def test_signal_sample():
	assert sl.signal_sample(status(1234, 32768, 5)) == {"snr": 12.3, "sig": 50, "ber": 5}
	assert sl.signal_sample(status(sl.NO_VALUE, sl.NO_VALUE, sl.NO_VALUE)) == {}  # not reported by the tuner
	assert sl.signal_sample(status(0)) == {}  # no SNR in dB on this tuner
	assert sl.signal_sample({}) == {}


def test_the_check_keeps_the_signal_of_every_tuned_transponder():
	check = sl.TransponderCheck([tp(11700000), tp(11800000), tp(11900000, pos=3550)], lock_timeout=6, tsid_timeout=0)
	check.start(0)
	assert check.poll("TUNING", 1, None, {"tuner_state": "TUNING", "tuner_signal_power": 6554}) == "wait"
	assert check.poll("LOCKED", 2, {"frequency": 11700000}, status(1200, 45000, 0)) == "tune"
	assert check.poll("TUNING", 3, None, {"tuner_state": "TUNING", "tuner_signal_power": 9830}) == "wait"
	assert check.poll("TUNING", 9, None, {"tuner_state": "TUNING", "tuner_signal_power": 13107}) == "tune"  # timeout
	assert check.poll("LOCKED", 10, {"frequency": 11900000}, status()) == "done"
	entries = [e for e, _r in check.signal]
	assert entries[0] == {"pos": 192, "freq": 11700000, "pol": 0, "sr": 27500000, "lock": 1, "snr": 12.0, "sig": 69, "ber": 0}
	assert entries[1] == {"pos": 192, "freq": 11800000, "pol": 0, "sr": 27500000, "lock": 0, "sig": 20}
	assert entries[2] == {"pos": -50, "freq": 11900000, "pol": 0, "sr": 27500000, "lock": 1}  # 5.0W; no values reported


def test_the_median_of_the_samples_while_locked():
	check = sl.TransponderCheck([tp(11700000)], lock_timeout=6, tsid_timeout=4)
	check.start(0)
	assert check.poll("LOCKED", 1, {}, status(1100)) == "request_tsid"
	check.poll("LOCKED", 2, None, status(1300))
	check.poll("LOCKED", 3, None, status(1250))
	assert check.got_tsid(1, 1, 3.5) == "done"
	assert check.signal[0][0]["snr"] == 12.5


def test_stream_selection_is_kept():
	entry = sl.signal_entry(tp(11700000, is_id=5, t2mi_plp_id=0), [], True)
	assert entry["isid"] == 5 and entry["plp"] == 0


def test_weak_transponders():
	check = sl.TransponderCheck([tp(11700000), tp(12100000), tp(12500000)], lock_timeout=6, tsid_timeout=0)
	check.start(0)
	check.poll("LOCKED", 1, {}, status(700))  # 8PSK 2/3 needs 6.62: margin 0.4
	check.poll("LOCKED", 2, {}, status(1500))  # margin 8.4
	check.poll("LOCKED", 3, {}, status(900))  # margin 2.4
	assert sl.weak_transponders(check.signal) == [("19.2E", 11700, "H", 0.4), ("19.2E", 12500, "H", 2.4)]
	assert sl.weak_transponders(check.signal, limit=1.0) == [("19.2E", 11700, "H", 0.4)]


def test_the_generator_reads_the_same_margin():
	entry = sl.signal_entry(tp(11700000), [{"snr": 7.0}], True)
	assert sl.margin(entry, tp(11700000)) == gen_signal.margin(Transponder(11700000, 0, 27500000, fec_inner=2, system=1, modulation=2), 7.0)


def test_signal_file_belongs_to_one_scan():
	text = sl.format_signal([{"pos": 192, "freq": 11800000, "pol": 0, "sr": 1, "lock": 0}, {"pos": 192, "freq": 11700000, "pol": 0, "sr": 1, "lock": 1}], "scan\n")
	data = json.loads(text)
	assert data["scan_sha256"] == hashlib.sha256(b"scan\n").hexdigest() and [e["freq"] for e in data["signal"]] == [11700000, 11800000]


# --- dishes from the tuner configuration ------------------------------------------------------------------------------

def test_multifeed_on_two_tuners_is_one_dish():
	"""Four LNBs on DiSEqC (13.0E, 19.2E, 23.5E, 28.2E: 15.2 degrees) and a second tuner "equal to" the first."""
	tuners = [{"slot": 0, "positions": [130, 192, 235, 282]}, {"slot": 1, "positions": [130, 192, 235, 282]}]
	assert sl.derive_dishes(tuners) == [{"positions": [130, 192, 235, 282], "motor": False}]


def test_positions_far_apart_are_two_dishes():
	tuners = [{"slot": 0, "positions": [3550, 192, 235]}]
	assert sl.derive_dishes(tuners) == [{"positions": [3550], "motor": False}, {"positions": [192, 235], "motor": False}]


def test_a_motor_is_one_dish_and_unicable_tuners_share_theirs():
	tuners = [{"slot": 0, "positions": [192], "rotor": []}, {"slot": 1, "positions": [192, 235], "rotor": []},
		{"slot": 2, "positions": [3550, 70, 130, 192, 420], "rotor": [3550, 70, 130, 192, 420]}]
	assert sl.derive_dishes(tuners) == [{"positions": [192, 235], "motor": False},
		{"positions": [3550, 70, 130, 192, 420], "motor": True}]


def test_dish_keys_and_saved_sizes():
	dishes = sl.derive_dishes([{"slot": 0, "positions": [192, 235]}, {"slot": 1, "positions": [3550], "rotor": [3550]}])
	keys = [sl.dish_key(d) for d in dishes]
	assert keys == ["192,235", "m:-50"]
	text = sl.format_dishes({"192,235": "75-80", "m:-50": "unknown", "x": "80"})
	assert text == "192,235=75-80;m:-50=unknown"
	assert sl.parse_dishes(text) == {"192,235": "75-80", "m:-50": "unknown"}
	assert sl.parse_dishes("192=80cm;a=60") == {}


# --- the upload (channel_lists_update.py): description format 2 --------------------------------------------------------

spec_up = importlib.util.spec_from_file_location("channel_lists_update_signal", os.path.join(ROOT, "clients", "common", "channel_lists_update.py"))
up = importlib.util.module_from_spec(spec_up)
spec_up.loader.exec_module(up)

SCAN = ("eDVB services /5/\n# Transponders: t:dvb_namespace:transport_stream_id:original_network_id,FEPARMS\n"
	"t:00c0aded:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:2:0:2\nt:011a0000:0bb8:0002,s:10773000:22000000:0:4:282:2:0:1:2:0:2\n")
ENTRIES = [{"pos": 192, "freq": 11229000, "pol": 1, "sr": 22000000, "lock": 1, "snr": 11.2, "sig": 68, "ber": 0},
	{"pos": 192, "freq": 11244000, "pol": 0, "sr": 27500000, "lock": 0, "sig": 12},
	{"pos": 282, "freq": 10773000, "pol": 0, "sr": 22000000, "lock": 1, "snr": 9.0},
	{"pos": 282, "freq": 10800000, "pol": 0, "sr": 22000000, "lock": 1, "snr": 9.0},  # not in the upload: left out
	{"pos": 130, "freq": 10719000, "pol": 1, "sr": 27500000, "lock": 0}]  # on no dish: left out


def settings(**kw):
	return up.normalize(dict({"name": "vusolo4k", "region": "NL", "services": False}, **kw))


def described(s, signal=None):
	return json.loads(up.prepare_upload(s, SCAN, date="2026-12-17", contributor="anna", signal=signal)["description"])


def test_without_dishes_the_description_stays_format_1():
	d = described(settings(dish="80cm"), ENTRIES)
	assert d["format"] == 1 and d["dish"] == "80cm" and "dishes" not in d and "signal" not in d


def test_with_dishes_format_2_with_the_signal_values_of_the_upload():
	d = described(settings(dish="80cm", dishes="192,235=75-80"), ENTRIES)
	assert d["format"] == 2 and "dish" not in d
	assert d["dishes"] == [{"size": "75-80", "positions": [192, 235]}, {"size": "unknown", "positions": [282]}]
	assert [(e["pos"], e["freq"], e["lock"]) for e in d["signal"]] == [(192, 11229000, 1), (192, 11244000, 0), (282, 10773000, 1)]


def test_the_description_passes_the_pull_request_check():
	import sys
	sys.path.insert(0, os.path.join(ROOT, "scripts", "checks"))
	import receiver_pr as check
	s = settings(dishes="192=75-80;m:282=unknown")
	r = up.prepare_upload(s, SCAN, date="2026-12-17", contributor="anna", signal=ENTRIES)
	problems = []
	meta = check.check_json(r["description"].decode(), "vusolo4k", "anna", problems)
	check.check_signal(meta, r["content"], problems)
	assert problems == [] and meta["dishes"][1] == {"size": "unknown", "positions": [282], "motor": True}


def test_signal_values_alone_are_no_reason_to_upload():
	s = settings(dishes="192,282=60")
	a = up.prepare_upload(s, SCAN, date="2026-12-17", contributor="anna", signal=ENTRIES)["description"]
	b = up.prepare_upload(s, SCAN, date="2026-12-18", contributor="anna", signal=ENTRIES[:1])["description"]
	assert up.same_description(a, b)
	c = up.prepare_upload(settings(dishes="192,282=100"), SCAN, date="2026-12-18", contributor="anna")["description"]
	assert not up.same_description(a, c)  # another dish size is


def test_the_signal_file_only_belongs_to_its_own_scan(tmp_path):
	scan = tmp_path / "scan.lamedb5"
	scan.write_text(SCAN)
	(tmp_path / up.SIGNAL_FILE).write_text(sl.format_signal(ENTRIES, SCAN))
	assert len(up.read_signal(str(scan), SCAN)) == len(ENTRIES)
	assert up.read_signal(str(scan), SCAN + "t:00000000:0000:0000,s:1:1:1:1:1:1:1\n") is None  # another scan
	assert up.read_signal(str(tmp_path / "other" / "lamedb5"), SCAN) is None


def test_dishes_of_the_plugin_are_read_by_the_tool():
	text = sl.format_dishes({sl.dish_key(d): "85-90" for d in sl.derive_dishes([{"slot": 0, "positions": [3550, 192]}])})
	assert up.parse_dishes(text) == [{"size": "85-90", "positions": [-50]}, {"size": "85-90", "positions": [192]}]


def test_an_unchosen_dish_stops_the_upload_until_it_is_chosen():
	keys = ["192,235", "m:-50"]
	text = sl.format_dishes({"192,235": "60"}, keys)
	assert text == "192,235=60;m:-50=?"
	assert sl.parse_dishes(text) == {"192,235": "60"}
	s = settings(dishes=text, token="x")
	assert "dish" in up.settings_problem(s)
	assert up.settings_problem(settings(dishes=sl.format_dishes({"192,235": "60", "m:-50": "unknown"}, keys), token="x")) == ""
	assert up.settings_problem(settings(token="x")) == ""  # the command line without dishes: format 1, as before


# --- privacy: the signal values in the public scan file are coarse ------------------------------------------------------

def test_signal_values_are_rounded_before_upload():
	entries = [{"pos": 192, "freq": 11229000, "pol": 1, "sr": 22000000, "lock": 1, "snr": 11.26, "sig": 68, "ber": 1234},
		{"pos": 282, "freq": 10773000, "pol": 0, "sr": 22000000, "lock": 1, "snr": 9.74, "sig": 3, "ber": 0}]
	d = described(settings(dishes="192,282=60"), entries)
	assert [(e["snr"], e["sig"], e["ber"]) for e in d["signal"]] == [(11.5, 70, 1000), (9.5, 5, 0)]
	assert up.coarse_ber(5) == 10 and up.coarse_ber(14) == 10 and up.coarse_ber(40) == 100 and up.coarse_ber(0) == 0


# --- the dishes can be laid out by hand ----------------------------------------------------------------------------------

DERIVED = sl.derive_dishes([{"slot": 0, "positions": [130, 192, 235, 282]}, {"slot": 1, "positions": [3550], "rotor": [3550, 70]}])


def test_the_derived_layout_is_the_default():
	assert [sl.dish_key(d) for d in sl.saved_layout("", DERIVED)] == ["130,192,235,282", "m:-50,70"]


def test_a_saved_layout_is_kept_while_it_fits_the_tuner_setup():
	text = "130=60;192,235=85-90;282=?;m:-50,70=unknown"
	assert [sl.dish_key(d) for d in sl.saved_layout(text, DERIVED)] == ["130", "192,235", "282", "m:-50,70"]
	# a position twice, one missing, or another tuner setup: back to the derived layout
	for bad in ("130,192=60;192,235,282=60;m:-50,70=unknown", "130,192,235=60;m:-50,70=unknown", "130,192,235,282,420=60;m:-50,70=?"):
		assert [sl.dish_key(d) for d in sl.saved_layout(bad, DERIVED)] == ["130,192,235,282", "m:-50,70"], bad


def test_layout_from_the_choice_per_position():
	dishes = sl.layout_from_choice({130: 1, 192: 2, 235: 2, 282: 1}, DERIVED)
	assert [sl.dish_key(d) for d in dishes] == ["130,282", "192,235", "m:-50,70"]
	assert sl.choice_of(dishes) == {130: 1, 282: 1, 192: 2, 235: 2}
	assert sl.valid_layout(dishes, DERIVED) and not sl.valid_layout(dishes[:1] + dishes[2:], DERIVED)


def test_the_tool_accepts_a_layout_by_hand():
	d = described(settings(dishes="192=60;282=100"))
	assert d["dishes"] == [{"size": "60", "positions": [192]}, {"size": "100", "positions": [282]}]


def test_the_derived_dishes_fill_empty_saved_dishes_as_not_chosen():
	derived = sl.derive_dishes([{"slot": 0, "positions": [192, 235]}, {"slot": 1, "positions": [3550], "rotor": [3550]}])
	assert sl.fill_dishes("", derived) == "192,235=?;m:-50=?"  # set up on the phone only: a choice per dish is needed
	assert sl.fill_dishes("192,235=60;m:-50=unknown", derived) == "192,235=60;m:-50=unknown"  # saved ones stay
	assert sl.fill_dishes("192,235=?", derived) == "192,235=?"
	assert sl.fill_dishes("", []) == ""  # no satellite tuner: no dishes, format 1 as before
	assert "dish" in up.settings_problem(settings(dishes=sl.fill_dishes("", derived), token="x"))
