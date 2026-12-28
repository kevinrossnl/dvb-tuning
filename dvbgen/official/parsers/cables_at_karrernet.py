"""Austria, cable: KarrerNet (St. Florian, Upper Austria), "Digitalkabelfernsehkanäle" (PDF, dated), linked from its download page. The
site answers a request for robots.txt with an error page, so the maintainers deliver the feed (FEED.maintainers).

A table of programmes in blocks. Next to every block stand, below each other, its channel ("S 26"), its frequency ("346 MHz", at two channels
without the unit) and its modulation ("QAM 256"). One symbol rate ("Symbolrate 6900"). One network ("KarrerNet", as in the open lists),
one line per frequency. A channel that is reserved ("res") and has no programmes stays in the feed with a status.
"""
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values, left_out
from ..dated import set_day
from ..network_feed import make_line

COUNTRY = "AT"
PAGE = "https://www.karrernet.at/service/downloadmenue/kabel-tv"
SYMBOL_RATE = re.compile(r"\bSymbolrate (\d{4})\b")
VERSION = re.compile(r"\bVersion ([^\W\d_]{3,9} \d{4})\b")
CHANNEL = re.compile(r"\s([CS]) ?(\d{2})(?=\s{2,}(?:TP\b|div\b)|\s*$)")
FREQUENCY = re.compile(r"(?:^|\s{2})(\d{3})(?: MHz)?\s*$")
MODULATION = re.compile(r"\sQAM (\d{2,3})\s*$")
PROGRAMME = re.compile(r"^\s{0,4}\d{1,3}\s{1,4}\S")
RESERVED = re.compile(r"^\s+res\s")


def channel_mhz(band, number):
	"""The centre frequency of a channel (MHz), an 8 MHz raster; None for no channel."""
	if band == "C":
		return 306 + 8 * number if 21 <= number <= 69 else None
	return 138 + 8 * number if 21 <= number <= 41 else None


def blocks(text):
	"""[{"channel": (band, number), "mhz", "qam", "programmes", "reserved"}] in the order of the document."""
	out, programmes = [], 0
	for row in re.split(r"[\n\f]", text):
		m = CHANNEL.search(row)
		if m:
			out.append({"channel": (m.group(1), int(m.group(2))), "programmes": 0, "reserved": bool(RESERVED.match(row))})
		if PROGRAMME.match(row):
			programmes += 1
			if out:
				out[-1]["programmes"] += 1
		for name, pattern in (("mhz", FREQUENCY), ("qam", MODULATION)):
			m = pattern.search(row)
			if m and not CHANNEL.search(row):
				if not out or name in out[-1]:
					raise ValueError(f"a value ({name}) without its channel (has the document changed?)")
				out[-1][name] = int(m.group(1))
	if not programmes:
		raise ValueError("no programmes (has the document changed?)")
	return out


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	rates = set(SYMBOL_RATE.findall(text))
	if len(rates) != 1:
		raise ValueError(f"{len(rates)} symbol rates instead of one (has the document changed?)")
	rate, out, seen = int(rates.pop()), [], set()
	for b in blocks(text):
		label = "%s%02d" % b["channel"]
		if b.get("qam") not in QAM or "mhz" not in b:
			raise ValueError(f"channel {label} has no frequency or no modulation (has the document changed?)")
		if channel_mhz(*b["channel"]) != b["mhz"] or b["mhz"] in seen:
			raise ValueError(f"channel {label} and {b['mhz']} MHz do not agree, or are in it twice (has the document changed?)")
		seen.add(b["mhz"])
		line = make_line(CABLE, COUNTRY, "KarrerNet", cable_values(b["mhz"] * 1000, rate, b["qam"]))
		if b["reserved"]:
			left_out(stats, "left out: reserved, without programmes", "inactive", line, "reserved, without programmes", channel=label)
			continue
		if not b["programmes"]:
			raise ValueError(f"channel {label} has no programmes (has the document changed?)")
		out.append(line)
	version = VERSION.search(text)
	set_day(stats, version and version.group(1))
	return out


FEED = FeedSource("at-karrernet", COUNTRY, CABLE, "KarrerNet, Digitalkabelfernsehkanäle (PDF)", PAGE, PAGE, "pdf", 5 * MB, parse,
	"the imprint asks for written consent before the texts and works are reused; only facts are taken", "Source: KarrerNet", maintainers=True, basis="operator")
