"""Canada, ATSC: the licensed television stations of ISED, as one list of channels per province (dvbgen/official/stationlists.py).

The broadcast service of the "Spectrum Management System Authorization Data Extract", a data set of the open data portal of the
government of Canada (https://open.canada.ca/data/en/dataset/508040d7-6fa9-46e4-afbc-aa61f3ca317e, Open Government Licence -
Canada), made anew every month: a zip with one CSV file without a header line. The columns are those of the field description
(tafl_description_ltaf.pdf on the same host), counted from 0 for TX or RX.

- In the lists: a digital station (emission 6M00C7W, 8VSB in 6 MHz) that is operational, on the channel it transmits on.
- Not in the lists, kept in the feed with a status: analogue stations (5M45C3FNN; their frequency is the one of the picture),
  auxiliary transmitters and stations that are approved but not in operation.
- The extract does not say anything about ATSC 3.0: the emission of every digital station is the same.
- It also has the names and addresses of the licensees. reduce() keeps none of that: only the columns KEPT of the
  television stations are written to disk.
"""
import csv
import io
import re
import zipfile

from ... import download
from ...model import ATSC
from ...sources import atsc
from ..common import MB, FeedSource, left_out
from ..stationlists import CANADA

COUNTRY = "CA"
PAGE = "https://open.canada.ca/data/en/dataset/508040d7-6fa9-46e4-afbc-aa61f3ca317e"
URL = "https://www.ic.gc.ca/engineering/SMS_TAFL_Files/TAFL_Broadcast-LTAF_RadioDiff.zip"
FILE = "stations.csv"
MEMBER = "TAFL_Broadcast-LTAF_RadioDiff.csv"
UNPACKED = 32 * MB
COLUMNS = 61
FREQUENCY, CHANNEL, EMISSION, CALL_SIGN, STATION_CLASS, PROVINCE, AUTHORIZATION, OPERATION = 1, 7, 11, 33, 35, 39, 51, 56
KEPT = (FREQUENCY, CHANNEL, EMISSION, CALL_SIGN, PROVINCE, AUTHORIZATION, OPERATION)
TELEVISION = "BT"  # ITU class of station: broadcasting, television
DIGITAL, ANALOGUE = "6M00C7W", "5M45C3FNN"
GRANTED, OPERATIONAL = "G", "OP"


def reduce(data):
	"""The television stations of the zip with only the columns KEPT (CSV bytes); ValueError for another file."""
	try:
		with zipfile.ZipFile(io.BytesIO(data)) as z:
			text = download.zip_member(z, MEMBER, UNPACKED).decode("utf-8-sig")
	except (zipfile.BadZipFile, KeyError, UnicodeDecodeError) as e:
		raise ValueError(f"not the extract of the broadcast service ({type(e).__name__})") from None
	rows = list(csv.reader(io.StringIO(text)))
	if any(len(r) != COLUMNS for r in rows):
		raise ValueError(f"a row of the extract does not have {COLUMNS} columns")
	kept = [[r[i].strip() for i in KEPT] for r in rows if r[STATION_CLASS].strip() == TELEVISION]
	if not kept:
		raise ValueError("no television stations in the extract")
	out = io.StringIO()
	csv.writer(out, lineterminator="\n").writerows(kept)
	return out.getvalue().encode("utf-8")


def _status(emission, authorization, operation):
	"""(why the station is not for the lists, its status, the note), or None."""
	if emission == ANALOGUE:
		return "analogue", "analogue", "analogue station (NTSC)"
	if emission != DIGITAL:
		return "an unknown emission", "unlisted", "an emission this parser does not know"
	if authorization != GRANTED or operation != OPERATIONAL:
		return "auxiliary or not in operation", "inactive", "auxiliary transmitter, or a licence that is not in operation"
	return None


def parse(files, stats):
	"""files: {FILE: path} as reduce() leaves it. -> [Line], one per station."""
	usable, out = set(CANADA.channels()), []
	with open(files[FILE], encoding="utf-8", newline="") as f:
		rows = list(csv.reader(f))
	for mhz, channel, emission, call_sign, province, authorization, operation in rows:
		if province not in CANADA.areas:
			stats["stations left out: not in a province"] += 1
			continue
		if not re.fullmatch(r"\d{1,2}", channel) or int(channel) not in usable:
			stats["stations left out: no television channel"] += 1
			continue
		line = CANADA.line(province, int(channel))
		why = _status(emission, authorization, operation)
		if why:
			reason, status, note = why
			left_out(stats, f"stations left out: {reason}", status, line, note, station=call_sign)
		elif not re.fullmatch(r"\d+(\.\d+)?", mhz) or round(float(mhz) * 1000000) != atsc.centre(int(channel)):
			stats["stations left out: the frequency is not the one of the channel"] += 1
		else:
			out.append(line)
	if not out:
		raise ValueError("no stations")
	return out


FEED = FeedSource("ca-ised", COUNTRY, ATSC, "ISED, Spectrum Management System Authorization Data Extract, broadcast service (CSV in a zip)",
	PAGE, URL, "csv", 8 * MB, parse, "Open Government Licence - Canada (open.canada.ca/en/open-government-licence-canada)",
	"Source: Innovation, Science and Economic Development Canada (ISED). Contains information licensed under the Open "
	"Government Licence - Canada", multi=True, files=((FILE, URL),), reduce=reduce)
