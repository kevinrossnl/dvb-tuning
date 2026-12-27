"""Australia, terrestrial: ACMA (Australian Communications and Media Authority), "Broadcast transmitter data", the
spreadsheet BroadcastTransmitterExcel.xlsx in BroadcastTransmitterExcel.zip, linked as "Broadcast Transmitter Excel" on
https://www.acma.gov.au/list-transmitters-licence-broadcast (updated about every quarter).

GitHub Actions can not read the site: the connection is broken off for automated requests (curl and a headless browser
from the workflow, tested 2026-12-21), which is never worked around. The maintainers deliver the feed
terrestrial/au-acma.json, made from the zip with this parser, so FEED.maintainers.

Licence: Creative Commons Attribution (CC BY 2.5 AU on the ACMA page; CC BY 3.0 AU on data.gov.au): "Source: ACMA".
Only facts are taken from the sheet DTV: the area served (the region), the frequency and the state (the area of the
line). Australia uses 7 MHz channels in VHF band III and in UHF (dvbgen/official/channelplan.py). The sheet does not say DVB-T or DVB-T2: the system
stays auto. Rows of a licence that is not issued (Status "Expired") are left out.
"""
import io
import zipfile

from ... import download
from ..common import left_out, MB, TERRESTRIAL, FeedSource, terrestrial_values, xlsx_sheets
from ..network_feed import make_line

COUNTRY = "AU"
PAGE = "https://www.acma.gov.au/list-transmitters-licence-broadcast"
URL = "https://www.acma.gov.au/sites/default/files/2025-10/BroadcastTransmitterExcel.zip"  # the link of 2026-12-21
TERMS = "CC BY 2.5 AU (ACMA page) / CC BY 3.0 AU (data.gov.au); only facts are taken"
ATTRIBUTION = "Source: ACMA"
SHEET = "DTV"
XLSX_LIMIT = 32 * MB  # unpacked
COLUMNS = ("Area Served", "Frequency(MHz)", "State", "Status")


def _xlsx(data):
	"""The spreadsheet: data is the xlsx itself or the zip that holds it (one .xlsx member)."""
	try:
		z = zipfile.ZipFile(io.BytesIO(data))
	except zipfile.BadZipFile:
		raise ValueError("not a zip or xlsx file")
	names = z.namelist()
	if "xl/workbook.xml" in names:
		return data
	members = [n for n in names if n.lower().endswith(".xlsx")]
	if len(members) != 1:
		raise ValueError("the zip does not hold exactly one .xlsx (%s)" % ", ".join(names[:5]))
	try:
		return download.zip_member(z, members[0], XLSX_LIMIT)
	except download.TooLarge as e:
		raise ValueError(str(e))


def _left(cell):
	"""The line of a row that is left out, or None without a frequency."""
	try:
		khz = round(float(cell("Frequency(MHz)")) * 1000)
	except ValueError:
		return None
	return make_line(TERRESTRIAL, COUNTRY, cell("Area Served"), {"centre_frequency": khz * 1000}, area=cell("State") or None)


def parse(data, stats):
	"""data: the zip (or the xlsx) as bytes. -> [Line]. ValueError when the sheet DTV or one of its columns is missing."""
	sheets = xlsx_sheets(io.BytesIO(_xlsx(data)))
	rows = sheets.get(SHEET)
	if not rows:
		raise ValueError("no sheet %s in the spreadsheet" % SHEET)
	head = [str(c).strip() for c in rows[0]]
	missing = [c for c in COLUMNS if c not in head]
	if missing:
		raise ValueError("sheet %s without the column(s) %s" % (SHEET, ", ".join(missing)))
	col = {c: head.index(c) for c in COLUMNS}
	out = []
	for row in rows[1:]:
		cell = lambda name: str(row[col[name]] if col[name] < len(row) else "").strip()
		area = cell("Area Served")
		if not area:
			stats["rows left out: no area served"] += 1
			continue
		if cell("Status").lower() != "issued":
			left_out(stats, "rows left out: licence not issued", "inactive", _left(cell), "the licence is not issued")
			continue
		try:
			khz = round(float(cell("Frequency(MHz)")) * 1000)
		except ValueError:
			khz = 0
		values = terrestrial_values(khz=khz, country=COUNTRY)
		if values is None:
			left_out(stats, "rows left out: no frequency in a TV band", "implausible", _left(cell), "a frequency outside the TV bands")
			continue
		out.append(make_line(TERRESTRIAL, COUNTRY, area, values, area=cell("State") or None))
	return out


FEED = FeedSource("au-acma", COUNTRY, TERRESTRIAL, "ACMA, broadcast transmitter data (BroadcastTransmitterExcel.xlsx, "
	"sheet DTV)", PAGE, URL, "zip", 8 * MB, parse, TERMS, ATTRIBUTION, maintainers=True)
