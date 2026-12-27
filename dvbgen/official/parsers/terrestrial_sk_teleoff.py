"""Slovakia, terrestrial: Úrad pre reguláciu elektronických komunikácií a poštových služieb (teleoff.gov.sk, the
regulator), "Zoznam DVB-T vysielačov": the list of DTV transmitters with an individual licence (XLSX, one sheet per
multiplex: DVB-T2 MUX1, MUX2, VP MUX, MUX4, and the local multiplexes). The page says the data are published for
further processing and are updated after new licences; the file name has the date of the edition
("dtv-vsetky-mux-y-30092026.xlsx"), so the link is taken from the page at every run.

Columns used (found by their header, the second header row of each sheet): Názov vysielača (the transmitter, named
after its town: the network), Kanál (channel), Modulácia, Mód (FFT mode), Identifikátor siete (N_ID) and
Identifikátor transportného toku (TS_ID), hexadecimal. Not read: the holder of the licence and its address, the site
address, the antenna data.

One network per transmitter ("SK-<town>", as the regions of terrestrial.xml are named after towns), one line per
channel. System: DVB-T2 where the list states a parameter only DVB-T2 has (256-QAM, or the 16k/32k FFT mode: the
national multiplexes), otherwise auto (the local multiplexes with 16/64-QAM and 2k/8k are DVB-T, but the list does not
say so). Bandwidth from the band (UHF: 8 MHz).
"""
import io
import re
import zipfile
from xml.etree import ElementTree

from ..common import MB, SYSTEM_DVB_T2, TERRESTRIAL, FeedSource, terrestrial_values, xlsx_sheets
from ..network_feed import make_line

COUNTRY = "SK"
PAGE = ("https://www.teleoff.gov.sk/urad/odbory-oddelenia/odbor-spravy-frekvencneho-spektra/sprava-frekvencii-regulacia/"
	"televizne-rozhlasove-vysielanie/zoznam-dvb-t-vysielacov/")
COLUMNS = {"name": "Názov vysielača", "channel": "Kanál", "modulation": "Modulácia", "mode": "Mód", "nid": "(N_ID)",
	"tsid": "(TS_ID)"}


def _hex(text):
	try:
		v = int(str(text).strip(), 16)
	except (TypeError, ValueError):
		return None
	return v if 0 <= v <= 0xFFFF else None


def _columns(header_rows):
	"""{key: column} from the header rows of a sheet (the names are spread over two rows)."""
	found = {}
	for row in header_rows:
		for i, text in enumerate(row):
			for key, label in COLUMNS.items():
				if text.startswith(label) or (label.startswith("(") and label in text):
					found.setdefault(key, i)
	return found


def system_of(modulation, mode):
	"""DVB-T2 where a stated parameter exists only in DVB-T2 (256-QAM; FFT 16k or 32k), otherwise None (auto)."""
	first = re.split(r"[\n(]", str(modulation))[0]  # "16-QAM\n(64-QAM)": the first one
	if "256" in first or re.search(r"\b(16|32)k\b", str(mode).lower()):
		return SYSTEM_DVB_T2
	return None


def parse(data, stats):
	"""data: the XLSX file (bytes). -> [Line]."""
	out = []
	try:
		sheets = xlsx_sheets(io.BytesIO(data))
	except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as e:
		raise ValueError(f"not an XLSX file ({type(e).__name__})") from None
	for name, rows in sheets.items():
		cols = None
		for i, row in enumerate(rows):
			if any(c.startswith(COLUMNS["channel"]) for c in row):
				cols = _columns(rows[max(0, i - 1):i + 1])
				continue
			if cols is None or not row or not re.fullmatch(r"\d+", row[0].strip()):
				continue
			if len(cols) < len(COLUMNS):
				raise ValueError(f"sheet {name!r}: columns {', '.join(sorted(set(COLUMNS) - set(cols)))} not found")
			cell = lambda key: row[cols[key]] if cols[key] < len(row) else ""  # noqa: E731
			site = re.sub(r"\s+", " ", cell("name")).strip().title()
			try:
				channel = int(cell("channel").strip())
			except ValueError:
				channel = None
			values = terrestrial_values(channel=channel, system=system_of(cell("modulation"), cell("mode")))
			if not site or values is None:
				stats["rows left out: no transmitter or no European channel"] += 1
				continue
			out.append(make_line(TERRESTRIAL, COUNTRY, site, values, tsid=_hex(cell("tsid")), nid=_hex(cell("nid"))))
	if not out:
		raise ValueError("no transmitter rows in the workbook (has the layout changed?)")
	return out


FEED = FeedSource("sk-teleoff", COUNTRY, TERRESTRIAL,
	"Úrad pre reguláciu elektronických komunikácií a poštových služieb, list of DTV transmitters (XLSX)", PAGE, PAGE, "xlsx",
	5 * MB, parse,
	"no licence stated; the regulator publishes the list for further processing (\"určené na ďalšie spracovanie\"); "
	"only facts are taken",
	"Source: Úrad pre reguláciu elektronických komunikácií a poštových služieb (teleoff.gov.sk)",
	pattern=r"""href=['"](/files/[^'"]*/zoznam-dvb-t-vysielacov/[^'"/]*\.xlsx)['"]""")
