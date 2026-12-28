"""For German channel lists with a block per cable channel: the frequency of a channel name, one line per frequency without any
guess, and the form that SAT-Kabel and GAG Burgstädt share (cables_de_satkabel.py, cables_de_burgstaedt.py).

A block starts with the channel at the left margin. The values are in it in one of two ways, and the programmes are next to them:

	S 21/ 306 MHz    Channel A        Channel B            K 36             Channel A        Channel B
	6900/ 256 QAM    Channel C                             594 MHz/ 256 QAM Channel C

In the second way the symbol rate is only at the top of the document ("Symbolrate 6900"). A plan of the programme numbers ("LCN - Plan")
can follow the blocks.
"""
import re

from ..common import CABLE, QAM, cable_values, left_out
from ..network_feed import make_line

SYMBOL_RATES = (6111, 6875, 6900)
HEAD = re.compile(r"^ ?([DSK]) ?(\d{2,3})(?: ?/ ?(\d{3}) MHz)?(?=\s|$)", re.M)
VALUES = re.compile(r"^ ?(?:(\d{4})|(\d{3}) MHz)/ ?(\d{2,3}) QAM\b", re.M)
TURNED = re.compile(r"^( ?)(\d{2,3}) QAM / (\d{4})\b", re.M)  # a slip in one block: "256 QAM / 6900"
RATE = re.compile(r"\bSymbolrate (\d{4})\b")
PLAN = re.compile(r"^\s*LCN - Plan\b", re.M)
REMARK = re.compile(r"^\s*(?:\*?nur mit Abonn|Testkanal - ).*$", re.M)  # it can share its line with a programme of a block that has more


def channel_mhz(letter, number):
	"""The centre frequency (MHz) of a channel name, None for no channel. S2 to S20 are 7 MHz wide, the others 8 MHz. From 100 on, D is
	the frequency itself ("D 122"); below it is a digital UHF channel, as K."""
	if letter == "S":
		return 114 + 7 * (number - 2) if 2 <= number <= 20 else 306 + 8 * (number - 21) if 21 <= number <= 41 else None
	if letter == "D" and number >= 100:
		return number
	return 474 + 8 * (number - 21) if letter in "DK" and 21 <= number <= 69 else None


def strict_lines(country, name, rows, nid=None):
	"""rows: (MHz, symbol rate in kBd, QAM). -> [Line] of one network, by frequency. ValueError for a value that is none of a German cable
	network, and for a frequency with two sets of values."""
	found = {}
	for mhz, rate, qam in rows:
		if not 110 <= mhz <= 862 or rate not in SYMBOL_RATES or qam not in QAM:
			raise ValueError(f"{mhz} MHz, {rate} kBd, {qam}-QAM: no values of a German cable network")
		if found.setdefault(mhz, (rate, qam)) != (rate, qam):
			raise ValueError(f"{mhz} MHz has two sets of values")
	if not found:
		raise ValueError("no frequencies (has the document changed?)")
	return [make_line(CABLE, country, name, cable_values(mhz * 1000, *found[mhz]), nid=nid) for mhz in sorted(found)]


def lines_of_blocks(text, country, name, place, stats, least, nid=None):
	"""text: pdftotext -layout of one document; place: what its top must say; least: fewer channels are refused. -> [Line], one per channel
	with programmes. ValueError when a block or a value is not understood."""
	text = TURNED.sub(r"\1\3/ \2 QAM", text.replace("\f", ""))
	plan = PLAN.search(text)
	text = text[:plan.start()] if plan else text
	starts = list(HEAD.finditer(text))
	top = text[:starts[0].start()] if starts else text
	if place not in top or "mit DVB-C empfangbare Programme" not in top:
		raise ValueError(f"not the channel list of {place}")
	rates = {int(r) for r in RATE.findall(top)}
	rows = []
	for m, end in zip(starts, [*(s.start() for s in starts[1:]), len(text)]):
		block = text[m.start():end]
		channel = f"{m[1]} {m[2]}"
		values = VALUES.findall(block)
		if len(values) != 1 or block.count("MHz") != 1 or block.count(" QAM") != 1:
			raise ValueError(f"{channel}: not one frequency and one modulation")
		(rate, mhz, qam), = values
		if bool(m[3]) == bool(mhz) or not rate and len(rates) != 1:
			raise ValueError(f"{channel}: not one frequency and one symbol rate")
		mhz, rate = int(m[3] or mhz), int(rate) if rate else min(rates)
		if channel_mhz(m[1], int(m[2])) != mhz:
			raise ValueError(f"{channel} is not at {mhz} MHz")
		if mhz in [r[0] for r in rows]:
			raise ValueError(f"{mhz} MHz is there twice")
		row = (mhz, rate, int(qam))
		if not REMARK.sub("", VALUES.sub("", HEAD.sub("", block))).strip():
			line, = strict_lines(country, name, [row], nid)
			left_out(stats, "left out: channels without programmes", "inactive", line, "the list has no programme for it")
			continue
		rows.append(row)
	if len(rows) < least:
		raise ValueError(f"{len(rows)} channels with programmes, fewer than {least} (has the document changed?)")
	return strict_lines(country, name, rows, nid)
