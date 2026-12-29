"""Common data model: every source delivers observations in this form.

Delivery systems: enigma2 keeps the transponders of each delivery system in its own file (satellites.xml, cables.xml,
terrestrial.xml; /etc/enigma2 first, then /etc/tuxbox). Satellite goes through dvbgen/combine.py combine(); cable and
terrestrial (networks: a provider or a region instead of an orbital position) through dvbgen/networks.py, with their
matching rules in DELIVERY_RULES (dvbgen/combine.py) and their files in dvbgen/outputs.py; see docs/how-it-works/cables-terrestrial.md,
"Cable and terrestrial". Feeds carry satellite only (SUPPORTED_DELIVERY); receiver uploads also cable and terrestrial
with the opt-in of their description (dvbgen/sources/lamedb.py).
"""
from dataclasses import dataclass, field, replace
from functools import lru_cache

from . import deliveries

SATELLITE, CABLE, TERRESTRIAL, ATSC = "satellite", "cable", "terrestrial", "atsc"
DELIVERY_SYSTEMS = deliveries.KEYS  # every kind of list, with its names and files: dvbgen/deliveries.py
# File and folder names are plural, like enigma2's satellites.xml, cables.xml and terrestrial.xml (services/cables/,
# sources/satellites/, terrestrial-changes.json); values stay singular ("delivery": "cable", opt_in ["cable"]).
FOLDERS = deliveries.values("folder")
SUPPORTED_DELIVERY = frozenset({SATELLITE})  # what sources, feeds and the generator accept today

# Values as in enigma2's satellites.xml.
POLARIZATIONS = {"H": 0, "V": 1, "L": 2, "R": 3}
POL_LETTERS = "HVLR"
FEC = {"auto": 0, "1/2": 1, "2/3": 2, "3/4": 3, "5/6": 4, "7/8": 5, "8/9": 6, "3/5": 7, "4/5": 8, "9/10": 9, "6/7": 10}
SYSTEMS = {"DVB-S": 0, "DVB-S2": 1}
MODULATIONS = {"auto": 0, "QPSK": 1, "8PSK": 2, "QAM16": 3, "16APSK": 4, "32APSK": 5}

# Optional transponder attributes, in the order they appear in satellites.xml.
OPTIONAL = ("is_id", "pls_mode", "pls_code", "t2mi_plp_id", "t2mi_pid")
# Attributes that are compared and merged.
FIELDS = ("symbol_rate", "fec_inner", "system", "modulation") + OPTIONAL


# --- the limits of the values, in one place ---
# Read by the readers (dvbgen/formats/satxml.py, dvbgen/sources/satxml_source.py, dvbgen/networks.py combine()), the output
# checks (dvbgen/checks.py, dvbgen/plausibility.py: a value outside them stops the publication) and the checks of the other
# formats (dvbgen/formats/), so a value that is good for one is good for all.
#
# Frequency in kHz. Satellite: from the S band (2 GHz; below it an intermediate frequency of 950-2150 MHz or a unit error)
# to the top of the Ka band. Cable: the downstream of a cable network (EN 50083, from 47 MHz) to the highest value enigma2
# can read: it divides a cable frequency by 10 until it has at most 6 digits (eDVBDB::readCables), so 1002000 would be
# tuned as 100.2 MHz. Terrestrial: from the lower edge of VHF band I to the upper edge of UHF band V, everything a tuner of
# a box can receive on any band plan. ATSC: channel 2 to the last QAM-B cable channel (atsc.xml is in Hz, not divided).
FREQUENCY_LIMITS = {SATELLITE: (2000000, 22200000), CABLE: (47000, 999999), TERRESTRIAL: (47000, 862000), ATSC: (54000, 1002000)}
# Symbols per second. Satellite: receivers refuse a list with less than 50 kS/s; above 100 MS/s is wider than any
# transponder a receiver tunes. Cable: above 8 MS/s is more than an 8 MHz channel carries even without a roll-off.
SYMBOL_RATE_LIMITS = {SATELLITE: (50000, 100000000), CABLE: (100000, 8000000)}
# The stream of a satellite transponder; -1 is enigma2's "no filter" for is_id and t2mi_plp_id. The PLS code has 18 bits;
# only a root code can be 262143, a gold code (EN 302 307) is at most 262142.
STREAM_LIMITS = {"is_id": (-1, 255), "pls_mode": (0, 2), "pls_code": (0, 262143), "t2mi_plp_id": (-1, 255), "t2mi_pid": (0, 8191)}
PLS_GOLD_MAX = 262142


def within(value, limits):
	low, high = limits
	return low <= value <= high


def stream_out_of_range(tp):
	"""[(name, value)] of the stream values of a satellite Transponder outside STREAM_LIMITS."""
	out = [(name, getattr(tp, name)) for name, limits in STREAM_LIMITS.items()
		if getattr(tp, name) is not None and not within(getattr(tp, name), limits)]
	if not out and tp.pls_code is not None and tp.pls_mode != PLS_ROOT and tp.pls_code > PLS_GOLD_MAX:
		out.append(("pls_code", tp.pls_code))
	return out


def band(frequency):
	"""Band from the frequency in kHz."""
	if frequency < 5000000:
		return "C"
	if frequency < 13000000:
		return "Ku"
	return "Ka"


# satellites.xml lists the bands of one position as separate satellites: so many steps (0.1 degree) further out.
BAND_STEP = {"C": 1, "Ku": 0, "Ka": 2}


def band_position(position, frequency):
	"""The position in satellites.xml of a real one: BAND_STEP of its band further out. position: tenths of a degree,
	west negative."""
	step = BAND_STEP[band(frequency)]
	return position - step if position < 0 else position + step


def without_band_step(position, name):
	"""The real position (tenths) of one in satellites.xml, whose band is name ("C", "Ku", "Ka")."""
	step = BAND_STEP[name]
	return position + step if position < 0 else position - step


def main_band(transponders):
	"""The band most of the transponders are in (the first one when two have as many); "Ku" without transponders."""
	counts = {}
	for tp in transponders:
		counts[band(tp.frequency)] = counts.get(band(tp.frequency), 0) + 1
	return max(counts, key=counts.get) if counts else "Ku"


def signed_position(position, frequency):
	"""An orbital position as enigma2 stores it (tenths of a degree, west as 3600 - x, band step of model.band_position
	included) as satellites.xml lists it: west negative. Which side is decided on the real position, with the band step
	undone: 180.0E is east, so 180.0E C band (1801) and Ka band (1802) stay 1801 and 1802 instead of becoming 179.9W
	and 179.8W. A position that is already negative is returned as it is."""
	step = BAND_STEP[band(frequency)]
	return position - 3600 if position - step > 1800 else position


PLS_ROOT, PLS_GOLD = 0, 1


@lru_cache(maxsize=None)
def _gold(root):
	from .formats.enigma2 import root2gold
	return root2gold(root)


def normalize_pls(tp):
	"""One way to write the physical layer scrambling of a satellite transponder, for every source (in place; returns
	tp). enigma2 reads a missing pls_mode as gold and a missing pls_code as 0, and a root code as the gold code
	root2gold(code) (dvbgen/formats/enigma2.py), so gold 0, root 1 and no PLS at all are the same signal: they become None,
	None. A root code becomes its gold code; any other value stays as given."""
	if tp.pls_mode is None and tp.pls_code is None:
		return tp
	mode = PLS_GOLD if tp.pls_mode is None else tp.pls_mode
	code = 0 if tp.pls_code is None else tp.pls_code
	if mode == PLS_ROOT:
		mode, code = PLS_GOLD, _gold(code)
	if mode == PLS_GOLD and code == 0:
		mode = code = None
	tp.pls_mode, tp.pls_code = mode, code
	return tp


@dataclass
class Transponder:
	frequency: int  # kHz
	polarization: int  # 0..3, see POLARIZATIONS
	symbol_rate: int  # symbols/s
	fec_inner: int = 0
	system: int = 0
	modulation: int = 1
	is_id: int = None
	pls_mode: int = None
	pls_code: int = None
	t2mi_plp_id: int = None
	t2mi_pid: int = None

	def label(self):
		text = f"{self.frequency // 1000} {POL_LETTERS[self.polarization]}"
		if self.is_id is not None:
			text += f" MIS {self.is_id}"
		if self.t2mi_plp_id is not None:
			text += f" PLP {self.t2mi_plp_id}"
		return text


# DVB-C has no inner code rate: EN 300 429 (ITU-T J.83 annex A/C) protects the QAM stream with Reed-Solomon only, and
# the cable delivery system descriptor (EN 300 468) says so with FEC_inner 1111 "no convolutional coding". enigma2
# tunes cable with FEC_AUTO for auto (0) and none (15) alike (lib/dvb/frontend.cpp, the "default:" of the cable
# DTV_INNER_FEC switch), so both are one value here: auto, enigma2's own default when cables.xml has no fec_inner
# (eDVBDB::readCables). The tuxbox lists (oe-alliance, OpenPLi) write fec_inner="9" for most providers: FEC_AUTO of
# the Linux DVB API (enum fe_code_rate: FEC_NONE 0 ... FEC_8_9 8, FEC_AUTO 9), the enum the frequency lists were made
# with. enigma2's cable enum had no 9 until 2014 (OpenPLi/enigma2 91de50cf "re-order FEC enum values", 2012:
# FEC_8_9=6, FEC_6_7=10, FEC_None=15; 047d1ddb "sync fec given eDVBFrontendParametersCable", 2014, added FEC_9_10=9),
# so for years it tuned those lines with FEC_AUTO; the first version of oe-alliance-tuxbox-common's src/cables.xml
# (b5bbaec5, 2013) has 3093 of them already. Read as 9/10 they only differ from the "none" of dtv-scan-tables.
CABLE_FEC_AUTO, CABLE_FEC_NONE, TUXBOX_FEC_AUTO = 0, 15, 9


def cable_fec(value, tuxbox_list=False):
	"""fec_inner of a cable line as the generator votes and writes it: none (15) and, in a tuxbox list, 9 (the Linux DVB
	API's FEC_AUTO) become auto (0); every other value stays."""
	if value == CABLE_FEC_NONE or (tuxbox_list and value == TUXBOX_FEC_AUTO):
		return CABLE_FEC_AUTO
	return value


@dataclass
class CableTransponder:
	"""A transponder of cables.xml, with the attributes enigma2's eDVBDB::readCables reads (lib/dvb/db.cpp): frequency
	(kHz), symbol_rate, modulation, fec_inner, inversion and system (the enums of lib/dvb/frontendparms.h,
	eDVBFrontendParametersCable)."""
	frequency: int  # kHz
	symbol_rate: int  # symbols/s
	modulation: int = 3  # enigma2 default Modulation_QAM64
	fec_inner: int = 0
	inversion: int = 2
	system: int = 0  # System_DVB_C_ANNEX_A

	def label(self):
		return f"{self.frequency // 1000} MHz {self.symbol_rate // 1000} kS/s"


@dataclass
class TerrestrialTransponder:
	"""A transponder of terrestrial.xml, with the attributes enigma2's eDVBDB::readTerrestrials reads: centre_frequency
	(Hz), bandwidth, constellation, code_rate_hp, code_rate_lp, guard_interval, transmission_mode,
	hierarchy_information, inversion, system and plp_id. The values are the XML attribute values (the enums of
	lib/dvb/frontendparms.h, eDVBFrontendParametersTerrestrial; FEC 3/5 and 4/5 are not kept, enigma2 reads them as
	auto)."""
	centre_frequency: int  # Hz
	bandwidth: int = 3  # Bandwidth_Auto (enigma2 converts it to Hz when it reads the file)
	constellation: int = 3  # Modulation_Auto
	code_rate_hp: int = 5  # FEC_Auto
	code_rate_lp: int = 5
	guard_interval: int = 4  # GuardInterval_Auto
	transmission_mode: int = 2  # TransmissionMode_Auto
	hierarchy_information: int = 4  # Hierarchy_Auto
	inversion: int = 2
	system: int = -1  # System_DVB_T_T2
	plp_id: int = 0

	@property
	def frequency(self):
		"""kHz, like the other transponder types (for sorting and tolerances)."""
		return self.centre_frequency // 1000

	def label(self):
		"""Frequency in MHz rounded to the kHz (474166667 Hz: "474.167 MHz"), and the PLP when it is not 0."""
		khz = (self.centre_frequency + 500) // 1000
		text = f"{khz // 1000}" + (f".{khz % 1000:03d}".rstrip("0") if khz % 1000 else "") + " MHz"
		return text + (f" PLP {self.plp_id}" if self.plp_id else "")


@dataclass
class AtscTransponder:
	"""A transponder of atsc.xml, with the attributes enigma2's eDVBDB::readATSC reads (lib/dvb/db.cpp): frequency (Hz,
	here frequency_hz), modulation, inversion and system (the enums of lib/dvb/frontendparms.h,
	eDVBFrontendParametersATSC). system tells the tuner apart: ATSC (terrestrial, 8VSB) or DVB-C Annex B (cable). ATSC
	3.0 is no value of enigma2 and has no place here."""
	frequency_hz: int  # Hz
	modulation: int = 0  # Modulation_Auto
	inversion: int = 2
	system: int = 0  # System_ATSC

	@property
	def frequency(self):
		"""kHz, like the other transponder types (for sorting and tolerances)."""
		return self.frequency_hz // 1000

	def label(self):
		khz = (self.frequency_hz + 500) // 1000
		return f"{khz // 1000}" + (f".{khz % 1000:03d}".rstrip("0") if khz % 1000 else "") + " MHz"


@dataclass
class Network:
	"""A cable provider or terrestrial region of cables.xml / terrestrial.xml. key: "<ISO country>-<compact name>"
	(dvbgen/networks.py), name: the name enigma2 shows, countrycode: the ISO 3166-1 alpha-3 code enigma2 reads ("" for
	no country), flags: the scan flags (1 network scan, 2 BAT, 4 ONIT, 8 skip known NITs)."""
	key: str
	name: str
	countrycode: str = ""
	flags: int = 0
	transponders: list = field(default_factory=list)
	# the stable ID of a terrestrial region (dvbgen/region_ids.py), when known: the other formats name its file after it
	region_id: str = field(default=None, compare=False, repr=False)


@dataclass
class Satellite:
	position: int  # tenths of a degree, west negative, as in satellites.xml (C-band +1)
	name: str
	flags: int = 1
	transponders: list = field(default_factory=list)


@dataclass
class Service:
	"""One service (channel) on a transponder, as a source reports it. The service flags and cached PIDs of a receiver
	are box-specific and not kept. service_type as in enigma2 and the DVB service descriptor (1 TV, 2 radio, 0x19 HD
	TV, 0x1F UHD TV, ...); lcn: logical channel number when the source gives one."""
	sid: int
	name: str = ""
	provider: str = ""
	service_type: int = 1
	lcn: int = None


@dataclass
class Observation:
	"""One transponder as one source reports it."""
	source: str
	position: int
	satellite: str
	transponder: Transponder
	url: str = None
	updated: str = None  # ISO date the source says this line was last updated, if known
	index: int = 0  # order of the line in its source, keeps the output order stable
	delivery: str = SATELLITE  # see DELIVERY_SYSTEMS; position and satellite are the "network" of a satellite line
	# Services (dvbgen/services.py), optional: the transport stream and network IDs of the transponder, the namespace
	# the receiver stored (lamedb; None for other sources, the generator computes it: dvbgen/namespace.py) and the
	# services (list of Service) the source reports on it.
	tsid: int = None
	onid: int = None
	namespace: int = None
	services: list = field(default_factory=list)
	# Cable and terrestrial: the network of the line instead of position/satellite: "<ISO country>-<provider>" (cable)
	# or "<ISO country>-<region>" (terrestrial). Not used for satellite.
	network: str = None
	flags: int = None  # cable and terrestrial: the scan flags the source gives the network (None: not given)
	# False when the source gives the PLS on none of its lines (a feed without pls_mode/pls_code anywhere): its empty
	# PLS field is then not knowledge, so it does not vote about pls_mode/pls_code (dvbgen/combine.py, decide).
	pls_known: bool = True
	# True for a line of a list of every channel of a country (dtv-scan-tables "<cc>-All", "auto-<country>", oe-alliance "All
	# regions, <country>"): a choice
	# to scan the whole country, no confirmation that a channel is in use (dvbgen/networks.py is_scan_list)
	scan_list: bool = False
	# Receiver scans with signal values (description format 2): the dvbgen.signal.Signal of the locked line; None for
	# every other source and for scans without signal values.
	signal: object = field(default=None, compare=False, repr=False)
	# Receiver scans: the fields the tuner of this lock finds itself and does not report (dvbgen/tuners.py): hardly proven.
	searched: tuple = field(default=(), compare=False, repr=False)
	# A confirming text only accounts that are not trusted sent (dvbgen/receiver_si.py): it counts only for what a source
	# outside the receivers says too, because the locks of the same accounts are no other source (combine.outside).
	needs_outside: bool = field(default=False, compare=False, repr=False)
	# True for a line of a scan by a program that repeats the values it was asked to tune (dvbgen/sources/lamedb.py
	# PRESENCE_TOOLS): it shows that the transponder is there, with its TSID and ONID, and has no say about any value.
	presence: bool = field(default=False, compare=False, repr=False)
	# Feeds (dvbgen/status.py): what the line is (None: normal), why, and the fields no list uses. Only a reader that
	# asks for more than the normal lines gives an observation with a status.
	status: str = None
	note: str = None
	more: dict = field(default_factory=dict, compare=False, repr=False)
	# Satellite feeds: the day the source itself gives as the last change of the transponder or its channels. Only to show
	# (dvbgen/list_ages.py): unlike updated it has no weight and changes nothing in the lists.
	source_changed: str = field(default=None, compare=False, repr=False)
	# Cable and terrestrial feeds of official sources (dvbgen/official/vote.py): the fields of the transponder the source
	# does not state. They are no vote (dvbgen/networks.py decide()), the provenance does not name the source for them,
	# and its own file (sources/<type>/<source>.xml) shows enigma2's default ("auto") there.
	unstated: tuple = field(default=(), compare=False, repr=False)

	def copy(self, **changes):
		return replace(self, **changes)
