"""Zimbabwe, terrestrial: the plan of digital television of the Broadcasting Authority of Zimbabwe (BAZ) in the Zimbabwean Government Gazette of 23 May 2025,
a PDF (FEED.maintainers).

The gazette has the plan twice, 48 sites with four channels each:
- General Notice 1009, the frequency allotment plan: per channel its use, "Public", "Private", "Reserved 1" and "Reserved 2". This is what is read;
- General Notice 1008, the licence area plan: the same channels as networks 3 to 6, and the system: DVB-T2 (Statutory Instrument 26 of 2020).

One region per site with its public and its private channel. The two reserved ones have no use yet: they go to the feed as "planned" and are in no list. It is
a plan, no measurement: which sites are built is not in it. So the country gets a scan list (21 to 48) and no list of the channels in use.

A channel is in no list ("implausible" in the feed) when the two notices give another one for the same place in the plan, or when its frequency is not the one of
the channel: nothing says which of the two numbers is the misprint. On 23 May 2025 that were the public channels of Bulawayo (34 and 24) and Marondera (30 with 576 MHz).

Nothing is guessed: ValueError, and the feed of before stays, for another edition of the gazette, no DVB-T2, another number of sites or uses of a site, a channel
outside 21 to 48 or twice at a site, or more than MAX_DOUBTS of such channels.
"""
import re

from ..common import MB, SYSTEM_DVB_T2, TERRESTRIAL, FeedSource, any_values, left_out, terrestrial_values
from ..network_feed import make_line

COUNTRY = "ZW"
PAGE = "https://www.zbcnews.co.zw/"
URL = "https://www.zbcnews.co.zw/wp-content/uploads/2025/05/Government-Gazette-Vol.-23-5-2025-FINAL.pdf"
EDITION = re.compile(r"Zimbabwean Government Gazette, 23rd May, 2025")
STANDARD = re.compile(r"digital television transmission standard shall be the Second-Generation[^.]{0,60}\(DVB-T2\)")
LICENCE, ALLOTMENT = (re.compile(rf"NATIONAL DIGITAL TERRESTRIAL TELEVISION BROADCASTING {name} PLAN(.*?)^\s*Schedule 2\s*$", re.S | re.M)
	for name in ("LICENCE AREA", "FREQUENCY ALLOTMENT"))
USES = ("Public", "Private", "Reserved 1", "Reserved 2")
IN_LISTS = USES[:2]
SITES, FIRST, LAST = 48, 21, 48
MAX_DOUBTS = 4
SITE = r"(?P<site>\S.*?)\s+\d\d\.\d+\s+-\d\d\.\d+"
ROW = re.compile(rf"^\s*(?:{SITE}|(?P<other>\([^()]+\)))?\s*(?P<channel>\d\d)\s+(?P<mhz>\d{{3}})\s+(?P<use>{'|'.join(USES)})(?:\s+\d\d)?\s*$")
PAIR = re.compile(r"(?<![\d.])(\d\d)\s+(\d{3})(?![\d.])")


def section(pattern, text):
	m = pattern.search(text)
	if not m:
		raise ValueError("one of the two plans of digital television is not there (has the document changed?)")
	return m[1]


def allotments(text):
	"""{site: [(channel, MHz)] in the order of USES}, from the frequency allotment plan."""
	sites, uses = [], []
	for line in text.splitlines():
		if not re.search(r"\b(?:Public|Private|Reserved)\b", line):
			continue
		m = ROW.match(line)
		if not m or bool(m["site"]) != (m["use"] == USES[0]) or (not sites and not m["site"]):
			raise ValueError(f"a row that can not be read: {' '.join(line.split())[:80]!r}")
		if m["site"]:
			sites.append([m["site"], []])
			uses.append([])
		if m["other"]:  # the second name of the site, under the first
			sites[-1][0] += f" {m['other']}"
		sites[-1][1].append((int(m["channel"]), int(m["mhz"])))
		uses[-1].append(m["use"])
	found = dict((name, rows) for name, rows in sites)
	if len(sites) != SITES or len(found) != SITES or any(tuple(u) != USES for u in uses):
		raise ValueError(f"{len(found)} sites instead of {SITES}, or one without its four channels (has the document changed?)")
	for name, rows in found.items():
		channels = [c for c, _mhz in rows]
		if len(set(channels)) != len(channels) or not all(FIRST <= c <= LAST for c in channels):
			raise ValueError(f"{name}: a channel twice, or one outside {FIRST} to {LAST}")
	return found


def licensed(text):
	"""The channels of the licence area plan, four per site in the order of the sites. Its other columns stand between the lines, so they are not read."""
	found = [int(c) for c, mhz in PAIR.findall(text) if 470 < int(mhz) < 694 and FIRST <= int(c) <= LAST]
	if len(found) != SITES * len(USES):
		raise ValueError(f"{len(found)} channels in the licence area plan instead of {SITES * len(USES)} (has the document changed?)")
	return found


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	if not EDITION.search(text) or not STANDARD.search(re.sub(r"\s+", " ", text)):
		raise ValueError("not the gazette of 23 May 2025 with the plan of digital television in DVB-T2")
	plan, check = allotments(section(ALLOTMENT, text)), iter(licensed(section(LICENCE, text)))
	out, doubts = [], 0
	for name, rows in plan.items():
		for use, (channel, mhz) in zip(USES, rows):
			other = next(check)
			line = make_line(TERRESTRIAL, COUNTRY, name, any_values(mhz * 1000, COUNTRY, SYSTEM_DVB_T2))
			if other != channel or mhz * 1000 != terrestrial_values(channel=channel, country=COUNTRY)["centre_frequency"] // 1000:
				doubts += 1
				note = f"the plans of the gazette give channel {channel} and channel {other}" if other != channel else f"the gazette gives channel {channel} with {mhz} MHz"
				left_out(stats, "channels the gazette is not clear about", "implausible", line, note)
			elif use not in IN_LISTS:
				left_out(stats, "reserved channels", "planned", line, "reserved in the plan, for no use yet")
			else:
				out.append(line)
	if doubts > MAX_DOUBTS:
		raise ValueError(f"{doubts} channels that are not clear, at most {MAX_DOUBTS} expected (has the document changed?)")
	from ...networks import scan_list_name
	return out + [make_line(TERRESTRIAL, COUNTRY, scan_list_name(COUNTRY), terrestrial_values(channel=c, system=SYSTEM_DVB_T2, country=COUNTRY)) for c in range(FIRST, LAST + 1)]


FEED = FeedSource("zw-baz", COUNTRY, TERRESTRIAL, "BAZ, frequency allotment plan of digital television (Government Gazette, PDF)", PAGE, URL, "pdf", 10 * MB, parse,
	"no terms in the document; only facts are taken", "Source: Broadcasting Authority of Zimbabwe (BAZ), Zimbabwean Government Gazette of 23 May 2025, General Notices 1008 and 1009",
	maintainers=True, basis="plan")
