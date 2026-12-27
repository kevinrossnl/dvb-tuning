"""Germany, cable: MDCC (Magdeburg), "TV-Programmangebot und Frequenzliste" (two PDFs with a fixed address, dated).

MDCC is moving its network to another channel raster and keeps two lists of the same date, with the same programmes on other
frequencies:
- tv-programme_kanalrasterumstellung.pdf, the one its download page links: network "MDCC Magdeburg". Programme and
  frequency; the modulation and the symbol rate of all of them are in one sentence at the top.
- tv-programme.pdf, the raster of before: network "MDCC Magdeburg (old channel raster)". Every programme with frequency,
  modulation and symbol rate.
The documents do not say which streets have which raster. One line per frequency, both are full lists of the television
programmes.
"""
import re

from .. import fetch
from ..common import CABLE, MB, FeedSource
from ._frequencylist import lines_of

COUNTRY = "DE"
PAGE = "https://www.mdcc.de/privatkunden/service/hilfe/downloadcenter"
FOLDER = "https://www.mdcc.de/media/uploads/formular/20_tv/"
NEW, OLD = "tv-programme_kanalrasterumstellung.pdf", "tv-programme.pdf"
FOR_ALL = re.compile(r"Bei allen TV-Sendern kommt die QAM-Modulation (\d{2,3}) und die Symbolrate (\d{4}) zum Einsatz")
FREQUENCY = re.compile(r"[^\w\s]\s{1,60}(\d{3})(?=\s|$)", re.M)  # after the leader (dots, or a character of the font) of the name
ROW = re.compile(r"\s(\d{3})\s{1,20}(\d{2,3})\s{1,20}(\d{4})(?=\s|$)", re.M)


def new_rows(text):
	"""text: pdftotext -layout of the list of the new raster. -> [(MHz, symbol rate, QAM)]."""
	m = FOR_ALL.search(text)
	if not m:
		raise ValueError(f"{NEW}: no modulation and symbol rate for all programmes (has the document changed?)")
	return [(mhz, m.group(2), m.group(1)) for mhz in FREQUENCY.findall(text)]


def old_rows(text):
	"""The same of the list of the old raster."""
	return [(mhz, rate, qam) for mhz, qam, rate in ROW.findall(text)]


def parse(files, stats):
	"""files: {file name: path} of the two PDF files. -> [Line]."""
	out = []
	for file, name, rows in ((NEW, "MDCC Magdeburg", new_rows), (OLD, "MDCC Magdeburg (old channel raster)", old_rows)):
		if file not in files:
			raise ValueError(f"{file} is missing")
		with open(files[file], "rb") as f:
			out += lines_of(COUNTRY, name, rows(fetch.pdf_text(f.read())), stats)
	return out


FEED = FeedSource("de-mdcc", COUNTRY, CABLE, "MDCC, TV-Programmangebot und Frequenzliste (two PDFs)", PAGE, PAGE, "pdf", 10 * MB, parse,
	"no terms of use stated (© MDCC GmbH); only facts are taken", "Source: MDCC GmbH",
	multi=True, files=((NEW, FOLDER + NEW), (OLD, FOLDER + OLD)), basis="operator")
