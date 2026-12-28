"""Switzerland, cable: Quickline, "Frequenzliste" of its partner networks (PDF), linked from one page (the address has the
date of the edition, so the links are taken from the page at every run), and "Parameter der einzelnen Kabelnetze" (PDF), linked
from the page about television without a box. That page links the file at the host of its content system, which has no robots.txt
that can be read; the site has the same file under /download/, as it links the lists, so it is read there.

A list has one row per programme: service ID, name, TSID, frequency (kHz), "QAM256", and at the top "NID=566, ggsnet". One line per
frequency with its TSID and network ID: a full list. It has no symbol rate, and a cable tuner needs one. The parameters have it: one row
per network with the start frequency, the symbol rate, the modulation and the network ID. NETWORKS says which row belongs to which
list. The network ID alone does not say it (555 and 556 are used by several networks), so the name of the row counts too, and both
documents must give the same ID. The start frequency is not used: the lists are newer. A list or a row that is not in NETWORKS is not read.
"""
import re
from dataclasses import dataclass

from .. import fetch
from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..dated import set_day
from ..network_feed import make_line

COUNTRY = "CH"
PAGE = "https://www.quickline.ch/tv/frequenzlisten"
PARAMETER_PAGE = "https://www.quickline.ch/hilfe/tv/tv-ohne-box"
LIST = re.compile(r"(\d{4})(\d{2})(\d{2})-frequenzliste_-?([a-z0-9-]+)\.pdf")
PARAMETERS = "frequenzliste_parameter"
NETWORK_ID = re.compile(r"\bNID=(\d{1,5}),")
ROW = re.compile(r"\s(\d{1,5})\s{1,20}(\d{6})\s{1,10}QAM(\d{2,3})\b")
PARAMETER = re.compile(r"^(.{0,80}?)\s{2,80}(\d{6})\s{1,20}(\d)\.(\d{3})\s{1,20}(\d{2,3})QAM\s{1,20}Auto\s{1,20}(\d{5})\s*$")


@dataclass(frozen=True)
class Partner:
	name: str  # an open list has the first three, so those keep the name (and network key) of that list
	nid: int  # of both documents: another one is another list
	row: str  # the name of the network in the parameters


NETWORKS = {
	"evolon-region-aarberg": Partner("Quickline EW Aarberg", 563, "ewa energie wasser aarberg ag"),
	"ggsnet": Partner("Quickline GGSNet", 566, "ggsnet schwängimatt"),
	"intergga": Partner("interGGA", 555, "interGGA"),
	"energie-belp": Partner("Quickline Energie Belp", 557, "Energie Belp AG"),
	"evolon-region-lyss": Partner("Quickline Evolon Region Lyss", 553, "Energie Seeland AG"),
	"ews-energie": Partner("Quickline EWS Energie", 565, "EWS Energie AG"),
	"flims-electric": Partner("Quickline Flims Electric", 570, "Flims Electric AG"),
	"ga-herzogenbuchsee": Partner("Quickline GA Herzogenbuchsee", 554, "GA Buchsi AG"),
	"ga-weissenstein": Partner("Quickline GA Weissenstein", 550, "GA Weissenstein GmbH"),
	"gagnet-ag": Partner("Quickline GAGNET", 551, "Gemeinschaftsantennen-Anlage Region Grenchen AG"),
	"gb-muri": Partner("Quickline GB Muri", 558, "Gemeindebetriebe Muri"),
	"kfn-ag": Partner("Quickline KFN", 577, "KFN – Kabelfernsehen Nidwalden AG"),
	"lkw-glattfelden": Partner("Quickline LKW Glattfelden", 555, "Genossenschaft Licht- und Kraftwerke Glattfelden"),
	"localnet": Partner("Quickline Localnet", 556, "Localnet AG"),
	"qline-ostschweiz": Partner("Quickline QLine Ostschweiz", 555, "QLine Ostschweiz AG"),
	"quickline-muenchenbuchsee": Partner("Quickline Münchenbuchsee", 560, "Quickline Münchenbuchsee AG"),
	"renet": Partner("Quickline RENET", 555, "Renet AG"),
	"renet-willisau": Partner("Quickline RENET Willisau", 574, "Stadt Willisau SWK"),
	"swl-lenzburg": Partner("Quickline SWL Lenzburg", 556, "SWL Energie AG"),
	"valaiscom": Partner("Quickline Valaiscom", 562, "Valaiscom AG"),
	"yetnet": Partner("Quickline Yetnet", 564, "Yetnet Genossenschaftsverbund"),
	"ziknet": Partner("Quickline ziknet", 510, "Ziknet"),
}


def parameters(text):
	"""text: pdftotext -layout of the parameters. -> {name of the network: (symbol rate in kBd, network ID)}. A name of two
	lines has its values between them."""
	lines = [line.strip("\f") for line in text.splitlines() if line.strip()]
	out = {}
	for i, line in enumerate(lines):
		m = PARAMETER.match(line)
		if not m:
			if "QAM" in line:
				raise ValueError("a row of the parameters can not be read")
			continue
		name, _khz, thousands, rest, qam, nid = m.groups()
		name = name.strip() or f"{lines[i - 1].strip()} {lines[i + 1].strip() if i + 1 < len(lines) else ''}"
		if int(qam) not in QAM or name in out:
			raise ValueError(f"the row of {name[:60]} is there twice or has QAM{qam}")
		out[name] = (int(thousands + rest), int(nid))
	if not out:
		raise ValueError("no parameters of a network")
	return out


def lines_of(text, partner, symbol_rate):
	"""text: pdftotext -layout of one list. -> [Line], one per frequency."""
	found = sorted({int(n) for n in NETWORK_ID.findall(text)})
	if found != [partner.nid]:
		raise ValueError(f"expected the network ID {partner.nid}, found {', '.join(map(str, found)) or 'none'}")
	found = {}
	for tsid, khz, qam in ROW.findall(text):
		if int(qam) not in QAM or not 110000 <= int(khz) <= 1100000:
			raise ValueError(f"{khz} kHz with QAM{qam} is no line of a cable network")
		if found.setdefault(int(khz), (int(tsid), int(qam))) != (int(tsid), int(qam)):
			raise ValueError(f"{khz} kHz has two transport streams or modulations")
	if not found:
		raise ValueError("no programmes with a frequency")
	return [make_line(CABLE, COUNTRY, partner.name, cable_values(khz, symbol_rate, qam), tsid=tsid, nid=partner.nid)
		for khz, (tsid, qam) in sorted(found.items())]


def pdf(path):
	with open(path, "rb") as f:
		return fetch.pdf_text(f.read())


def parse(files, stats):
	"""files: {file name: path} of the PDF files. -> [Line]; ValueError when one of NETWORKS or its parameters is missing or changed."""
	lists, dates, params = {}, {}, None
	for name, path in sorted(files.items()):  # two editions of a list: the newest
		m = LIST.fullmatch(name)
		if name.startswith(PARAMETERS):
			params = path
		elif m and m.group(4) in NETWORKS:
			lists[m.group(4)], dates[m.group(4)] = path, "-".join(m.groups()[:3])
		else:
			stats["lists left out: a network that is not known"] += 1
	if params is None:
		raise ValueError("the document with the parameters is missing")
	try:
		rows = parameters(pdf(params))
	except ValueError as e:
		raise ValueError(f"parameters: {e} (has the document changed?)") from None
	out = []
	for slug, partner in NETWORKS.items():
		if slug not in lists:
			raise ValueError(f"the list of {slug} is missing")
		symbol_rate, nid = rows.get(partner.row, (None, None))
		if nid != partner.nid:
			raise ValueError(f"{slug}: the parameters have no row {partner.row!r} with the network ID {partner.nid} (has the document changed?)")
		try:
			out += lines_of(pdf(lists[slug]), partner, symbol_rate)
		except ValueError as e:
			raise ValueError(f"{slug}: {e} (has the document changed?)") from None
	set_day(stats, *dates.values())
	return out


FEED = FeedSource("ch-quickline", COUNTRY, CABLE, "Quickline, Frequenzlisten and parameters of its partner networks (PDF)", PAGE, PAGE, "pdf",
	10 * MB, parse, "no terms of use stated (© Quickline); only facts are taken", "Source: Quickline",
	pattern=r'href="(/download/f/[\w/]{1,100}/\d{8}-frequenzliste_[a-z0-9-]{1,60}\.pdf)"', multi=True, max_files=30, linked=((PARAMETER_PAGE,
	r'href="(?:https://a\.storyblok\.com|/download)(/f/[\w/]{1,100}/frequenzliste_parameter\w{0,40}\.pdf)"', "/download"),), basis="operator")
