"""How far a downloaded list may differ from the one on the box: each limit just at and just past its value, with the
values written out, so that a limit that is changed by accident fails a test."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "clients" / "common"))
import channel_lists_update as up  # noqa: E402


def satellites(count):
	return ('<?xml version="1.0"?>\n<satellites>\n' + "".join(f'<sat name="S{n}" flags="0" position="{n}">'
		'<transponder frequency="11229000" symbol_rate="22000000" polarization="0"/></sat>\n' for n in range(count))
		+ "</satellites>\n").encode()


def cables(count, lines=1):
	return ('<?xml version="1.0"?>\n<cables>\n' + "".join(f'<cable name="P{n}" flags="9">' + "".join(
		f'<transponder frequency="{306000 + 8000 * i}" symbol_rate="6900000" modulation="5"/>' for i in range(lines))
		+ "</cable>\n" for n in range(count)) + "</cables>\n").encode()


def test_a_tenth_of_the_positions_may_be_missing():
	info = {"positions": list(range(90)), "transponders": 100}
	assert up.deviation(info, satellites(100)) == ""
	info["positions"] = list(range(89))
	assert "11 of the 100 positions" in up.deviation(info, satellites(100))


def test_a_tenth_of_the_providers_may_be_missing():
	assert up.network_deviation(up.validate_network(cables(18, 2), "cables"), cables(20, 2), "cables") == ""
	reason = up.network_deviation(up.validate_network(cables(17, 2), "cables"), cables(20, 2), "cables")
	assert "3 of the 20 providers" in reason


def test_a_provider_with_another_name_is_not_missing():
	"""The list gives the names of before in "oldnames"."""
	new = cables(20, 2)
	for n in range(10):
		new = new.replace(b'name="P%d" ' % n, b'name="New %d" id="x:%d" oldnames="Older|P%d" ' % (n, n, n))
	info = up.validate_network(new, "cables")
	assert up.network_deviation(info, cables(20, 2), "cables") == ""
	assert "10 of the 20 providers" in up.network_deviation(dict(info, old_names=[]), cables(20, 2), "cables")


def test_a_network_list_has_at_least_ten_networks():
	assert up.validate_network(cables(10), "cables")["networks"] == 10
	with pytest.raises(up.UploadError, match="has 9 providers, at least 10 expected"):
		up.validate_network(cables(9), "cables")
