"""United Kingdom, terrestrial: Ofcom, television transmitter frequency data (XLSX). GitHub Actions is refused (HTTP 403,
bot protection; tested 2026-12-14), which is never worked around: the maintainers
deliver the feed terrestrial/gb-ofcom.json (FEED.maintainers). The check of terrestrial.xml
reads that feed (CHECK.feed), as for ČTÚ; the spreadsheet reader below is the one their feed is made with.

Per site the channels of the PSB, COM, local, NI and GI multiplexes ("<mux> Channel" columns); offsets "+"/"-" are
±166 kHz.
"""
from ..common import MB, TERRESTRIAL, FeedSource, Source, add, empty, feed_sites, uhf_frequency, whole

COUNTRY = "GB"


def read(path):
	"""The check data of the spreadsheet; a feed (.json) is read with feed_sites."""
	if str(path).endswith(".json"):
		return feed_sites(path)
	from ...positions import read_sheet_rows
	data = empty()
	for wanted in (lambda n: n.lower().startswith("psb"), lambda n: "ltv" in n.lower()):
		try:
			rows = read_sheet_rows(path, wanted)
		except ValueError:
			continue
		for row in rows:
			site = str(row.get("Site Name") or "").strip()
			for column, value in row.items():
				if not column or not column.endswith(" Channel"):
					continue
				ch = whole(value)
				if ch is None:
					continue
				offset = str(row.get(column.replace(" Channel", " Offset")) or "").strip()
				khz = uhf_frequency(ch)
				if khz and offset in ("+", "-"):
					khz += 166 if offset == "+" else -166
				add(data, site, ch, khz)
	return data


CHECK = Source(COUNTRY, "Ofcom", "https://www.ofcom.org.uk/tv-radio-and-on-demand/coverage-and-transmitters/transmitter-frequency",
	"ofcom.json", "Ofcom re-use terms: free use with attribution", "Contains Ofcom data (c) Ofcom",
	direct=("https://www.ofcom.org.uk/siteassets/resources/documents/spectrum/tv-transmitter-guidance/700-plan-clearance.xlsx",),
	read=read,
	feed="terrestrial/gb-ofcom.json")
# complete: every site with its PSB, COM and local multiplexes; guard baseline in
# guard-baseline.json (the feed of 2026-12-21), so a broken delivery removes nothing.
FEED = FeedSource("gb-ofcom", COUNTRY, TERRESTRIAL, "Ofcom, television transmitter frequency data (XLSX, with the "
	"transmission modes of the page)", CHECK.page, CHECK.direct[0], "xlsx", 2 * MB, None,
	"Ofcom copyright, free re-use with attribution (ofcom.org.uk, copyright and information re-use)",
	"Contains Ofcom data (c) Ofcom", maintainers=True, complete=True)
