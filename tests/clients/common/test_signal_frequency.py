"""The signal values of an upload use the frequencies of the uploaded .lamedb5. The upload keeps the line of the
repository for a transponder that is the same within 1 MHz (normalize_against), so a scan that tuned 10911000 on 13.0E
uploads the line the repository already has (10910000); its signal entry must then say 10910000 too, or the pull
request check finds a locked transponder that is not in the .lamedb5. The check itself matches with the same 1 MHz,
so a scan uploaded before this fix does not fail. Real lines of a scan of a test box (13.0E, December 2026)."""
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
spec_up = importlib.util.spec_from_file_location("channel_lists_update_sigfreq", os.path.join(ROOT, "clients", "common", "channel_lists_update.py"))
up = importlib.util.module_from_spec(spec_up)
spec_up.loader.exec_module(up)
sys.path.insert(0, os.path.join(ROOT, "scripts", "checks"))
import receiver_pr as check  # noqa: E402

HEADER = "eDVB services /5/\n# Transponders: t:dvb_namespace:transport_stream_id:original_network_id,FEPARMS\n"
# What the transponder check wrote (the requested frequencies of satellites.xml) ...
SCAN = HEADER + ("t:0082aa9f:2ee0:013e,s:10911000:27500000:1:3:130:2:0:1:2:2:2\n"
	"t:0082ae1c:1518:013e,s:11804000:30000000:1:4:130:2:0:1:2:2:2\n")
# ... and the lines the repository already has for the same transponders.
OLD = HEADER + ("t:00820000:2ee0:013e,s:10910000:27500000:1:3:130:2:0:1:2:0:2\n"
	"t:00820000:1518:013e,s:11804200:30000000:1:4:130:2:0:1:2:0:2\n")
# The values the tuner reported (scan-signal.json), not yet rounded.
ENTRIES = [{"pos": 130, "freq": 10911000, "pol": 1, "sr": 27500000, "lock": 1, "snr": 13.6, "sig": 71, "ber": 0},
	{"pos": 130, "freq": 11804000, "pol": 1, "sr": 30000000, "lock": 1, "snr": 12.5, "sig": 68, "ber": 0},
	{"pos": 130, "freq": 12000000, "pol": 0, "sr": 27500000, "lock": 0, "snr": 2.3, "sig": 31, "ber": 37}]


def settings():
	return up.normalize({"name": "vusolo4k", "region": "NL", "services": False, "dishes": "130=85-90"})


def prepared():
	return up.prepare_upload(settings(), SCAN, date="2026-12-18", contributor="anna", signal=ENTRIES)


def pr_problems(text, desc):
	problems = []
	meta = check.check_json(desc.decode() if isinstance(desc, bytes) else desc, "vusolo4k", "anna", problems)
	check.check_signal(meta, text, problems)
	return problems


def test_the_signal_gets_the_frequencies_of_the_uploaded_lines():
	text, desc = up.normalize_upload(prepared(), OLD)
	assert text.decode() == OLD
	signal = json.loads(desc)["signal"]
	assert [(e["freq"], e["lock"]) for e in signal] == [(10910000, 1), (11804200, 1), (12000000, 0)]
	assert pr_problems(text.decode(), desc) == []


def test_without_a_line_in_the_repository_nothing_changes():
	p = prepared()
	text, desc = up.normalize_upload(p, None)
	assert text.decode() == p["content"] and desc == p["description"]
	assert [e["freq"] for e in json.loads(desc)["signal"]] == [10911000, 11804000, 12000000]
	assert pr_problems(text.decode(), desc) == []


def test_one_function_decides_the_frequency_of_the_lines_and_of_the_signal():
	mapping = up.line_replacements(SCAN, OLD)
	assert up.normalize_against(SCAN, OLD) == up.normalize_against(SCAN, OLD, mapping) == OLD
	assert [e["freq"] for e in up.signal_against(ENTRIES, mapping)] == [10910000, 11804200, 12000000]
	assert ENTRIES[0]["freq"] == 10911000  # the input is not changed


def test_the_uploaded_signal_values_are_coarse():
	"""Not only one decimal: the SNR in steps of 0.5 dB, the strength in steps of 5 %, the BER 0 or a power of ten."""
	_text, desc = up.normalize_upload(prepared(), OLD)
	signal = json.loads(desc)["signal"]
	assert [(e.get("snr"), e.get("sig"), e.get("ber")) for e in signal] == [(13.5, 70, 0), (12.5, 70, 0), (2.5, 30, 100)]
	assert up.coarse_ber(2 ** 32 - 1) <= 2 ** 32  # the largest value the tuner can report stays in the range of the check


def test_the_check_accepts_an_older_upload_with_the_measured_frequency():
	"""A scan uploaded before this fix: the .lamedb5 has 10910000, its signal entry 10911000 (within 1 MHz)."""
	p = prepared()
	assert pr_problems(OLD, p["description"]) == []


def test_the_check_still_refuses_a_lock_further_than_1_mhz_away():
	moved = json.loads(prepared()["description"])
	moved["signal"][0]["freq"] = 10912000
	found = pr_problems(OLD, json.dumps(moved))
	assert any("not in the .lamedb5" in p and "10912 on 13.0E" in p for p in found)
	other_pol = json.loads(prepared()["description"])
	other_pol["signal"][0]["pol"] = 0
	assert any("not in the .lamedb5" in p for p in pr_problems(OLD, json.dumps(other_pol)))
