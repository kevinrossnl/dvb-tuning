"""scripts/checks/receiver_pr.py: description format 2 (dishes and signal values, dvbgen/signal.py), without git.
One git test of a whole pull request is in tests/receiver_pr/test_check_receiver_pr.py."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "checks"))
import receiver_pr as check  # noqa: E402

SCAN = "eDVB services /5/\nt:00c00000:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:2:0:2\nt:011a0000:0bb8:0002,s:10773000:22000000:0:4:282:2:0:1:2:0:2\n"


def meta(**over):
	m = {"name": "vusolo4k", "contributor": "satbox-test", "region": "NL", "positions": [192, 282], "scanned": "2026-12-12",
		"tool": "plugin", "format": 2, "version": "1.1", "dishes": [{"size": "75-80", "positions": [192, 282]}],
		"signal": [{"pos": 192, "freq": 11229000, "pol": 1, "sr": 22000000, "lock": 1, "snr": 11.0, "sig": 70, "ber": 0},
			{"pos": 282, "freq": 10773000, "pol": 0, "sr": 22000000, "lock": 1, "snr": 9.0},
			{"pos": 282, "freq": 10847000, "pol": 1, "sr": 23000000, "lock": 0, "sig": 10}]}
	m.update(over)
	for key in [k for k, v in m.items() if v is None]:
		del m[key]
	return m


def problems(m, scan=SCAN):
	out = []
	result = check.check_json(json.dumps(m), "vusolo4k", "satbox-test", out)
	if not out:
		check.check_signal(result, scan, out)
	return out


def test_format_2_with_dishes_and_signal_passes():
	assert problems(meta()) == []


def test_format_2_without_signal_passes():
	assert problems(meta(signal=None)) == []  # the channel list of the box or a full scan: no signal values


def test_format_1_stays_valid_without_dishes_and_signal():
	assert problems(meta(format=1, version="1.0", dishes=None, signal=None, dish="80cm")) == []


def test_format_1_with_dishes_or_signal_is_refused():
	assert any('"dishes" is only allowed with "format": 2' in p for p in problems(meta(format=1, signal=None)))


def test_dishes_are_required_and_checked():
	assert any('"dishes" must be a list' in p for p in problems(meta(dishes=None)))
	assert any('"size" of a dish' in p for p in problems(meta(dishes=[{"size": "80cm", "positions": [192, 282]}])))
	assert any("each position on one dish" in p for p in problems(meta(dishes=[{"size": "60", "positions": [192]},
		{"size": "100", "positions": [192, 282]}])))
	assert any('"motor" of a dish' in p for p in problems(meta(dishes=[{"size": "60", "positions": [192, 282], "motor": "yes"}])))
	assert problems(meta(dishes=[{"size": "unknown", "positions": [192, 282], "motor": True}])) == []


def test_every_position_of_the_scan_needs_a_dish():
	found = problems(meta(dishes=[{"size": "60", "positions": [192]}], signal=None))
	assert any("without a dish" in p and "28.2E" in p for p in found)


def test_signal_values_are_checked():
	bad = meta()
	bad["signal"][0]["snr"] = 120
	assert any('entry 1 of "signal"' in p for p in problems(bad))
	bad = meta()
	bad["signal"][1]["note"] = "<script>"
	assert any('entry 2 of "signal"' in p for p in problems(bad))
	bad = meta()
	bad["signal"][1]["lock"] = True
	assert any('entry 2 of "signal"' in p for p in problems(bad))
	bad = meta()
	bad["signal"][2]["pos"] = 130
	assert any("on no dish" in p for p in problems(bad))


def test_a_locked_entry_must_be_a_line_of_the_scan():
	bad = meta()
	bad["signal"][2]["lock"] = 1
	assert any("not in the .lamedb5" in p and "10847" in p for p in problems(bad))


def test_the_size_of_a_scan_with_signal_values_stays_small():
	"""A full transponder check of four positions (about 400 tuned transponders) fits easily in the size limit."""
	entries = [{"pos": 192, "freq": 10700000 + i * 1000, "pol": i % 2, "sr": 27500000, "lock": 1, "snr": 12.5, "sig": 70,
		"ber": 0} for i in range(400)]
	size = len(json.dumps(meta(signal=entries), indent=1).encode())
	assert size < check.MAX_BYTES / 10, size


def test_format_2_only_accepts_coarse_signal_values():
	"""Privacy: the public scan file holds the SNR in steps of 0.5 dB, the strength in steps of 5 % and the bit error
	rate as 0 or a power of ten (the plugin rounds before the upload)."""
	for key, value in (("snr", 11.2), ("sig", 68), ("ber", 1234)):
		bad = meta()
		bad["signal"][0][key] = value
		assert any('entry 1 of "signal"' in p for p in problems(bad)), key
	good = meta()
	good["signal"][0].update(snr=11.5, sig=70, ber=1000)
	good["signal"][1]["snr"] = 9.0
	assert problems(good) == []
