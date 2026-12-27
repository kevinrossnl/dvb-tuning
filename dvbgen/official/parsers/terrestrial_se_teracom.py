"""Sweden, terrestrial: Teracom (the Swedish terrestrial network operator): frequency tables of the TV network ("Frekvenstabeller tv").

https://driftstatus.teracom.se/tv/frekvenstabeller links one page per county (län), /tv/frekvenstabeller/<county>
(21 in December 2026), with every transmitter site and the channel of each network ("Nät 1, kanal" and the channel
below it; "37/44": two channels) and, in the details of the row, every channel with its frequency ("K37 • 602 MHz").
The pages are plain HTML (the table is in the page, no script needed). The workflow reads the index page and every
county page it links (at most 30, robots.txt checked per run, fetch.Fetcher). Until December 2026 the table loaded its
data from the JSON /api/FrequencyTable/tv; robots.txt now disallows /api/ and that address answers 404: it is never
asked (the link pattern only takes /tv/frekvenstabeller/<county>).

One network per site ("SE-<site>", as terrestrial.xml's "Sweden, Gavle" and the CZ/DE feeds), one line per channel of
that site. A channel whose frequency in the details (MHz) is not the one of its channel is left out and counted (the
source contradicts itself there). The list does not say DVB-T or DVB-T2: system auto; bandwidth from the band (UHF:
8 MHz). Only the site name, channel and frequency are taken (no services, powers or IDs). The area of a site
(dvbgen/regions.py) is its county: the county page it is on (COUNTIES, by the name of the page; a page the table does
not know yet gets its name from the address, "nytt-lan" -> "Nytt Lan").
"""
import re
from html.parser import HTMLParser

from ..common import any_values, left_out, HTML_LIMIT, MB, TERRESTRIAL, FeedSource, Multiplexes, terrestrial_values
from ..network_feed import make_line

COUNTRY = "SE"
INDEX = "https://driftstatus.teracom.se/tv/frekvenstabeller"
DETAIL = re.compile(r"^K\s*(\d{1,2})\s*[•·]\s*(\d{2,3}(?:[.,]\d+)?)\s*MHz$", re.I)
CHANNELS = re.compile(r"\d{1,2}(?:\s*/\s*\d{1,2})*")
# The 21 counties (län) by the last part of the address of their page.
COUNTIES = {"blekinge": "Blekinge län", "dalarna": "Dalarnas län", "gotland": "Gotlands län", "gavleborg": "Gävleborgs län",
	"halland": "Hallands län", "jamtland": "Jämtlands län", "jonkoping": "Jönköpings län", "kalmar": "Kalmar län",
	"kronoberg": "Kronobergs län", "norrbotten": "Norrbottens län", "orebro": "Örebro län", "ostergotland": "Östergötlands län",
	"skane": "Skåne län", "sodermanland": "Södermanlands län", "stockholm": "Stockholms län", "uppsala": "Uppsala län",
	"varmland": "Värmlands län", "vasterbotten": "Västerbottens län", "vasternorrland": "Västernorrlands län",
	"vastmanland": "Västmanlands län", "vastra-gotaland": "Västra Götalands län"}


def county(file_name):
	"""The county of a county page by its file name ("halland.html" -> "Hallands län")."""
	slug = re.sub(r"\.html?$", "", str(file_name)).strip().lower()
	return COUNTIES.get(slug) or slug.replace("-", " ").title()


def _classes(attrs):
	return set((dict(attrs).get("class") or "").split())


class _Rows(HTMLParser):
	"""The rows of the station table: [{"name": text, "chips": [text], "details": [text]}] (html.parser, no script)."""

	def __init__(self):
		super().__init__(convert_charrefs=True)
		self.rows, self.row, self.field, self.depth, self.skip = [], None, None, 0, 0

	def handle_starttag(self, tag, attrs):
		if tag in ("script", "style"):
			self.skip += 1
			return
		classes = _classes(attrs)
		if tag == "details" and "station-table__station" in classes:
			self.row = {"name": "", "chips": [], "details": []}
			self.rows.append(self.row)
		elif self.row is None:
			return
		elif self.field is not None:
			if tag == self.field[0]:
				self.depth += 1
		elif tag == "span" and "station-table__name" in classes:
			self.field, self.depth = ("span", "name", []), 1
		elif tag == "span" and "mud-chip" in classes:
			self.field, self.depth = ("span", "chips", []), 1
		elif tag == "p":
			self.field, self.depth = ("p", "details", []), 1

	def handle_endtag(self, tag):
		if tag in ("script", "style"):
			self.skip = max(0, self.skip - 1)
		elif self.row is None:
			return
		elif self.field is not None and tag == self.field[0]:
			self.depth -= 1
			if self.depth == 0:
				_, key, parts = self.field
				text = re.sub(r"\s+", " ", "".join(parts)).strip()
				if key == "name":
					self.row["name"] = text
				else:
					self.row[key].append(text)
				self.field = None
		elif tag == "details":
			self.row, self.field = None, None

	def handle_data(self, data):
		if self.field is not None and not self.skip:
			self.field[2].append(data)


def rows(page):
	"""The rows of a county page (bytes or text)."""
	if isinstance(page, bytes):
		page = page.decode("utf-8", "replace")
	if len(page) > HTML_LIMIT:
		raise ValueError(f"more than {HTML_LIMIT} characters of HTML")
	parser = _Rows()
	parser.feed(page)
	parser.close()
	return parser.rows


def parse_html(pages, stats, counties=None):
	"""pages: the HTML of the county pages; counties: the county of each page (None: no area). -> [Line]."""
	out = []
	for page, area in zip(pages, counties or [None] * len(pages)):
		for row in rows(page):
			site = row["name"]
			mhz = {}
			for text in row["details"]:
				d = DETAIL.match(text)
				if d:
					mhz[int(d.group(1))] = float(d.group(2).replace(",", "."))
			for chip in row["chips"]:
				if not CHANNELS.fullmatch(chip):
					stats["channels left out: no site or no European channel"] += 1
					continue
				for channel in (int(c) for c in chip.split("/")):
					values = terrestrial_values(channel=channel)
					if not site or values is None:
						stats["channels left out: no site or no European channel"] += 1
						continue
					if channel in mhz and abs(mhz[channel] * 1000 - values["centre_frequency"] // 1000) > 500:
						left_out(stats, "channels left out: the frequency is not the one of the channel", "implausible",
							make_line(TERRESTRIAL, COUNTRY, site, any_values(round(mhz[channel] * 1000), COUNTRY), area=area),
							"the frequency is not the one of the channel", channel=channel)
						continue
					out.append(make_line(TERRESTRIAL, COUNTRY, site, values, area=area))
	if not out:
		raise ValueError("no channels in the county pages (has the page changed?)")
	return out


def parse(files, stats):
	"""files: {file name: path}: the county pages (<county>.html). -> [Line]."""
	pages, counties = [], []
	for name, path in sorted(files.items()):
		with open(path, "rb") as f:
			pages.append(f.read())
		counties.append(county(name))
	return parse_html(pages, stats, counties)


# Complete: Sweden has one multiplex since January 2026 (MUX 1, the
# public service channels of SVT, regionally breakable; TV4 left the terrestrial network on 12 January 2026), so the
# one channel the list has at nearly every site (559 of its 560 sites, the results of 2026-12-18) is the real situation,
# not a list that misses networks: every network column of a row is read (a second "Nät" gives a second line). The
# lines the open lists still have at its sites (Stockholm Nacka 618 and 642 MHz, ...) are of before and leave through
# the retention. The fact is declared below (multiplexes), so the rule against lists of one channel per site does
# not refuse this feed; when Sweden gets a second multiplex again, change or remove the declaration.
# The date is the later of the two: Nordicom names 2 January 2026 for MUX 1 alone, TV4 (TT) its last day 12 January 2026.
MULTIPLEXES = Multiplexes(1, "2026-01-12", "Nordicom, Nordic terrestrial television regulation 2026, Sweden: only MUX 1 "
	"in use since 2 January 2026; TV4 left the terrestrial network on 12 January 2026 (TV4, TT)",
	"https://www.nordicom.gu.se/digi-pub/2026-2-nordic-terrestrial-television-regulation/sweden.html")
FEED = FeedSource("se-teracom", COUNTRY, TERRESTRIAL, "Teracom, Frekvenstabeller tv (the county pages, HTML)", INDEX, INDEX,
	"html", 2 * MB, parse, "no licence stated (© Teracom Samhällsnät AB); only facts are taken",
	"Source: Teracom (Teracom Samhällsnät AB)",
	pattern=r'href="((?:https://driftstatus\.teracom\.se)?/tv/frekvenstabeller/[a-z0-9-]+)"', multi=True, max_files=30,
	complete=True, multiplexes=MULTIPLEXES, basis="operator")
