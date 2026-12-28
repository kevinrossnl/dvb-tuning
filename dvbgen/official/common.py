"""Shared by the official sources (dvbgen/official/): TV channels (channelplan.py), the enigma2 values of cables.xml and
terrestrial.xml, names in ASCII, ODS reading, and the two kinds of source entries:

- Source: a transmitter list that terrestrial.xml is checked against (information only; dvbgen/official/__init__.py);
- FeedSource: a list that is turned into a cable or terrestrial feed (dvbgen/official/feeds.py, workflow
  cables-terrestrial-sources.yml).

One module per source (cables_<country>_<source>.py, terrestrial_<country>_<source>.py) holds its entries, terms,
attribution and parser(s).
"""
import re
import unicodedata
import zipfile
from collections import Counter
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin
from xml.etree import ElementTree as ET

from .. import deliveries, download
from . import channelplan
from .channelplan import EUROPE, plan_of

MB = 1024 * 1024
CABLE, TERRESTRIAL, ATSC = "cable", "terrestrial", "atsc"
FOLDERS = {d: deliveries.get(d).folder for d in (CABLE, TERRESTRIAL, ATSC)}  # the kinds with feeds

# enigma2 lib/dvb/frontendparms.h (the values cables.xml and terrestrial.xml use)
BANDWIDTH_8MHZ, BANDWIDTH_7MHZ = channelplan.BANDWIDTH_8MHZ, channelplan.BANDWIDTH_7MHZ
SYSTEM_DVB_T, SYSTEM_DVB_T2 = 0, 1
QAM = {16: 1, 32: 2, 64: 3, 128: 4, 256: 5}  # cable modulation


# The channel plan of the functions below: the one of the country (channelplan.plan_of: a country without a plan is an
# error). Without a country it is the plan of Europe, for the parsers of European lists; a parser of another country
# names its country. feeds.parse_source checks the lines of every feed against the plan of its country.
def _plan(country):
	return EUROPE if country is None else plan_of(country)


def uhf_frequency(channel, country=None):
	"""Centre frequency in kHz of a TV channel, None for a channel the plan does not have. Europe: UHF 21-69 (8 MHz),
	VHF band III 5-12 (7 MHz)."""
	return _plan(country).frequency(channel)


def channel_of(khz, country=None):
	"""The channel of a centre frequency in kHz (offsets up to ±500 kHz allowed), or None."""
	return _plan(country).channel(khz)


def terrestrial_values(khz=None, channel=None, system=None, country=None):
	"""terrestrial.xml values of a channel or centre frequency (kHz): centre_frequency (Hz); the bandwidth of the band in
	the plan (Europe: UHF 8 MHz, VHF band III 7 MHz); system only when the source states it. None for a frequency
	outside the bands of the plan."""
	plan = _plan(country)
	if khz is None:
		khz = plan.frequency(channel)
	if not khz:
		return None
	bandwidth = plan.bandwidth(khz)
	if bandwidth is None:
		return None
	values = {"centre_frequency": int(khz) * 1000, "bandwidth": bandwidth}
	if system is not None:
		values["system"] = system
	return values


def cable_values(khz, symbol_rate_ks, qam=None):
	"""cables.xml values: frequency (kHz), symbol_rate (symbols/s), modulation when the source states it."""
	values = {"frequency": int(khz), "symbol_rate": int(symbol_rate_ks) * 1000}
	if qam is not None:
		values["modulation"] = QAM[qam]
	return values


# The count of a parser for a line of the list that looks like a row of the table and that it can not read (another layout
# of some rows): in the summary of the run, and with too many of them the feed is refused (guard.unread).
NOT_UNDERSTOOD = "rows not understood"


class Stats(Counter):
	"""The counts of a parser, in rest the lines it leaves out of the lists but the feed keeps (left_out), and in day the date
	of the document (dated.set_day)."""

	def __init__(self, *args, **kw):
		super().__init__(*args, **kw)
		self.rest = []
		self.day = None


def left_out(stats, reason, status=None, line=None, note=None, **more):
	"""A parser leaves a row out of the lists: counts it under reason and, when it has a frequency (line, a
	network_feed.Line), keeps it for the feed with a status of dvbgen/status.py. note: why, in our own words. more: values of
	the row the feed keeps as "extra" (those that are empty are not)."""
	stats[reason] += 1
	if line is not None and hasattr(stats, "rest"):
		line.status, line.note = status, note
		extra = {k: v for k, v in more.items() if v not in (None, "")}
		line.more = {"extra": extra} if extra else {}
		stats.rest.append(line)


def any_values(khz, country, system=None):
	"""Terrestrial values of a line that is not for the lists: as terrestrial_values in the plan of its country, and
	for a frequency outside the bands of that plan only the frequency."""
	return terrestrial_values(khz=khz, system=system, country=country) or {"centre_frequency": int(khz) * 1000}


# Letters without an ASCII form in Unicode decomposition (NFKD drops them): written out instead. Umlauts and accents
# are left to NFKD (ä -> a), as before: the keys of the existing sources depend on it.
TRANSLIT = str.maketrans({"ß": "ss", "ẞ": "ss", "æ": "ae", "Æ": "ae", "ø": "o", "Ø": "o", "œ": "oe", "Œ": "oe",
	"ł": "l", "Ł": "l", "đ": "d", "Đ": "d", "ð": "d", "Ð": "d", "þ": "th", "Þ": "th", "ı": "i", "ħ": "h", "Ħ": "h",
	"ŧ": "t", "Ŧ": "t"})


def ascii_text(text):
	"""text in ASCII: the letters of TRANSLIT written out, then the accents taken off (NFKD), anything else dropped."""
	return unicodedata.normalize("NFKD", str(text or "").translate(TRANSLIT)).encode("ascii", "ignore").decode()


# Cyrillic -> Latin for the network key only (the name stays as the source writes it): the generator's keys are ASCII
# and drop letters without an ASCII form, so a Cyrillic name would have no key of its own.
CYRILLIC = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя", ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m",
	"n", "o", "p", "r", "s", "t", "u", "f", "kh", "ts", "ch", "sh", "shch", "", "y", "", "e", "yu", "ya"]))


def latin(text):
	"""'Богатищево' -> 'bogatishchevo' (lower case; other letters unchanged)."""
	return "".join(CYRILLIC.get(ch, ch) for ch in str(text).lower())


def compact(text):
	"""Lower-case ASCII letters and digits only: how site names are matched to the regions of terrestrial.xml."""
	return re.sub(r"[^a-z0-9]", "", ascii_text(text).lower())


ODS_LIMIT = 256 * 1024 * 1024  # bytes of content.xml, unpacked
ODS = {"table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0", "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0"}


def ods_rows(path):
	"""Rows (lists of cell text) of every table of an ODS file, standard library only."""
	with zipfile.ZipFile(path) as z:
		data = download.zip_member(z, "content.xml", ODS_LIMIT)  # limits of dvbgen/download.py
	download.refuse_doctype(data)
	root = ET.fromstring(data)
	rep = "{%s}number-columns-repeated" % ODS["table"]
	for row in root.iter("{%s}table-row" % ODS["table"]):
		cells = []
		for cell in row:
			text = " ".join("".join(p.itertext()) for p in cell.iter("{%s}p" % ODS["text"])).strip()
			cells += [text] * min(int(cell.get(rep, 1)), 50)
		yield cells


def xlsx_sheets(path):
	"""{sheet name: [rows]} of every worksheet of an XLSX file, a row a list of cell texts by column (empty cells as
	""), in the order of the workbook. Standard library only, through the reader of dvbgen/positions.py (size limit per
	part, no DTD)."""
	from ..positions import NS, _cell_text, _column, _xml
	out = {}
	with zipfile.ZipFile(path) as z:
		workbook = _xml(z, "xl/workbook.xml")
		rels = _xml(z, "xl/_rels/workbook.xml.rels")
		targets = {r.get("Id"): r.get("Target") for r in rels.findall("p:Relationship", NS)}
		shared = []
		if "xl/sharedStrings.xml" in z.namelist():
			for si in _xml(z, "xl/sharedStrings.xml").findall("m:si", NS):
				shared.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
		for sheet in workbook.find("m:sheets", NS):
			target = targets[sheet.get("{%s}id" % NS["r"])].lstrip("/")
			target = target if target.startswith("xl/") else "xl/" + target
			rows = []
			for row in _xml(z, target).findall(".//m:row", NS):
				cells = {}
				for c in row:
					if c.get("r"):
						cells[_column_index(_column(c.get("r")))] = _cell_text(c, shared).strip()
				width = min(max(cells) + 1, 200) if cells else 0
				rows.append([cells.get(i, "") for i in range(width)])
			out[sheet.get("name", "")] = rows
	return out


def _column_index(letters):
	n = 0
	for ch in letters:
		n = n * 26 + ord(ch) - 64
	return n - 1


class _Tables(HTMLParser):
	"""The tables of an HTML page: caption and rows of cells (text, bold)."""

	def __init__(self):
		super().__init__(convert_charrefs=True)
		self.tables, self.stack, self.cell, self.caption, self.bold, self.skip = [], [], None, None, 0, 0

	def handle_starttag(self, tag, attrs):
		if tag in ("script", "style"):
			self.skip += 1
		elif tag == "table":
			self.stack.append({"caption": "", "rows": []})
		elif not self.stack:
			return
		elif tag == "caption":
			self.caption = []
		elif tag == "tr":
			self.stack[-1]["rows"].append([])
		elif tag in ("td", "th"):
			self.cell = {"text": [], "bold": False}
		elif tag in ("strong", "b"):
			self.bold += 1
		elif tag == "br" and self.cell is not None:
			self.cell["text"].append(" ")

	def handle_endtag(self, tag):
		if tag in ("script", "style"):
			self.skip = max(0, self.skip - 1)
		elif tag == "table" and self.stack:
			self.tables.append(self.stack.pop())
		elif not self.stack:
			return
		elif tag == "caption" and self.caption is not None:
			self.stack[-1]["caption"] = re.sub(r"\s+", " ", "".join(self.caption)).strip()
			self.caption = None
		elif tag in ("td", "th") and self.cell is not None:
			if not self.stack[-1]["rows"]:
				self.stack[-1]["rows"].append([])
			self.stack[-1]["rows"][-1].append((re.sub(r"\s+", " ", "".join(self.cell["text"])).strip(), self.cell["bold"]))
			self.cell = None
		elif tag in ("strong", "b"):
			self.bold = max(0, self.bold - 1)

	def handle_data(self, data):
		if self.skip:
			return
		if self.cell is not None:
			self.cell["text"].append(data)
			if self.bold and data.strip():
				self.cell["bold"] = True
		elif self.caption is not None:
			self.caption.append(data)


HTML_LIMIT = 8 * MB


def html_tables(data):
	"""[{"caption": text, "rows": [[(cell text, bold), ...], ...]}] of the tables of an HTML page (bytes or text),
	inner tables before the table around them; standard library only (html.parser)."""
	if isinstance(data, bytes):
		data = data.decode("utf-8", "replace")
	if len(data) > HTML_LIMIT:
		raise ValueError(f"more than {HTML_LIMIT} characters of HTML")
	parser = _Tables()
	parser.feed(data)
	parser.close()
	return parser.tables


# --- the check of terrestrial.xml: {"sites": {site name: set of channels}, "channels": set, "frequencies": set (kHz)} ---

def empty():
	return {"sites": {}, "channels": set(), "frequencies": set()}


def add(data, site, channel, khz=None, country=None):
	if channel is None and khz is None:
		return
	if khz is None:
		khz = uhf_frequency(channel, country)
	if channel is None and khz is not None:
		channel = channel_of(khz, country)
	if channel is not None:
		data["sites"].setdefault(site, set()).add(channel)
		data["channels"].add(channel)
	if khz:
		data["frequencies"].add(khz)


def feed_sites(path):
	"""The check data of a terrestrial feed (dvbgen/official/network_feed.py): the name of every network (the site) and
	the channel of every line. For a source the check reads from the maintainers' feed (Source.feed)."""
	from . import network_feed
	data = empty()
	for line in network_feed.read(path)[1]:
		country = line.network.split("-", 1)[0]
		add(data, line.name, channel_of(line.frequency, country), country=country)
	return data


def whole(value):
	try:
		return int(str(value).strip().lstrip("Kk"))
	except (TypeError, ValueError):
		return None


@dataclass
class Source:
	"""A transmitter list terrestrial.xml is checked against (information only)."""
	country: str  # ISO 3166-1 alpha-2
	name: str
	page: str  # human-readable page of the source
	file: str  # file name in the folder of the check (a folder for several files)
	terms: str
	attribution: str
	# Where the files of the source are. The check downloads nothing: it reads feed or workflow_feed.
	direct: tuple = ()  # file URLs
	index: str = None  # page that links the files (pattern below)
	pattern: str = None
	read: object = None  # path -> the check data above
	# The feed of the maintainers the check reads (inputs/feeds/<feed>, e.g.
	# "terrestrial/cz-ctu.json"): for a source only they can read (FeedSource.maintainers).
	feed: str = None
	# The feed of the workflow cables-terrestrial-sources made from the same list (e.g. "terrestrial/fi-traficom.json").
	# The check reads that feed and asks the source nothing, so a source is asked once a week, not twice, and one record
	# (cables-terrestrial/requests.json of the cache branch) has every request.
	workflow_feed: str = None


# Weights of the feeds when they vote (dvbgen/official/vote.py): an official terrestrial list
# (regulator or multiplex operator) 2, the scan values a cable provider publishes 1.5. For comparison:
# dtv-scan-tables 1, receiver scans at most 3.
WEIGHTS = {TERRESTRIAL: 2.0, CABLE: 1.5, ATSC: 2.0}
# What the lines of a source rest on (FeedSource.basis). It changes no list and no vote: it is in metadata/sources-quality.json, the
# JSON files and the website, so that a user knows what "in use" means there.
BASES = {
	"plan": "an official plan or assignment, not confirmed on the air",
	"operator": "the list of the provider, the broadcaster or the network operator itself",
	"measurement": "received off the air",
}
MAX_FILES = 20  # files of one source of several files
PAGE_LIMIT = 4 * MB  # a page that links the file


def file_name(url, kind):
	"""The name a linked file of a source of several files gets: the last part of its path; a page address that ends
	in "/" or has no extension of its own gets ".<kind>", so the parser finds it."""
	base = url.split("?", 1)[0].split("#", 1)[0].rstrip("/").rsplit("/", 1)[-1]
	base = re.sub(r"[^A-Za-z0-9._-]", "-", base)  # "F%C3%B6lz.pdf": the name of a file here has plain letters only
	return base if base.endswith("." + kind) else f"{base}.{kind}"


@dataclass(frozen=True)
class Multiplexes:
	"""A fact about the country, declared for one complete feed: every site of the list has `count`
	channels (1: the country has one multiplex), since `since` (ISO date), as `reference` says at `url`. It replaces
	the rule that a complete list with mostly single-channel sites is refused (dvbgen/official/complete.py); every
	other check of a complete list still applies."""
	count: int
	since: str
	reference: str
	url: str

	def __post_init__(self):
		if type(self.count) is not int or self.count < 1:
			raise ValueError("Multiplexes.count must be a whole number of 1 or more")
		if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(self.since)):
			raise ValueError("Multiplexes.since must be a date (YYYY-MM-DD)")
		if not str(self.reference).strip():
			raise ValueError("Multiplexes.reference must say who states the fact")
		if not str(self.url).startswith("https://"):
			raise ValueError("Multiplexes.url must be an https address")


@dataclass
class FeedSource:
	"""A list that becomes a cable or terrestrial feed (dvbgen/official/feeds.py)."""
	name: str  # "<country>-<source>", lower case: the source name in the feed, the report and sources/<folder>/
	country: str  # ISO 3166-1 alpha-2
	delivery: str
	title: str
	page: str  # the human-readable page of the source
	url: str  # the file (or, with pattern, the page that links it)
	kind: str  # the extension of the file: "csv", "html", "json", "ods", "pdf", "txt", "xls", "xlsx" or "zip"
	limit: int  # bytes
	parse: object  # (bytes, text for a PDF, or {file name: path} for multi; stats Counter) -> [network_feed.Line]
	terms: str
	attribution: str
	pattern: str = None  # a link on the page url: the file is the first link that matches
	multi: bool = False  # with pattern: every link that matches is a file of the source (all of them, or none)
	files: tuple = ()  # with multi: (file name, URL) of files that are always part of the source (next to pattern, or alone)
	# With multi: (page URL, pattern, prefix) of other pages that link one more file of the source each: the first link that
	# matches, with prefix before what the pattern takes of it.
	linked: tuple = ()
	start_values: bool = False  # only start values for a network scan (a provider's scan instructions), not a full list
	# Delivered by the maintainers (inputs/feeds/<folder>/<name>.json of this repository),
	# never fetched by the workflow: a page GitHub Actions can not read or robots.txt refuses.
	maintainers: bool = False
	# The list covers every multiplex of the country (national, regional and local) at the sites it names, so a
	# line of the open lists in one of its regions that it does not have is no longer confirmed (dvbgen/official/
	# complete.py). Set per source after the checks in docs/sources/cables-terrestrial-official.md, "Complete lists".
	# False removes nothing.
	complete: bool = False
	# The number of multiplexes per site the country has (Multiplexes), for a complete list of a country with
	# fewer than two: without it such a list is refused as one that reads one multiplex per site only.
	multiplexes: Multiplexes = None
	# For a complete list with many genuine local stations of one channel each (a licence list: pl-uke), the reason, in
	# words: the single-channel rule is then replaced by "at least MIN_SITES sites with two channels or more, and a
	# guard baseline" (dvbgen/official/complete.py).
	local_sites: str = None
	basis: str = None  # what its lines rest on, one of BASES; None: not known, or a register that does not say it
	max_files: int = MAX_FILES  # with multi: at most this many files (a source with more pages than MAX_FILES)
	# With multi: the names of files the source may not have (HTTP 404, or an answer reduce() refuses): the others are used, and
	# the parser decides whether it can do without. A refusal or a bot check always ends the round.
	may_miss: tuple = ()
	# False: robots.txt is not read for this source, one request to its interface for automated queries (at-rtr).
	robots: bool = True
	# A source that wants a key: the name of the environment variable that has it (a secret of the workflow), and
	# function(key) -> bytes, the body of its one request (POST, JSON). Without the key the source waits (feeds.fetch).
	key: str = None
	request: object = None
	# A strict least time between two requests (a datetime.timedelta), also for a source named by a
	# person (at-rtr: 7 days). None: the rule for every source, at most once a week (feeds.WEEKLY); feeds.fetch keeps a
	# record of every request, failed ones too, in the cache branch.
	min_interval: object = None
	# With multi: function(bytes) -> bytes, what is kept of every downloaded file (feeds._fetch_multi), for a source whose files
	# also have what this project must not store, such as contact persons (us-fcc). ValueError: not the expected file.
	reduce: object = None
	# A source that publishes only what is new, one file per edition on the page url (pattern: the stamp in the name of a file): the stamp
	# up to which the plan in curated/ has everything. The workflow reads the files after it, each once (dvbgen/official/journal.py).
	journal: str = None

	@property
	def weight(self):
		return WEIGHTS[self.delivery]

	@property
	def raw(self):
		"""The downloaded file in the fetch folder (a folder of files for multi)."""
		return self.name if self.multi else f"{self.name}.{self.kind}"

	@property
	def feed(self):
		"""The path of the feed in the feeds folder and zip: cables/<name>.json or terrestrial/<name>.json."""
		return f"{FOLDERS[self.delivery]}/{self.name}.json"

	def _absolute(self, link, page=None):
		"""The address of a link on a page (without one: self.url)."""
		link = urljoin(page or self.url, link.replace("&amp;", "&"))
		if not link.startswith("https://"):
			raise ValueError("the link to the file is not https")
		return link

	def file_url(self, page_html):
		"""The file URL from the page that links it (pattern), absolute."""
		m = re.search(self.pattern, page_html)
		if not m:
			raise ValueError("no link to the file on the page")
		return self._absolute(m.group(1))

	def file_urls(self, page_html):
		"""Every file URL the page links (pattern; multi), absolute, each once, sorted; at most max_files."""
		links = sorted({self._absolute(m) for m in re.findall(self.pattern, page_html)})
		if not links:
			raise ValueError("no links to the files on the page")
		if len(links) > self.max_files:
			raise ValueError(f"{len(links)} file links on the page, more than {self.max_files}")
		return links

	def linked_entry(self, page, pattern, prefix, page_html):
		"""(file name, URL) of the file another page links (linked)."""
		m = re.search(pattern, page_html)
		if not m:
			raise ValueError(f"no link to the file on {page}")
		url = self._absolute(prefix + m.group(1), page)
		return file_name(url, self.kind), url

	def file_entries(self, page_html=None):
		"""[(file name, URL)] of a source of several files (multi): the links of the page that match pattern (named
		after the last part of their path, file_name), then the fixed files; at most max_files."""
		entries = [(file_name(u, self.kind), u) for u in self.file_urls(page_html)] if self.pattern else []
		entries += [(name, self._absolute(url)) for name, url in self.files]
		if not entries:
			raise ValueError("no files")
		if len(entries) > self.max_files:
			raise ValueError(f"{len(entries)} files, more than {self.max_files}")
		return entries
