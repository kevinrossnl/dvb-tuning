"""Germany, cable: S+K ServiceKabel (Halle an der Saale), "digitaler TV-Empfang" (PDF, dated), linked from the service page.

A block per frequency: "306 MHz  Kanal: S 21 / Modulation: QAM 256", below 306 MHz mostly without a channel, then the programmes. The symbol
rate is in the heading of every page. One network, one line per frequency with programmes: a full list. A frequency with "zur Zeit nicht
belegt" is not in use. The frequencies are not on one 8 MHz raster (121, 262 and 306 MHz).
"""
import re

from ..common import CABLE, MB, FeedSource, left_out
from ..dated import set_day
from ._channelblocks import channel_mhz, strict_lines

COUNTRY = "DE"
PAGE = "https://www.servicekabel.de/service"
RATE = re.compile(r"\(Modulation QAM/Symbolrate (\d{4})\)")
START = re.compile(r"^\s*\d{2,4} ?MHz", re.M)
BLOCK = re.compile(r"^(\d{3}) ?MHz\s+(?:Kanal: ([SD]) (\d{2}) / )?Modulation: QAM (\d{2,3})[ \t]*\n")
FOOT = re.compile(r"^✳ Radioprogramme", re.M)
STAND = re.compile(r"\bStand (\d{2})\.(\d{4})\b")
FREE = "zur Zeit nicht belegt"
LEAST = 30


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	text = text.replace("\f", "")
	rates = {int(r) for r in RATE.findall(text)}
	starts = [m.start() for m in START.finditer(text)]
	if "digitaler TV-Empfang" not in text or len(rates) != 1 or text.count("MHz") != len(starts) or text.count("Modulation: ") != len(starts):
		raise ValueError("not one symbol rate, or a frequency without a block (has the document changed?)")
	rate, rows, seen = rates.pop(), [], set()
	for at, end in zip(starts, [*starts[1:], len(text)]):
		block = FOOT.split(text[at:end])[0].lstrip()
		m = BLOCK.match(block)
		if not m:
			raise ValueError(f"a block that is not understood: {block.splitlines()[0][:60]!r}")
		mhz, qam = int(m[1]), int(m[4])
		if mhz in seen or m[2] and channel_mhz(m[2], int(m[3])) != mhz:
			raise ValueError(f"{mhz} MHz is there twice, or is not its channel")
		seen.add(mhz)
		programmes = block[m.end():].strip()
		if not programmes:
			raise ValueError(f"{mhz} MHz: no programmes, and not marked as free")
		if FREE in programmes:
			if programmes != FREE:
				raise ValueError(f"{mhz} MHz: free, but with programmes")
			line, = strict_lines(COUNTRY, "S+K ServiceKabel", [(mhz, rate, qam)])
			left_out(stats, "left out: not in use", "inactive", line, "the list says that it is not in use now")
			continue
		rows.append((mhz, rate, qam))
	if len(rows) < LEAST:
		raise ValueError(f"{len(rows)} frequencies in use, fewer than {LEAST} (has the document changed?)")
	set_day(stats, *(f"{year}-{month}" for month, year in STAND.findall(text)))
	return strict_lines(COUNTRY, "S+K ServiceKabel", rows)


FEED = FeedSource("de-servicekabel", COUNTRY, CABLE, "S+K ServiceKabel, Digitales TV-Angebot (PDF)", PAGE, PAGE, "pdf", 10 * MB, parse,
	"imprint: no use of its texts and graphics in other publications without consent (© S+K ServiceKabel GmbH); only facts are taken",
	"Source: S+K ServiceKabel GmbH",
	pattern=r'href="((?:https://www\.servicekabel\.de)?/wp-content/uploads/\d{4}/\d{2}/Programmuebersicht-digitaler-TV-Empfang[^"/]{0,60}\.pdf)"',
	basis="operator")
