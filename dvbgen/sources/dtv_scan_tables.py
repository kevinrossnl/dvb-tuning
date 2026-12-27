"""Reader for dtv-scan-tables (tvheadend/dtv-scan-tables, formerly git.linuxtv.org), files in dvbv5 format.

- dvb-s/: not read. Its files are copies of LyngSat and KingOfSat data, which arrive as feeds already.
- dvb-c/ and dvb-t/: one file per cable provider or terrestrial region, named "<country>-<name>" ("at-Liwest",
  "uk-WinterHill"; "auto-..." are lists for any country). Source types "dtv-c" and "dtv-t": every [section] is one
  start frequency, an Observation with delivery cable or terrestrial and network "<ISO country>-<compact name>"
  (dvbgen/networks.py). Only the tuning parameters are read (the few SERVICE_ID/PID lines are ignored); values enigma2
  can not keep (terrestrial FEC 3/5 and 4/5, which enigma2 reads as auto) become auto, as enigma2 would read them.
  A line whose frequency is outside the broadcasting bands (dvbgen/checks.py FREQUENCY_LIMITS: cable 47-1006 MHz,
  terrestrial 47-862 MHz; a few files have a unit error, such as 6.18 MHz) is left out and counted (out_of_band(), in
  the report), so the source file alone can not stop a run at the output check.
  The terrestrial "auto-..." files of no country (auto-Default, auto-With167kHzOffsets) list every channel of a band:
  generic scan lists, no transmitters. They are left out and named (generic_left_out()); a country's
  auto file (auto-Australia, auto-Taiwan) and its "All" file (nl-All, au-ALL) list every channel of that country: one region "<Country>: all possible channels" per country, marked scan_list (no
  confirmation, dvbgen/networks.py is_scan_list).
  A terrestrial line states a PLP only with a STREAM_ID of 0 to 255; without one (or with 4294967295, "none") its PLP
  is not stated (Observation.unstated): it is no vote, and the line joins the line of another source that states a
  PLP on the same channel (dvbgen/networks.py).

Every transponder is a section that starts with a heading in square brackets. Most headings are [CHANNEL], but many
carry a name ([Radio NRW], [Canal France, CHANNEL]); every heading starts a new transponder.
"""
import os
import re
import sys

from ..checks import in_band, mhz
from .. import deliveries
from ..model import CABLE, TERRESTRIAL, CableTransponder, Observation, TerrestrialTransponder, cable_fec

SECTION = re.compile(r"^\[[^\]]+\]\s*$", re.M)  # any section heading, not only [CHANNEL]


# dvb-c / dvb-t values -> enigma2 enums (lib/dvb/frontendparms.h)
CABLE_MODULATION = {"QAM/AUTO": 0, "AUTO": 0, "QAM/16": 1, "QAM/32": 2, "QAM/64": 3, "QAM/128": 4, "QAM/256": 5, "QAM_256": 5}
CABLE_FEC = {"AUTO": 0, "1/2": 1, "2/3": 2, "3/4": 3, "5/6": 4, "7/8": 5, "8/9": 6, "3/5": 7, "4/5": 8, "9/10": 9, "6/7": 10, "NONE": 15}
CABLE_SYSTEM = {"DVBC/ANNEX_A": 0, "DVBC/ANNEX_C": 1}
INVERSION = {"OFF": 0, "ON": 1, "AUTO": 2, "INVERSION_AUTO": 2}
T_SYSTEM = {"DVBT": 0, "DVBT2": 1, "DVB-T2": 1, "DVB-T": 0}
T_BANDWIDTH = {8000000: 0, 7000000: 1, 6000000: 2, 5000000: 4, 1712000: 5, 10000000: 6}
T_FEC = {"1/2": 0, "2/3": 1, "3/4": 2, "5/6": 3, "7/8": 4, "AUTO": 5, "NONE": 5, "6/7": 6, "8/9": 7}  # 3/5, 4/5: auto
T_MODULATION = {"QPSK": 0, "QAM/16": 1, "QAM/64": 2, "QAM/AUTO": 3, "AUTO": 3, "QAM/256": 4, "QAM_256": 4}
T_MODE = {"2K": 0, "8K": 1, "AUTO": 2, "4K": 3, "1K": 4, "16K": 5, "32K": 6}
T_GUARD = {"1/32": 0, "1/16": 1, "1/8": 2, "1/4": 3, "AUTO": 4, "1/128": 5, "19/128": 6, "19/256": 7}
T_HIERARCHY = {"NONE": 0, "1": 1, "2": 2, "4": 3, "AUTO": 4}
FILE_NAME = re.compile(r"^(?P<country>[a-z]{2,4})-(?P<name>.+)$")


def _sections(text):
	for block in SECTION.split(text)[1:]:
		yield {k: v.strip() for k, v in re.findall(r"^\s*([A-Z_]+)\s*=\s*(.+?)\s*$", block, flags=re.M)}  # NOSONAR - polynomial at worst; one block of a file of a size limit


def _number(text, default=None):
	try:
		return int(str(text).strip())
	except (TypeError, ValueError):
		return default


def network_of(filename):
	"""(network key, name) of a dvb-c/dvb-t file name, or None: "uk-WinterHill" -> ("GB-winterhill", "WinterHill")."""
	from ..countries import NO_COUNTRY, alpha2
	from ..networks import network_key
	m = FILE_NAME.match(filename)
	if not m:
		return None
	prefix, name = m.group("country"), re.sub(r"[_-]+", " ", m.group("name")).strip()
	# "auto-..." are lists for any country, unless the rest is a country ("auto-Australia", "auto-Taiwan").
	country = (alpha2(name) or NO_COUNTRY) if prefix == "auto" else alpha2(prefix)
	if not country:
		return None
	if country != NO_COUNTRY and (prefix == "auto" or name.lower() == "all"):
		# a list of every channel of the country (nl-All, au-ALL, auto-Australia): one scan list per country
		from ..networks import scan_list_name
		name = scan_list_name(country)
	return network_key(country, name), name


def cable_transponder(v):
	system = v.get("DELIVERY_SYSTEM", "DVBC/ANNEX_A").upper()
	if system not in CABLE_SYSTEM or "FREQUENCY" not in v or "SYMBOL_RATE" not in v:
		return None
	freq = _number(v["FREQUENCY"], 0)
	if freq > 999999:  # Hz (the dvbv5 format) -> kHz; a cable frequency in kHz is below 1 GHz
		freq //= 1000  # (not "divide by 10 until below a million" as enigma2 does with cables.xml: 73 MHz is not 730 MHz)
	fec_name = v.get("INNER_FEC", "AUTO").upper().replace("FEC_", "")
	return CableTransponder(frequency=freq, symbol_rate=_number(v["SYMBOL_RATE"], 0),
		modulation=CABLE_MODULATION.get(v.get("MODULATION", "QAM/AUTO").upper(), 0),
		fec_inner=cable_fec(CABLE_FEC.get(fec_name, 0)),  # none: auto (model.cable_fec)
		inversion=INVERSION.get(v.get("INVERSION", "AUTO").upper(), 2), system=CABLE_SYSTEM[system])


def stated_plp(v):
	"""Whether the STREAM_ID of a dvb-t section is a PLP (0 to 255)."""
	plp = _number(v.get("STREAM_ID"))
	return plp is not None and 0 <= plp <= 255


def terrestrial_transponder(v):
	system = v.get("DELIVERY_SYSTEM", "").upper()
	if system not in T_SYSTEM or "FREQUENCY" not in v:
		return None
	hz = _number(v["FREQUENCY"], 0)
	if hz and hz < 1000000:  # kHz in a few files
		hz *= 1000
	plp = _number(v.get("STREAM_ID"), 0)
	if plp is None or plp < 0 or plp > 255:
		plp = 0
	return TerrestrialTransponder(centre_frequency=hz, bandwidth=T_BANDWIDTH.get(_number(v.get("BANDWIDTH_HZ"), 0), 3),
		constellation=T_MODULATION.get(v.get("MODULATION", "AUTO").upper(), 3),
		code_rate_hp=T_FEC.get(v.get("CODE_RATE_HP", "AUTO").upper(), 5),
		code_rate_lp=T_FEC.get(v.get("CODE_RATE_LP", "AUTO").upper(), 5),
		guard_interval=T_GUARD.get(v.get("GUARD_INTERVAL", "AUTO").upper(), 4),
		transmission_mode=T_MODE.get(v.get("TRANSMISSION_MODE", "AUTO").upper(), 2),
		hierarchy_information=T_HIERARCHY.get(v.get("HIERARCHY", "AUTO").upper(), 4),
		inversion=INVERSION.get(v.get("INVERSION", "AUTO").upper(), 2), system=T_SYSTEM[system], plp_id=plp)


# (source name, delivery) -> [(file name, frequency)] of the lines the last read of that source left out
OUT_OF_BAND = {}


GENERIC = {}  # source name -> the terrestrial files left out as generic scan lists in its last read


def generic_list(filename):
	"""True for an auto-... file of no country: a generic list of every channel (auto-Default, auto-With167kHzOffsets)."""
	from ..countries import NO_COUNTRY
	found = network_of(filename)
	return bool(found) and filename.startswith("auto-") and found[0].startswith(NO_COUNTRY + "-")


def generic_left_out(name):
	"""The terrestrial files of source name that its last read left out as generic scan lists."""
	return list(GENERIC.get(name, []))


def out_of_band(name, delivery):
	"""[(file name, "6.18 MHz")] of the lines outside the bands that the last read of source name left out."""
	return list(OUT_OF_BAND.get((name, delivery), []))


def parse_network_file(text, filename, source, delivery, skipped=None):
	"""Observations of one dvb-c or dvb-t file ([] for a name without a known country). skipped: optional list; every
	line outside the bands is added as (file name, frequency) instead of being returned."""
	from ..networks import is_scan_list
	found = network_of(filename)
	if not found:
		return []
	key, name = found
	make = deliveries.pick(delivery, {CABLE: cable_transponder, TERRESTRIAL: terrestrial_transponder})
	folder = deliveries.get(delivery).dvbv5_folder
	out = []
	for v in _sections(text):
		tp = make(v)
		if tp is None or not tp.frequency:
			continue
		if not in_band(delivery, tp.frequency):
			if skipped is not None:
				skipped.append((filename, mhz(tp.frequency)))
			continue
		unstated = ("plp_id",) if delivery == TERRESTRIAL and not stated_plp(v) else ()
		out.append(Observation(source=source, position=0, satellite=name, transponder=tp, delivery=delivery, network=key,
			url=f"https://github.com/tvheadend/dtv-scan-tables/blob/tvheadend/{folder}/{filename}", unstated=unstated,
			scan_list=is_scan_list(key)))
	return out


def _network_observations(path, name, delivery):
	folder = deliveries.get(delivery).dvbv5_folder
	directory = os.path.join(path, folder) if os.path.isdir(os.path.join(path, folder)) else path
	out, skipped, generic = [], [], []
	for filename in sorted(os.listdir(directory)):
		if delivery == TERRESTRIAL and generic_list(filename):
			generic.append(filename)
			continue
		with open(os.path.join(directory, filename), encoding="utf-8", errors="replace") as file:
			for o in parse_network_file(file.read(), filename, name, delivery, skipped):
				o.index = len(out)
				out.append(o)
	OUT_OF_BAND[(name, delivery)] = skipped
	GENERIC[name] = generic
	if generic:
		print(f"{path}: generic scan lists left out: {', '.join(generic)}", file=sys.stderr)
	if skipped:
		print(f"{path}: {len(skipped)} {folder} lines outside the broadcasting bands left out", file=sys.stderr)
	return out


def cable_observations(path, name):
	"""path: the dtv-scan-tables checkout (or its dvb-c directory)."""
	return _network_observations(path, name, CABLE)


def terrestrial_observations(path, name):
	"""path: the dtv-scan-tables checkout (or its dvb-t directory)."""
	return _network_observations(path, name, TERRESTRIAL)
