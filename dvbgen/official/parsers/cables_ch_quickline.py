"""Switzerland, cable: Quickline, "Frequenzliste" of its partner networks (PDF), linked from one page (the address has the
date of the edition, so the links are taken from the page at every run).

One row per programme: service ID, name, TSID, frequency (kHz), "QAM256", and at the top "NID=566, ggsnet". One line per
frequency with its TSID and network ID: a full list. The lists have no symbol rate, and a cable tuner needs one. So only
the partner networks are read that an open list has already: the symbol rate is the one that list gives for every line of
the same network (NETWORKS), so it is no confirmation of it. The lists of the other partner networks (19 of the 22 on
2026-12-23) are not read.
"""
import re
from dataclasses import dataclass

from .. import fetch
from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "CH"
PAGE = "https://www.quickline.ch/tv/frequenzlisten"
NETWORK_ID = re.compile(r"\bNID=(\d{1,5}),")
ROW = re.compile(r"\s(\d{1,5})\s{1,20}(\d{6})\s{1,10}QAM(\d{2,3})\b")


@dataclass(frozen=True)
class Partner:
	name: str  # as the open list has it (its network key is the one of that list)
	nid: int  # of the document: another one is another list
	symbol_rate: int  # kBd, from the open list `source`
	source: str


NETWORKS = {
	"evolon-region-aarberg": Partner("Quickline EW Aarberg", 563, 6900, "dtv-scan-tables"),
	"ggsnet": Partner("Quickline GGSNet", 566, 6900, "oe-alliance"),
	"intergga": Partner("interGGA", 555, 6900, "dtv-scan-tables"),
}


def lines_of(text, partner):
	"""text: pdftotext -layout of one list. -> [Line], one per frequency."""
	found = sorted({int(n) for n in NETWORK_ID.findall(text)})
	if found != [partner.nid]:
		raise ValueError(f"expected the network ID {partner.nid}, found {', '.join(map(str, found)) or 'none'}: has the document changed?")
	found = {}
	for tsid, khz, qam in ROW.findall(text):
		if int(qam) not in QAM or not 110000 <= int(khz) <= 1100000:
			raise ValueError(f"{khz} kHz with QAM{qam} is no line of a cable network")
		if found.setdefault(int(khz), (int(tsid), int(qam))) != (int(tsid), int(qam)):
			raise ValueError(f"{khz} kHz has two transport streams or modulations")
	if not found:
		raise ValueError("no programmes with a frequency")
	return [make_line(CABLE, COUNTRY, partner.name, cable_values(khz, partner.symbol_rate, qam), tsid=tsid, nid=partner.nid)
		for khz, (tsid, qam) in sorted(found.items())]


def parse(files, stats):
	"""files: {file name: path} of the PDF files. -> [Line]; ValueError when one of NETWORKS is missing or changed."""
	out = []
	for slug, partner in NETWORKS.items():
		path = next((p for n, p in files.items() if n.endswith(f"_{slug}.pdf")), None)
		if path is None:
			raise ValueError(f"the list of {slug} is missing")
		with open(path, "rb") as f:
			text = fetch.pdf_text(f.read())
		try:
			out += lines_of(text, partner)
		except ValueError as e:
			raise ValueError(f"{slug}: {e} (has the document changed?)") from None
	return out


FEED = FeedSource("ch-quickline", COUNTRY, CABLE, "Quickline, Frequenzlisten of three partner networks (PDF)", PAGE, PAGE, "pdf",
	10 * MB, parse, "no terms of use stated (© Quickline); only facts are taken; the symbol rate is from the lists of these networks in "
	"oe-alliance and dtv-scan-tables", "Source: Quickline (symbol rate: oe-alliance and dtv-scan-tables)",
	pattern=r'href="(/download/f/[\w/]+/\d{8}-frequenzliste_(?:' + "|".join(NETWORKS) + r')\.pdf)"', multi=True, basis="operator")
