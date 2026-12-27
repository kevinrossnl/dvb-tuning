"""The lines of a cable provider's list in which every programme has the frequency, symbol rate and modulation of its
transport stream: one line per frequency (cables_de_mdcc.py, cables_de_rftkabel.py and others)."""
from ..common import CABLE, QAM, cable_values
from ..network_feed import make_line


def lines_of(country, name, rows, stats):
	"""rows: (MHz, symbol rate in kBd, QAM) of every programme. -> [Line] of one network, by frequency. A frequency with two
	different values, or with none of a cable network, is left out and counted; ValueError when there are no rows."""
	found = {}
	for mhz, rate, qam in rows:
		found.setdefault(int(mhz), set()).add((int(rate), int(qam)))
	if not found:
		raise ValueError("no frequencies with symbol rate and modulation (has the document changed?)")
	out = []
	for mhz, values in sorted(found.items()):
		rate, qam = min(values)
		if len(values) != 1 or qam not in QAM or not 1000 <= rate <= 7200 or not 110 <= mhz <= 1100:
			stats["frequencies left out: two different values, or no cable values"] += 1
			continue
		out.append(make_line(CABLE, country, name, cable_values(mhz * 1000, rate, qam)))
	return out
