"""Iceland, terrestrial: Fjarskiptastofa (the Electronic Communications Office, the regulator), "UHF TV rásir DVB": the
UHF channels of the digital television transmitters (an old Excel file, .xls, from the library of
umsoknir.fjarskiptastofa.is; the page that links it is a Blazor application, so the file address is read directly).

The sheet is a matrix: per region a heading row with the region's name and the channels 21-48, then one row per
transmitter site with an "x" (or another mark) under the channel it uses; at the end a table of channel to MHz and a
legend. One network per region ("IS-<region>", six regions), one line per channel used in it. The list states neither
the multiplex nor DVB-T/T2: system auto; bandwidth from the band (UHF: 8 MHz). Not read: the site names and the
legend.
"""
import re

from .. import xls
from ..common import MB, TERRESTRIAL, FeedSource, terrestrial_values
from ..network_feed import make_line

COUNTRY = "IS"
PAGE = "https://umsoknir.fjarskiptastofa.is/page/b1bd3134-79a9-440f-a658-1c5028ae557d"
URL = "https://umsoknir.fjarskiptastofa.is/library?itemid=b460323c-0b3b-4fdd-a4e6-156768b886ad&type=xls"


def parse(data, stats):
	"""data: the .xls file (bytes). -> [Line]."""
	out = []
	for rows in xls.sheets(data).values():
		region, columns = None, {}
		for row in rows:
			channels = {i: int(c) for i, c in enumerate(row) if re.fullmatch(r"\d{2}", c)}
			if len(channels) >= 20 and all(21 <= c <= 69 for c in channels.values()):
				region = re.sub(r"\s+", " ", row[0]).strip() or None  # a heading row (no name: the closing row)
				columns = channels
				continue
			if not region or not row or not row[0].strip():
				continue
			for i, ch in columns.items():
				if i < len(row) and row[i].strip():
					values = terrestrial_values(channel=ch)
					if values is None:
						stats["marks left out: no European channel"] += 1
						continue
					out.append(make_line(TERRESTRIAL, COUNTRY, region, values))
	if not out:
		raise ValueError("no regions with channels in the file (has its layout changed?)")
	return out


FEED = FeedSource("is-fjarskiptastofa", COUNTRY, TERRESTRIAL, "Fjarskiptastofa, UHF TV rásir DVB (XLS)", PAGE, URL, "xls",
	2 * MB, parse, "no licence stated (© Fjarskiptastofa); only facts are taken", "Source: Fjarskiptastofa")
