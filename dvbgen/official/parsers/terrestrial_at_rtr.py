"""Austria, terrestrial: RTR open data (Rundfunk und Telekom Regulierungs-GmbH, the office of KommAustria, the
regulator), data set "Frequenzbuch Radio und Fernsehen" (m-freqbuch): every assigned radio and television transmitter
with its programme type, the programmes, the site, Bundesland, coordinates, polarisation, frequency (MHz), channel and
power. Read through the REST interface RTR offers for automated queries (api/v2/tables/m-freqbuch, the JSON download of
the data set page).

Terms (RTR open data, rtr.at/rtr/service/opendata): the data are official works, free works under § 7 UrhG, without a
legal restriction; the source is named as "KommAustria – data.rtr.at".

**At most one request in 7 days** (MIN_INTERVAL). robots.txt is not read for this interface (FeedSource.robots False).
feeds.fetch first reads the record of earlier requests in the cache branch and does not ask when the last request (a
failed one too) was less than 7 days ago, or when the record can not be read; the run then keeps the last feed. One
request, the project's User-Agent, nothing worked around; HTTP 503 is a rate limit and is reported, not tried again
(docs/sources/cables-terrestrial-rules.md).

Only the rows with programm_typ "Digitales Fernsehen" are taken (the multiplexes; programm_liste names the programmes
of the multiplex, separated by "|", not read). Not taken: analogue and digital radio, the rows "Fernsehen" (analogue
television licences), the operator, coordinates, power and RDS. One network per site ("AT-<site>": funkst_standort,
else funkst_name), area its Bundesland (dvbgen/regions.py). The frequency is the centre frequency in MHz; where the
channel is given as well it must be the channel of that frequency (otherwise the row is left out and counted). The data
set has no DVB-T2 modes (FFT, guard interval, PLP) and does not say DVB-T or DVB-T2: the system and every other value
stay auto, the bandwidth follows the band (UHF 8 MHz, VHF band III 7 MHz).

The test sample is invented in the field format of the data set page (no real data were downloaded for it); the
wrapper of the response is not known yet, so a list of rows or a list under "data", "content", "rows", "items",
"records" or "result" (one level deeper too) is accepted. After the first run that reads it, the sample is to be
replaced by a trimmed fragment of the real response.
"""
import json
import re
from datetime import timedelta

from ..common import any_values, left_out, MB, TERRESTRIAL, FeedSource, channel_of, terrestrial_values
from ..network_feed import make_line

COUNTRY = "AT"
PAGE = "https://data.rtr.at/pages/open-data/m-freqbuch"
# The JSON download of the data set page: every row at once (unpaged), German values (the page's download links use
# this path with these parameters).
URL = "https://data.rtr.at/api/v2/tables/m-freqbuch?unpaged=true&mediaType=json&lang=de"
DIGITAL_TV = "Digitales Fernsehen"
WRAPPERS = ("data", "content", "rows", "items", "records", "result")
NEEDED = ("programm_typ", "funkst_frequenz", "funkst_channel")
# At most one request a week. The one place of this period.
MIN_INTERVAL = timedelta(days=7)


def rows_of(doc, depth=2):
	"""The rows (dicts) of the response: a list, or a list under one of WRAPPERS (one level deeper too)."""
	if isinstance(doc, list):
		return [r for r in doc if isinstance(r, dict)]
	if isinstance(doc, dict) and depth:
		for key in WRAPPERS:
			if key in doc:
				rows = rows_of(doc[key], depth - 1)
				if rows:
					return rows
	return []


def number(value):
	"""A number of the data set: a JSON number or text with a decimal comma or point ("594,000"); None otherwise."""
	if isinstance(value, bool):
		return None
	if isinstance(value, (int, float)):
		return float(value)
	text = str(value or "").strip().replace(" ", "")
	if not re.fullmatch(r"\d{1,5}(?:[.,]\d{1,6})?", text):
		return None
	return float(text.replace(",", "."))


def channel_number(value):
	"""26, "26", "K26" -> 26; None for anything else (a DAB block "9C", empty)."""
	if isinstance(value, bool):
		return None
	if isinstance(value, int):
		return value
	m = re.fullmatch(r"(?:K|CH|Kanal)?\s*(\d{1,2})", str(value or "").strip(), re.I)
	return int(m.group(1)) if m else None


def site_name(row):
	"""funkst_standort, else funkst_name; a name in capitals in title case ("SALZBURG GAISBERG" -> "Salzburg Gaisberg")."""
	text = re.sub(r"\s+", " ", str(row.get("funkst_standort") or "").strip()) or \
		re.sub(r"\s+", " ", str(row.get("funkst_name") or "").strip())
	return text.title() if text.isupper() else text


def _analogue(row):
	"""The line of a row of analogue television; None for radio (no DVB transponder) and a row without site or frequency."""
	mhz, site = number(row.get("funkst_frequenz")), site_name(row)
	if str(row.get("programm_typ") or "").strip() != "Fernsehen" or not mhz or not site:
		return None
	return make_line(TERRESTRIAL, COUNTRY, site, any_values(round(mhz * 1000), COUNTRY))


def parse(data, stats):
	"""data: the JSON response (bytes). -> [Line]; ValueError when it has no rows of the data set or no digital
	television rows."""
	try:
		doc = json.loads(data.decode("utf-8-sig"))
	except (UnicodeDecodeError, ValueError) as e:
		raise ValueError(f"not JSON ({type(e).__name__})") from None
	rows = rows_of(doc)
	if not rows or not all(k in rows[0] for k in NEEDED):
		raise ValueError(f"no rows with {', '.join(NEEDED)} (has the response changed?)")
	out = []
	for row in rows:
		if str(row.get("programm_typ") or "").strip() != DIGITAL_TV:
			left_out(stats, "rows left out: not digital television", "analogue", _analogue(row), "analogue television")
			continue
		mhz, channel = number(row.get("funkst_frequenz")), channel_number(row.get("funkst_channel"))
		values = terrestrial_values(khz=round(mhz * 1000)) if mhz else terrestrial_values(channel=channel)
		site = site_name(row)
		if values is None or not site:
			stats["rows left out: no site or no TV frequency"] += 1
			continue
		if mhz and channel is not None and channel_of(values["centre_frequency"] // 1000) != channel:
			left_out(stats, "rows left out: frequency and channel disagree", "implausible",
				make_line(TERRESTRIAL, COUNTRY, site, values), "the frequency is not the one of the channel", channel=channel)
			continue
		area = re.sub(r"\s+", " ", str(row.get("funkst_bundesland") or "")).strip()
		out.append(make_line(TERRESTRIAL, COUNTRY, site, values, area=area or None))
	if not out:
		raise ValueError(f"no {DIGITAL_TV} rows (has the data set changed?)")
	return out


FEED = FeedSource("at-rtr", COUNTRY, TERRESTRIAL,
	"RTR open data, Frequenzbuch Radio und Fernsehen (JSON, the rows Digitales Fernsehen)", PAGE, URL, "json", 8 * MB,
	parse, "official works, free under § 7 UrhG (RTR open data terms, rtr.at/rtr/service/opendata): no legal "
	"restriction; only facts are taken", "Source: KommAustria – data.rtr.at", robots=False,
	min_interval=MIN_INTERVAL)
