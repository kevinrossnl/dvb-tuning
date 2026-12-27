"""New Zealand, terrestrial: Radio Spectrum Management (RSM, Ministry of Business, Innovation and Employment),
"Digital Television Channel Usage Table" (PDF, one page), the DTV channels 25-39 per transmitter site, from the
licences on the date the table names ("Version: November 2024", licences as of 1 November 2024).

The text of the PDF (pdftotext -layout) has a header row "Channel DTV25 ... DTV39", a row "Frequency (MHz) 502-510
... 614-622" with the band of every channel, and one row per site: the region (written once for a group of rows, not
used), the site, the polarisation and the licence manager in the column of each channel it holds (Kordia, TVNZ,
Discovery, MTS, local licences such as "45 South"). The channel of a cell is the header column it stands under; its
centre frequency the middle of the band of the table (DTV25: 502-510 MHz, 506 MHz; the same as UHF channel 25 of
Europe, so a table whose bands are not those is refused as a changed layout). 8 MHz. A cell "Crown" (allocated to the
Crown, not licensed to a broadcaster) is left out. The table has every licence of the band at every site, so the list is complete:
a channel only the open lists have in one of its regions leaves. The colours of the table (in use for Freeview, local licence at an
alternative site, guard band) are not in the text and not used. The table does not say DVB-T or DVB-T2: the system
stays auto. Channels 40-48 are not assigned (the note of the table).

One network per region of the open lists (dtv-scan-tables, nz-*) where the site serves it (SITES: the Auckland and
Wellington infill sites, and the two Gisborne sites, are one network each); a site not in SITES is a network named
after the site. dvbgen/regions.py gets no area: the region column of the table is not on the row of every site.

robots.txt of rsm.govt.nz allows the file (2026-12-21). Licence: Crown copyright; the source and its copyright status
are stated as https://www.rsm.govt.nz/copyright asks. Only facts are taken: the channels and frequencies per site.
"""
import re
from collections import Counter

from ..common import left_out, MB, NOT_UNDERSTOOD, TERRESTRIAL, FeedSource, terrestrial_values, uhf_frequency
from ..network_feed import make_line

COUNTRY = "NZ"
PAGE = "https://www.rsm.govt.nz/about/publications/digital-television-channel-usage-table"
URL = "https://www.rsm.govt.nz/assets/Uploads/documents/digital-television-channel-usage-table.pdf"
TERMS = ("Crown copyright; the source and its copyright status are acknowledged (rsm.govt.nz/copyright); only facts "
	"are taken")
ATTRIBUTION = "Source: Radio Spectrum Management (RSM), New Zealand, Crown copyright"
NOT_LICENSED = {"crown"}  # allocated to the Crown, no broadcaster
# The site of the table -> the region of the open lists (dtv-scan-tables nz-<region>) it serves.
SITES = {
	"Parahaki": "Northland",
	"Waiatarua": "Auckland Waiatarua",
	"Skytower": "Auckland Infill", "Waiheke": "Auckland Infill", "Remuera": "Auckland Infill",
	"Pinehill": "Auckland Infill",
	"Te Aroha": "Waikato",
	"Hamilton": "Hamilton",
	"Kopukairua": "Tauranga",
	"Pukepoto": "Rotorua",
	"Whakaroa": "Taupo",
	"Parikanapa": "Gisborne", "Wheatstone Rd": "Gisborne",
	"Mt Taranaki": "Taranaki",
	"Mt Jowett": "Wanganui",
	"Mt Erin": "Hawkes Bay Mt Erin",
	"Napier Airport": "Hawkes Bay Napier",
	"Wharite": "Manawatu",
	"Ngarara": "Wellington Ngarara",
	"Popoiti": "Wairarapa",
	"Kaukau": "Wellington Kaukau",
	"Fitzherbert": "Wellington Infill", "Haywards": "Wellington Infill", "Baxters Knob": "Wellington Infill",
	"Botanical Ridge": "Nelson",
	"Mt Campbell": "Tasman",
	"Sugarloaf": "Christchurch",
	"Cave Hill": "Timaru",
	"Mt Cargill": "Dunedin",
	"Forest Hill": "Invercargill",
}
HEADER = re.compile(r"^\s*Channel\s+DTV\d+")
COLUMN = re.compile(r"DTV(\d{2})")
BANDS = re.compile(r"^\s*Frequency \(MHz\)\s(.*)")
BAND = re.compile(r"(\d{3})\s*-\s*(\d{3})")
LOCATION = re.compile(r"^(\s*)Location\b")
POLARISATIONS = ("H", "V")
CELL = re.compile(r"\S+(?: \S+)*")
VERSION = re.compile(r"Version:\s*(\S.*)")
MAX_OFFSET = 5  # characters between a cell and the middle of its column (the columns are about 11 apart)


def version(text):
	"""The version of the table ("November 2024"), or None."""
	m = VERSION.search(text)
	return m.group(1).rstrip() if m else None


def _columns(text):
	"""{channel: middle of its header column (characters)} of the first header row."""
	for raw in text.splitlines():
		if HEADER.match(raw):
			return {int(m.group(1)): (m.start() + m.end()) / 2 for m in COLUMN.finditer(raw)}
	raise ValueError("no row Channel DTV25 ... in the text (has the layout of the PDF changed?)")


def bands(text):
	"""{channel: centre frequency (kHz)} from the row Frequency (MHz) and the header. ValueError when a band is not the
	8 MHz channel of its number."""
	chans = sorted(_columns(text))
	for raw in text.splitlines():
		m = BANDS.match(raw)
		if m:
			found = BAND.findall(m.group(1))
			break
	else:
		raise ValueError("no row Frequency (MHz) in the text (has the layout of the PDF changed?)")
	if len(found) != len(chans):
		raise ValueError("%d channels but %d bands in the table" % (len(chans), len(found)))
	out = {}
	for ch, (lo, hi) in zip(chans, found):
		khz = (int(lo) + int(hi)) * 500
		if int(hi) - int(lo) != 8 or khz != uhf_frequency(ch, COUNTRY):
			raise ValueError("DTV%d has the band %s-%s MHz, not its 8 MHz channel" % (ch, lo, hi))
		out[ch] = khz
	return out


def sites(text, stats=None):
	"""-> [(site, polarisation, [(channel, manager)])] in the order of the table. A line with a polarisation, or with a name
	in the column of the sites and two cells or more, that is no row of a site is counted in stats."""
	stats = Counter() if stats is None else stats
	cols = _columns(text)
	start = None
	out = []
	for raw in text.replace("\f", "\n").splitlines():
		loc = LOCATION.match(raw)
		if loc:
			start = len(loc.group(1))
			continue
		if start is None or HEADER.match(raw) or len(raw) <= start:
			continue
		parts = list(CELL.finditer(raw, start))
		# the site starts in the column of "Location", the polarisation follows it
		in_column = raw[start - 1:start] in ("", " ") and bool(parts) and parts[0].start() == start
		if not in_column or len(parts) < 2 or parts[1].group(0) not in POLARISATIONS:
			if (in_column and len(parts) > 2) or any(p.group(0) in POLARISATIONS for p in parts):
				stats[NOT_UNDERSTOOD] += 1
			continue
		cells = []
		for c in parts[2:]:
			middle = (c.start() + c.end()) / 2
			ch = min(cols, key=lambda k: abs(cols[k] - middle))
			cells.append((ch if abs(cols[ch] - middle) <= MAX_OFFSET else None, c.group(0)))
		out.append((parts[0].group(0), parts[1].group(0), cells))
	return out


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	freqs = bands(text)
	found = sites(text, stats)
	if not found:
		raise ValueError("no site rows in the text (has the layout of the PDF changed?)")
	out = []
	for site, _pol, cells in found:
		name = SITES.get(site, site)
		if site not in SITES:
			stats["sites without a region of the open lists"] += 1
		for ch, manager in cells:
			if ch is None:
				stats["cells left out: not under a channel"] += 1
				continue
			if manager.lower() in NOT_LICENSED:
				left_out(stats, "channels left out: allocated to the Crown", "inactive",
					make_line(TERRESTRIAL, COUNTRY, name, terrestrial_values(khz=freqs[ch], country=COUNTRY)), "allocated to the Crown, no licence")
				continue
			values = terrestrial_values(khz=freqs[ch], country=COUNTRY)
			out.append(make_line(TERRESTRIAL, COUNTRY, name, values))
	return out


FEED = FeedSource("nz-rsm", COUNTRY, TERRESTRIAL, "RSM, Digital Television Channel Usage Table (PDF)", PAGE, URL, "pdf",
	2 * MB, parse, TERMS, ATTRIBUTION, complete=True)
