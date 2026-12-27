"""Poland, cable: ZW Media (Zduńska Wola), "Wymogi techniczne telewizji cyfrowej" (DOCX), linked from the page with its documents (the
name of the file changes with the edition, so the link is taken from the page at every run).

The part about DVB-C gives every frequency in one line ("370 MHz, 378 MHz, ..."), the start frequency, "Symbol Rate ... 6900 ksym/s",
"Modulacja: QAM-256" and the network ID. One network ("ZW Media"), one line per frequency: a full list. The part after it is about the
DVB-T channels the network has on its cable too; they are no lines of cables.xml and are not read.
"""
import io
import re
import zipfile
from xml.etree import ElementTree as ET

from ... import download
from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "PL"
PAGE = "https://zwmedia.pl/dokumenty/"
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
CABLE_PART = "odbioru kablowej telewizji cyfrowej (DVB-C)"
OTHER_PART = "odbioru naziemnej telewizji cyfrowej (DVB-T)"
FREQUENCIES = re.compile(r"\d{3} MHz(?:, ?\d{3} MHz){1,200}")
START = re.compile(r"należy podać (\d{3}) MHz")
SYMBOL_RATE = re.compile(r"Symbol Rate.{0,200}?\b(\d{4}) ksym/s")
MODULATION = re.compile(r"\bModulacja: QAM-(\d{2,3})\b")
NETWORK_ID = re.compile(r"\bIdentyfikator sieci: (\d{1,5})\b")


def paragraphs(data):
	"""The text of every paragraph of a DOCX file (bytes), spaces made one."""
	with zipfile.ZipFile(io.BytesIO(data)) as z:
		xml = download.zip_member(z, "word/document.xml", 8 * MB)
	download.refuse_doctype(xml)
	texts = ("".join(t.text or "" for t in p.iter(WORD + "t")) for p in ET.fromstring(xml).iter(WORD + "p"))
	return [" ".join(t.split()) for t in texts]


def one(pattern, text, what):
	found = {int(n) for n in pattern.findall(text)}
	if len(found) != 1:
		raise ValueError(f"no single {what} in the part about DVB-C (has the document changed?)")
	return found.pop()


def parse(data, stats):
	"""data: the DOCX (bytes). -> [Line]; ValueError when the document has another form."""
	texts = paragraphs(data)
	first = [i for i, t in enumerate(texts) if CABLE_PART in t]
	after = [i for i, t in enumerate(texts) if OTHER_PART in t]
	if len(first) != 1 or len(after) != 1 or first[0] > after[0]:
		raise ValueError("not one part about DVB-C with one about DVB-T after it (has the document changed?)")
	part = texts[first[0]:after[0]]
	lists = [t for t in part if FREQUENCIES.fullmatch(t.rstrip(" ."))]
	if len(lists) != 1:
		raise ValueError("no single line with the frequencies in MHz (has the document changed?)")
	freqs = [int(n) for n in re.findall(r"\d{3}", lists[0])]
	text = "\n".join(part)
	rate, qam = one(SYMBOL_RATE, text, "symbol rate"), one(MODULATION, text, "modulation")
	if qam not in QAM or len(set(freqs)) != len(freqs) or one(START, text, "start frequency") not in freqs:
		raise ValueError("the modulation, a frequency given twice or the start frequency is not right (has the document changed?)")
	nid = one(NETWORK_ID, text, "network ID")
	return [make_line(CABLE, COUNTRY, "ZW Media", cable_values(f * 1000, rate, qam), nid=nid) for f in sorted(freqs)]


FEED = FeedSource("pl-zwmedia", COUNTRY, CABLE, "ZW Media, Wymogi techniczne telewizji cyfrowej (DOCX)", PAGE, PAGE, "docx", 4 * MB, parse,
	"no licence stated (© ZW Media); the site asks to name ZW Media, Zduńska Wola; only facts are taken", "Source: ZW Media, Zduńska Wola", basis="operator",
	pattern=r'href="((?:https://zwmedia\.pl)?/[^"\s]{1,200}/WYMOGI-TECHNICZNE-TELEWIZJI-CYFROWEJ[^"/\s]{0,100}\.docx)"')
