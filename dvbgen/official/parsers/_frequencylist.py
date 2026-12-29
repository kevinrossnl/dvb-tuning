"""The lines of a cable provider's list in which every programme has the frequency, symbol rate and modulation of its
transport stream: one line per frequency (cables_de_mdcc.py, cables_de_rftkabel.py and others). Also the lists a maintainer
enters by hand, curated/cables/<country>-<name>.json (read_list())."""
import json

from ..common import CABLE, QAM, cable_values
from ..network_feed import make_line


def lines_of(country, name, rows, stats):
	"""rows: (MHz, symbol rate in kBd, QAM) of every programme. -> [Line] of one network, by frequency. A frequency with two
	different values, or with none of a cable network, is left out and counted; ValueError when there are no rows."""
	found = {}
	for mhz, rate, qam in rows:
		found.setdefault(round(float(mhz) * 1000), set()).add((int(rate), int(qam)))
	if not found:
		raise ValueError("no frequencies with symbol rate and modulation (has the document changed?)")
	out = []
	for khz, values in sorted(found.items()):
		rate, qam = min(values)
		if len(values) != 1 or qam not in QAM or not 1000 <= rate <= 7200 or not 110000 <= khz <= 1100000:
			stats["frequencies left out: two different values, or no cable values"] += 1
			continue
		out.append(make_line(CABLE, country, name, cable_values(khz, rate, qam)))
	return out


FORMAT = 1


def read_list(data, country):
	"""data: the text or bytes of a list entered by hand (schemas/cable-channel-list.schema.json). -> (the file, [(MHz, symbol rate in kBd, QAM)]);
	ValueError when it is not one of country, or has a frequency twice."""
	try:
		doc = json.loads(data)
	except ValueError:
		raise ValueError("the channel list is not JSON") from None
	if not isinstance(doc, dict) or doc.get("format") != FORMAT or doc.get("country") != country:
		raise ValueError(f"not a cable channel list of {country} (format {FORMAT})")
	rows = [(mhz, doc["symbol_rate"], qam) for qam, freqs in doc["frequencies"].items() for mhz in freqs]
	if len({mhz for mhz, _, _ in rows}) != len(rows):
		raise ValueError("a frequency is there twice")
	return doc, rows
