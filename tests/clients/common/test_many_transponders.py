"""A channel list with very many transponders is made ready for an upload in a moment: the work grows with the list, not with its
square."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "clients" / "common"))
import channel_lists_update as up  # noqa: E402


def lines(count):
	"""count transponders with one service each, in the notation of lamedb5; the last two have the same IDs."""
	ids = [(0xC00000, n + 2, 1) for n in range(count - 1)] + [(0xC00000, count, 1)]
	tps = ["t:%08x:%04x:%04x,s:%d:22000000:0:3:192:2:0" % (*key, 10700000 + 500 * n) for n, key in enumerate(ids)]
	return tps, tps + ['s:0001:%08x:%04x:%04x:1:0,"Channel %d",p:Any' % (*key, n) for n, key in enumerate(ids[:-1])]


def test_twenty_thousand_transponders_take_a_moment():
	tps, text = lines(20000)
	start = time.perf_counter()
	out, services, _lcn, info = up.with_services(tps, "\n".join(["eDVB services /5/"] + text))
	assert time.perf_counter() - start < 5
	# the two with the same IDs go without services: enigma2 keeps one of them
	assert len(out) == 20000 and len(services) == info["services"] == 19998
	assert info["skipped"] == {"two transponders with the same namespace, TSID and ONID": 1}
