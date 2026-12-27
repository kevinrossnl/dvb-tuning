"""The lists of a run as initial-tuning files in the dvbv5 format of libdvbv5 (v4l-utils), the format of dtv-scan-tables:
for dvbv5-scan, TVHeadend ("pre-defined muxes"), w_scan_cpp, Kaffeine and VDR (through dvb-format-convert).

Format (lib/libdvbv5/dvb-file.c of v4l-utils, dvb_read_file): a line "[<name>]" starts an entry, every following
"KEY = VALUE" line is one property of it, a line that starts with "#" is a comment. The keys are the names of the
Linux DVB API properties (lib/libdvbv5/dvb-v5.c, dvb_v5_name: DELIVERY_SYSTEM, FREQUENCY, SYMBOL_RATE, INNER_FEC,
MODULATION, ...) plus a few of libdvbv5 itself (POLARIZATION); an enumerated value must be one of the names of its
table (fe_code_rate_name, fe_modulation_name, ...), else libdvbv5 refuses the whole file; a key it does not know is
skipped. Which keys a delivery system uses: lib/libdvbv5/dvb-v5-std.c (sys_dvbs_props, sys_dvbs2_props, ...).
validate() checks a file against exactly these tables (VALUES, KEYS).

One file per satellite entry: dvb-s/<Name>-<position>E|W, one [CHANNEL] block per transponder:

	[CHANNEL]
		DELIVERY_SYSTEM = DVBS2
		FREQUENCY = 10729000        (kHz, as in satellites.xml)
		POLARIZATION = VERTICAL     (HORIZONTAL, VERTICAL, LEFT, RIGHT)
		SYMBOL_RATE = 22000000
		INNER_FEC = 2/3             (AUTO when satellites.xml says auto)
		MODULATION = PSK/8          (QPSK, PSK/8, APSK/16, APSK/32; left out when satellites.xml says auto)
		INVERSION = AUTO
		STREAM_ID = 4               (only for a multistream transponder: is_id of satellites.xml)
		PLS_CODE = 262140           (only with physical layer scrambling: the gold code, with PLS_MODE = 1)
		PLS_MODE = 1

PLS_CODE and PLS_MODE are the keys TVHeadend reads in these files (src/input/mpegts/scanfile.c; mode 0 root, 1 gold,
2 combo, as in enigma2); libdvbv5 itself skips them (unknown keys). The PLS is written as its gold code, the one value
satellites.xml keeps (model.normalize_pls). Not in the format and left out: the T2MI values (t2mi_plp_id, t2mi_pid);
a transponder that only carries T2MI is therefore of little use to these programs. Transponders whose sources are
only channel lists with a licence that does not allow this use (HansSettings, CC BY-NC 4.0) are left out by the format
register before this module sees them (dvbgen/formats/licence.py), so the export stays free to use; their sources are
known from satellites-provenance.json.

cables.xml and terrestrial.xml of the run go the same way, one file per cable provider or terrestrial region, named as
in dtv-scan-tables: dvb-c/<country>-<name> and dvb-t/<country>-<name> (lower-case ISO 3166-1 alpha-2, "uk"
for GB as dtv-scan-tables has it, "auto" for a network without a country; only letters, digits, "-" and "_"). They are
written so that dvbgen/sources/dtv_scan_tables.py, the reader of that format, reads back the same transponders:

	[CHANNEL]                                 [CHANNEL]
		DELIVERY_SYSTEM = DVBC/ANNEX_A            DELIVERY_SYSTEM = DVBT2      (DVBT for DVB-T)
		FREQUENCY = 346000000     (Hz)            FREQUENCY = 474000000        (Hz)
		SYMBOL_RATE = 6900000                     BANDWIDTH_HZ = 8000000       (left out for auto)
		INNER_FEC = AUTO                          CODE_RATE_HP = 2/3, CODE_RATE_LP = AUTO
		MODULATION = QAM/256      (QAM/AUTO)      MODULATION = QAM/256         (QAM/AUTO)
		INVERSION = AUTO                          TRANSMISSION_MODE, GUARD_INTERVAL, HIERARCHY, INVERSION (AUTO)
		                                          STREAM_ID = 1                (the PLP of DVB-T2)

enigma2's "DVB-T or T2" has no value in the format, so it is two blocks, DVBT and DVBT2, as in the VDR and Kaffeine exports.

The name of the satellite entry, cable provider or region is a comment line at the top of each file; the scan flags
of enigma2 are not in the format. archive() packs the folder as dvbv5.tar.gz (the same bytes for the same files).
"""
import os
import re

from ..checks import degrees, real_position, split_name
from ..model import CABLE, FEC, FREQUENCY_LIMITS, MODULATIONS, PLS_GOLD, PLS_ROOT, SATELLITE, STREAM_LIMITS, SYSTEMS, TERRESTRIAL
from .. import deliveries
from .packing import pack

POLARIZATION = {0: "HORIZONTAL", 1: "VERTICAL", 2: "LEFT", 3: "RIGHT"}
DELIVERY = {SYSTEMS["DVB-S"]: "DVBS", SYSTEMS["DVB-S2"]: "DVBS2"}
FEC_NAMES = {v: ("AUTO" if k == "auto" else k) for k, v in FEC.items()}
MODULATION = {MODULATIONS["QPSK"]: "QPSK", MODULATIONS["8PSK"]: "PSK/8", MODULATIONS["16APSK"]: "APSK/16",
	MODULATIONS["32APSK"]: "APSK/32", MODULATIONS["QAM16"]: "QAM/16"}


def file_name(sat):
	"""'37.5W C-band NSS 10' -> 'NSS-10-C-band-37.5W': the name, the band when the name has one, the real position."""
	_, band, rest = split_name(sat.name)
	name = rest + (f" {band}-band" if band else "")
	name = re.sub(r"[^A-Za-z0-9.+_]+", "-", name).strip("-.") or "Satellite"
	return f"{name}-{degrees(real_position(sat))}"


def channel(tp):
	lines = ["[CHANNEL]", f"\tDELIVERY_SYSTEM = {DELIVERY.get(tp.system, 'DVBS')}", f"\tFREQUENCY = {tp.frequency}",
		f"\tPOLARIZATION = {POLARIZATION[tp.polarization]}", f"\tSYMBOL_RATE = {tp.symbol_rate}",
		f"\tINNER_FEC = {FEC_NAMES.get(tp.fec_inner, 'AUTO')}"]
	if tp.modulation in MODULATION:
		lines.append(f"\tMODULATION = {MODULATION[tp.modulation]}")
	lines.append("\tINVERSION = AUTO")
	if tp.is_id is not None and tp.is_id >= 0:
		lines.append(f"\tSTREAM_ID = {tp.is_id}")
	lines += pls_lines(tp.pls_mode, tp.pls_code)
	return "\n".join(lines) + "\n"


def pls_lines(mode, code):
	"""PLS_CODE / PLS_MODE (TVHeadend's keys) for a scrambled transponder; nothing for gold 0 / root 1 (no scrambling,
	None, None after model.normalize_pls, which also makes a root code its gold code)."""
	if code is None or (mode in (None, PLS_GOLD) and code == 0) or (mode == PLS_ROOT and code == 1):
		return []
	return [f"\tPLS_CODE = {code}", f"\tPLS_MODE = {PLS_GOLD if mode is None else mode}"]


def export(satellites):
	"""-> {file name: text}."""
	files = {}
	for sat in satellites:
		blocks = [channel(tp) for tp in sat.transponders]
		if not blocks:
			continue
		name, n = file_name(sat), 2
		while name in files:
			name = f"{file_name(sat)}-{n}"
			n += 1
		title = re.sub(r"\s+", " ", str(sat.name)).strip()
		files[name] = f"# {title}\n\n" + "\n".join(blocks)
	return files


README = """# dvbv5 initial-tuning files

The transponders of this run in the dvbv5 format of libdvbv5 (v4l-utils), the format of
[dtv-scan-tables](https://github.com/tvheadend/dtv-scan-tables): for `dvbv5-scan`, TVHeadend ("pre-defined muxes"),
w_scan_cpp, Kaffeine and VDR (through `dvb-format-convert`). One `[CHANNEL]` block per transponder, the name of the
satellite, provider or region as a comment line at the top of each file:

- `dvb-s/`: from `satellites.xml`, one file per satellite entry, named `<Name>-<position>E|W` (FREQUENCY in kHz,
  POLARIZATION, SYMBOL_RATE, INNER_FEC, DELIVERY_SYSTEM DVBS or DVBS2, MODULATION, STREAM_ID for multistream
  transponders, PLS_CODE and PLS_MODE for scrambled ones).
- `dvb-c/`: from `cables.xml`, one file per cable provider, named `<country>-<name>` as in dtv-scan-tables (FREQUENCY in
  Hz, DELIVERY_SYSTEM DVBC/ANNEX_A or DVBC/ANNEX_C, SYMBOL_RATE, INNER_FEC, MODULATION, INVERSION).
- `dvb-t/`: from `terrestrial.xml`, one file per terrestrial region, named `<country>-<name>` (FREQUENCY in Hz,
  DELIVERY_SYSTEM DVBT or DVBT2, BANDWIDTH_HZ, CODE_RATE_HP, CODE_RATE_LP, MODULATION, TRANSMISSION_MODE,
  GUARD_INTERVAL, HIERARCHY, INVERSION, STREAM_ID = the PLP for DVB-T2).
- `dvbv5.tar.gz`: all of the above in one download; `SHA256SUMS`: the checksum of every file of this folder.

`<country>` is the lower-case ISO country code (`uk` for the United Kingdom, as in dtv-scan-tables; `auto` for a list
without a country). A value enigma2 has as auto is `AUTO` (`QAM/AUTO` for a modulation; BANDWIDTH_HZ is left out).
`dvb-c/` and `dvb-t/` are only there when the run made `cables.xml` and `terrestrial.xml`.

Use, for example: `dvbv5-scan -l UNIVERSAL dvb-s/Astra-1N-1P-19.2E`, `dvbv5-scan dvb-c/de-Example`; for VDR: scan first
(`dvbv5-scan -o channels.conf dvb-t/uk-Example`), then convert what the scan found:
`dvb-format-convert -I DVBV5 -O VDR channels.conf vdr-channels.conf`. These files themselves have no channel names, which
the VDR format needs (dvb-format-convert skips every entry of them); `formats/vdr/` has VDR's own format without a scan.
More: docs/data/formats/dvbv5.md of the main branch.

PLS_CODE and PLS_MODE are read by TVHeadend; libdvbv5 skips them (a DVB-S2 transponder with physical layer scrambling
needs a program and driver that support it). "DVB-T or T2" (enigma2 tries both) is two blocks on one frequency, DVBT and
DVBT2, so a scan tries both too. Left out, because the format has no field for them: the T2MI values
(satellite) and the scan flags of enigma2. Left out as well:
satellite transponders that only the channel list HansSettings knows (its licence, CC BY-NC 4.0, does not allow free
reuse).
Licence of these files: GPL-2.0-or-later, the same terms as satellites.xml, cables.xml and terrestrial.xml (see the
README of the branch).
"""


# --- cables.xml / terrestrial.xml: dvb-c/<country>-<name>, dvb-t/<country>-<name> --------------------------------------
# Names of the enigma2 enums (lib/dvb/frontendparms.h) in libdvbv5; dvbgen/sources/dtv_scan_tables.py reads them back.
INVERSION_NAMES = {0: "OFF", 1: "ON", 2: "AUTO"}
CABLE_FEC_NAMES = {0: "AUTO", 1: "1/2", 2: "2/3", 3: "3/4", 4: "5/6", 5: "7/8", 6: "8/9", 7: "3/5", 8: "4/5", 9: "9/10",
	10: "6/7", 15: "NONE"}
T_FEC_NAMES = {0: "1/2", 1: "2/3", 2: "3/4", 3: "5/6", 4: "7/8", 5: "AUTO", 6: "6/7", 7: "8/9"}  # 3/5, 4/5: not kept
T_MODULATION_NAMES = {0: "QPSK", 1: "QAM/16", 2: "QAM/64", 3: "QAM/AUTO", 4: "QAM/256"}
T_MODE_NAMES = {0: "2K", 1: "8K", 2: "AUTO", 3: "4K", 4: "1K", 5: "16K", 6: "32K"}
T_GUARD_NAMES = {0: "1/32", 1: "1/16", 2: "1/8", 3: "1/4", 4: "AUTO", 5: "1/128", 6: "19/128", 7: "19/256"}
T_HIERARCHY_NAMES = {0: "NONE", 1: "1", 2: "2", 3: "4", 4: "AUTO"}
NETWORK_DIRECTORY = deliveries.values("dvbv5_folder", networks=True)
MAX_NAME = 80


def cable_channel(tp):
	"""[CHANNEL] block of a model.CableTransponder (frequency kHz in cables.xml, Hz in the dvbv5 format)."""
	return "\n".join(["[CHANNEL]", f"\tDELIVERY_SYSTEM = {CABLE_SYSTEM.get(tp.system, 'DVBC/ANNEX_A')}",
		f"\tFREQUENCY = {tp.frequency * 1000}", f"\tSYMBOL_RATE = {tp.symbol_rate}",
		f"\tINNER_FEC = {CABLE_FEC_NAMES.get(tp.fec_inner, 'AUTO')}",
		f"\tMODULATION = {CABLE_MODULATION.get(tp.modulation, 'QAM/AUTO')}",
		f"\tINVERSION = {INVERSION_NAMES.get(tp.inversion, 'AUTO')}"]) + "\n"


# Values only DVB-T2 has: AUTO in the DVBT block of a "DVB-T or T2" line.
T2_ONLY = {"MODULATION": {"QAM/256"}, "TRANSMISSION_MODE": {"1K", "16K", "32K"}, "GUARD_INTERVAL": {"1/128", "19/128", "19/256"}}
T2_BANDWIDTHS = (5, 6)  # 1.712 and 10 MHz


def terrestrial_channel(tp):
	"""[CHANNEL] block of a model.TerrestrialTransponder; two blocks, DVBT and DVBT2, for enigma2's "DVB-T or T2" (system -1),
	which has no value in the format. BANDWIDTH_HZ is a number in libdvbv5, so it is left out for auto. STREAM_ID: the PLP,
	for DVB-T2 (and for any line with a PLP other than 0); "DVB-T or T2" with PLP 0 names none, its PLP is not known."""
	if tp.system in (0, 1):
		return _terrestrial_block(tp, TERRESTRIAL_SYSTEM[tp.system], stream=tp.system == 1 or bool(tp.plp_id))
	first = [] if tp.bandwidth in T2_BANDWIDTHS else [_terrestrial_block(tp, "DVBT", stream=False, without=T2_ONLY)]
	return "\n".join([*first, _terrestrial_block(tp, "DVBT2", stream=bool(tp.plp_id))])


def _terrestrial_block(tp, system, stream, without=None):
	modes = {"MODULATION": T_MODULATION_NAMES.get(tp.constellation, "QAM/AUTO"),
		"TRANSMISSION_MODE": T_MODE_NAMES.get(tp.transmission_mode, "AUTO"), "GUARD_INTERVAL": T_GUARD_NAMES.get(tp.guard_interval, "AUTO")}
	for key, values in (without or {}).items():
		if modes[key] in values:
			modes[key] = "QAM/AUTO" if key == "MODULATION" else "AUTO"
	lines = ["[CHANNEL]", f"\tDELIVERY_SYSTEM = {system}", f"\tFREQUENCY = {tp.centre_frequency}"]
	if tp.bandwidth in TERRESTRIAL_BANDWIDTH:
		lines.append(f"\tBANDWIDTH_HZ = {TERRESTRIAL_BANDWIDTH[tp.bandwidth]}")
	lines += [f"\tCODE_RATE_HP = {T_FEC_NAMES.get(tp.code_rate_hp, 'AUTO')}",
		f"\tCODE_RATE_LP = {T_FEC_NAMES.get(tp.code_rate_lp, 'AUTO')}"]
	lines += [f"\t{key} = {value}" for key, value in modes.items()]
	lines += [f"\tHIERARCHY = {T_HIERARCHY_NAMES.get(tp.hierarchy_information, 'AUTO')}",
		f"\tINVERSION = {INVERSION_NAMES.get(tp.inversion, 'AUTO')}"]
	if stream:
		lines.append(f"\tSTREAM_ID = {tp.plp_id}")
	return "\n".join(lines) + "\n"


def _ascii(text):
	from ..official.common import ascii_text  # the same letters written out as in the network keys (Booßen -> Boossen)
	return ascii_text(text)


def network_file_name(net):
	"""'<country>-<name>' for a model.Network: Network("DE-kabelmusterstadt", "Kabel Musterstadt", "DEU") ->
	'de-Kabel_Musterstadt'; a region with a stable ID (region_id) is named after the ID instead. The country prefix as in dtv-scan-tables (lower case, "uk" for GB, "auto" without a
	country); the name without enigma2's system notes and the country name (as dvbgen/networks.py does for the key),
	letters and digits only, words joined by "_"."""
	from ..countries import NO_COUNTRY, alpha3, names
	from ..networks import clean_region, country_of
	cc = country_of(net.key)
	prefix = "auto" if cc == NO_COUNTRY else ("uk" if cc == "GB" else cc.lower())
	region_id = getattr(net, "region_id", None)
	if region_id:
		# a terrestrial region with a stable ID (dvbgen/region_ids.py): the file keeps its name when the region's shown
		# name changes ("gb:ofcom:winterhill" -> "uk-ofcom-winterhill")
		rest = re.sub(r"[^A-Za-z0-9-]+", "-", region_id.split(":", 1)[-1]).strip("-")[:MAX_NAME].strip("-")
		if rest:
			return f"{prefix}-{rest}"
	cleaned = clean_region(net.name)
	text = cleaned
	if cc != NO_COUNTRY:
		for n in sorted(names(cc) + [cc, alpha3(cc)], key=len, reverse=True):
			if n:
				text = re.sub(r"(?<![\w])" + re.escape(n) + r"(?![\w])", " ", text, flags=re.I)
	for candidate in (text, cleaned, net.name, net.key.split("-", 1)[-1]):
		name = re.sub(r"[^A-Za-z0-9]+", "_", _ascii(candidate)).strip("_")[:MAX_NAME].strip("_")
		if name:
			return f"{prefix}-{name}"
	return f"{prefix}-unnamed"


def export_networks(networks, delivery):
	"""-> {file name: text} for the networks (model.Network) of cables.xml (delivery "cable") or terrestrial.xml
	("terrestrial"). Two networks never share a file, also not on a file system that ignores case."""
	make = deliveries.pick(delivery, {"cable": cable_channel, "terrestrial": terrestrial_channel})
	files, taken = {}, set()
	for net in networks:
		if not net.transponders:
			continue
		base = network_file_name(net)
		name, n = base, 2
		while name.lower() in taken:
			name = f"{base}-{n}"
			n += 1
		taken.add(name.lower())
		title = re.sub(r"\s+", " ", str(net.name)).strip()
		files[name] = f"# {title}\n\n" + "\n".join(dict.fromkeys(make(tp) for tp in net.transponders))
	return files


# --- services (dvbgen/services.py): channels.dvbv5 per group ---------------------------------------------------------
# The channel format of libdvbv5 (dvbv5-zap, dvbv5-scan -o): one block per service, named after the service, with
# SERVICE_ID and the transponder. PIDs are not included: the cached PIDs of a receiver are box-specific and are not
# collected; dvbv5-zap finds them from the PAT/PMT with SERVICE_ID. VCHANNEL is the logical channel number when known.
CABLE_MODULATION = {0: "QAM/AUTO", 1: "QAM/16", 2: "QAM/32", 3: "QAM/64", 4: "QAM/128", 5: "QAM/256"}
CABLE_SYSTEM = {0: "DVBC/ANNEX_A", 1: "DVBC/ANNEX_C"}
TERRESTRIAL_SYSTEM = {0: "DVBT", 1: "DVBT2", -1: "DVBT"}
TERRESTRIAL_BANDWIDTH = {0: 8000000, 1: 7000000, 2: 6000000, 4: 5000000, 5: 1712000, 6: 10000000}  # enigma2 enum -> Hz


def _transponder_lines(delivery, tp):
	if delivery == "satellite":
		system = SYSTEMS.get(tp.get("system"), 0)
		lines = [f"\tDELIVERY_SYSTEM = {DELIVERY.get(system, 'DVBS')}", f"\tFREQUENCY = {tp['frequency']}",
			f"\tPOLARIZATION = {POLARIZATION['HVLR'.index(tp['polarization'])]}", f"\tSYMBOL_RATE = {tp['symbol_rate']}",
			f"\tINNER_FEC = {'AUTO' if tp.get('fec', 'auto') == 'auto' else tp['fec']}"]
		modulation = MODULATIONS.get(tp.get("modulation"))
		if modulation in MODULATION:
			lines.append(f"\tMODULATION = {MODULATION[modulation]}")
		lines.append("\tINVERSION = AUTO")
		if system != SYSTEMS["DVB-S2"]:
			return lines  # DVB-S has no input stream and no physical layer scrambling
		if tp.get("is_id") is not None and tp["is_id"] >= 0:
			lines.append(f"\tSTREAM_ID = {tp['is_id']}")
		return lines + pls_lines(tp.get("pls_mode"), tp.get("pls_code"))
	if delivery == "cable":
		return [f"\tDELIVERY_SYSTEM = {CABLE_SYSTEM.get(tp.get('system', 0), 'DVBC/ANNEX_A')}",
			f"\tFREQUENCY = {tp['frequency'] * 1000}", f"\tSYMBOL_RATE = {tp['symbol_rate']}", "\tINNER_FEC = AUTO",
			f"\tMODULATION = {CABLE_MODULATION.get(tp.get('modulation', 0), 'QAM/AUTO')}", "\tINVERSION = AUTO"]
	if delivery == "terrestrial":
		lines = [f"\tDELIVERY_SYSTEM = {TERRESTRIAL_SYSTEM.get(tp.get('system', 0), 'DVBT')}",
			f"\tFREQUENCY = {tp['centre_frequency']}"]
		if tp.get("bandwidth") in TERRESTRIAL_BANDWIDTH:
			lines.append(f"\tBANDWIDTH_HZ = {TERRESTRIAL_BANDWIDTH[tp['bandwidth']]}")
		lines += ["\tCODE_RATE_HP = AUTO", "\tCODE_RATE_LP = AUTO", "\tMODULATION = QAM/AUTO", "\tTRANSMISSION_MODE = AUTO",
			"\tGUARD_INTERVAL = AUTO", "\tHIERARCHY = AUTO", "\tINVERSION = AUTO"]
		if tp.get("system") == 1:
			lines.append(f"\tSTREAM_ID = {tp.get('plp_id', 0)}")
		return lines
	raise deliveries.unknown(delivery)


def channel_name(service):
	name = re.sub(r"\s+", " ", re.sub(r"[\[\]\r\n]", " ", service.get("name") or "")).strip()
	return name or f"Service {service['sid']}"


def service_channels(data):
	"""channels.dvbv5 text from a services.json (dict)."""
	delivery = data["delivery"]
	summary = data.get("summary", {})
	out = [f"# {data.get('format', 'dvb-tuning-services')} v{data.get('version', 1)}: {delivery} {data.get('group', '')}, "
		f"generated {data.get('generated', '')}; {summary.get('services', 0)} services ({summary.get('new', 0)} new, "
		f"{summary.get('gone', 0)} gone since the previous version), confirmed by {summary.get('receivers', 0)} receivers",
		"# made from services.json (docs/data/services.md); no PIDs: dvbv5-zap reads them from the PMT with SERVICE_ID", ""]
	for tp in data["transponders"]:
		transponder = _transponder_lines(delivery, tp)
		for s in tp["services"]:
			block = [f"[{channel_name(s)}]", f"\tSERVICE_ID = {s['sid']}"]
			if s.get("lcn") is not None:
				block.append(f"\tVCHANNEL = {s['lcn']}")
			out += block + transponder + [""]
	return "\n".join(out)


# --- the format check (validate) and the archive ------------------------------------------------------------------------
# The names libdvbv5 accepts (v4l-utils lib/libdvbv5/dvb-v5.c: fe_code_rate_name, fe_modulation_name,
# fe_transmission_mode_name, fe_guard_interval_name, fe_hierarchy_name, fe_inversion_name, dvb_sat_pol_name,
# fe_bandwidth_name) for the keys this export writes; a value outside its table makes libdvbv5 refuse the whole file.
CODE_RATES = frozenset("1/2 1/3 1/4 2/3 2/5 3/4 3/5 4/5 4/15 5/6 5/9 6/7 7/8 7/9 7/15 8/9 8/15 9/10 9/20 11/15 11/20 "
	"11/45 13/18 13/45 14/45 23/36 25/36 26/45 28/45 32/45 77/90 AUTO NONE".split())
MODULATIONS_V5 = frozenset("APSK/8_L APSK/16 APSK/16_L APSK/32 APSK/32_L APSK/64 APSK/64_L DQPSK PSK/8 QAM/4_NR QAM/16 "
	"QAM/32 QAM/64 QAM/128 QAM/256 QAM/1024 QAM/4096 QAM/AUTO QPSK VSB/8 VSB/16".split())
VALUES = {
	"INNER_FEC": CODE_RATES, "CODE_RATE_HP": CODE_RATES, "CODE_RATE_LP": CODE_RATES, "MODULATION": MODULATIONS_V5,
	"TRANSMISSION_MODE": frozenset("1K 2K 4K 8K 16K 32K AUTO C1 C3780".split()),
	"GUARD_INTERVAL": frozenset("1/4 1/8 1/16 1/32 1/64 1/128 19/128 19/256 AUTO PN420 PN595 PN945".split()),
	"HIERARCHY": frozenset("1 2 4 AUTO NONE".split()), "INVERSION": frozenset("AUTO OFF ON".split()),
	"POLARIZATION": frozenset("HORIZONTAL VERTICAL LEFT RIGHT".split()),
}
BANDWIDTHS = frozenset({1712000, 5000000, 6000000, 7000000, 8000000, 10000000})
# The keys per delivery system (lib/libdvbv5/dvb-v5-std.c, sys_*_props, plus POLARIZATION, which libdvbv5 keeps as a
# property of its own) that this export writes; PLS_CODE and PLS_MODE: TVHeadend's keys, skipped by libdvbv5.
KEYS = {
	"DVBS": {"FREQUENCY", "POLARIZATION", "SYMBOL_RATE", "INNER_FEC", "INVERSION", "MODULATION"},
	"DVBS2": {"FREQUENCY", "POLARIZATION", "SYMBOL_RATE", "INNER_FEC", "INVERSION", "MODULATION", "STREAM_ID",
		"PLS_CODE", "PLS_MODE"},
	"DVBC/ANNEX_A": {"FREQUENCY", "SYMBOL_RATE", "INNER_FEC", "MODULATION", "INVERSION"},
	"DVBT": {"FREQUENCY", "BANDWIDTH_HZ", "CODE_RATE_HP", "CODE_RATE_LP", "MODULATION", "TRANSMISSION_MODE",
		"GUARD_INTERVAL", "HIERARCHY", "INVERSION", "STREAM_ID"},
}
KEYS["DVBC/ANNEX_C"] = KEYS["DVBC/ANNEX_A"]
KEYS["DVBT2"] = KEYS["DVBT"]
# DVBS in libdvbv5 has no MODULATION, but dtv-scan-tables writes QPSK there and libdvbv5 accepts it (a key the delivery
# system does not use is dropped when tuning); DVBT has no STREAM_ID in libdvbv5, written only for a PLP other than 0.
REQUIRED = {"DVBS": ("FREQUENCY", "POLARIZATION", "SYMBOL_RATE"), "DVBS2": ("FREQUENCY", "POLARIZATION", "SYMBOL_RATE"),
	"DVBC/ANNEX_A": ("FREQUENCY", "SYMBOL_RATE"), "DVBC/ANNEX_C": ("FREQUENCY", "SYMBOL_RATE"), "DVBT": ("FREQUENCY",),
	"DVBT2": ("FREQUENCY",)}
FOLDER_SYSTEMS = {"dvb-s": {"DVBS", "DVBS2"}, "dvb-c": {"DVBC/ANNEX_A", "DVBC/ANNEX_C"}, "dvb-t": {"DVBT", "DVBT2"}}
# FREQUENCY: kHz for satellite, Hz for cable and terrestrial (the limits of dvbgen/model.py).
FREQUENCY_RANGE = {"dvb-s": FREQUENCY_LIMITS[SATELLITE], "dvb-c": tuple(1000 * f for f in FREQUENCY_LIMITS[CABLE]),
	"dvb-t": tuple(1000 * f for f in FREQUENCY_LIMITS[TERRESTRIAL])}
NUMBER_RANGE = {"SYMBOL_RATE": (1000, 100000000), "STREAM_ID": (0, 255), "PLS_CODE": STREAM_LIMITS["pls_code"],
	"PLS_MODE": STREAM_LIMITS["pls_mode"]}
FILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+&-]*$")
LINE = re.compile(r"^\t([A-Z_0-9/]+) = (\S(?:.*\S)?)$")


def validate(text, folder, name="file"):
	"""Strict check of one file of dvb-s/, dvb-c/ or dvb-t/ (folder) against the format libdvbv5 reads (VALUES, KEYS)
	and the way this export writes it: ASCII (the name in the comment lines may be UTF-8), comment lines only before the first block, every block "[CHANNEL]" with
	one tab-indented "KEY = VALUE" per line, no key twice, the keys of its delivery system, the required ones present,
	numbers in their range. -> list of problems ("<name> line <n>: ..."), empty when the file is right."""
	problems = []

	def bad(n, what):
		problems.append(f"{name} line {n}: {what}")

	if not FILE_NAME.match(name.rsplit("/", 1)[-1]):
		problems.append(f"{name}: the file name is not plain ASCII letters, digits and . _ + & -")
	if not all(line.isascii() for line in text.split("\n") if not line.startswith("#")):
		problems.append(f"{name}: not ASCII outside the comment lines")
	if not text.endswith("\n"):
		problems.append(f"{name}: no new line at the end")
	blocks, block, started = [], None, False
	for n, line in enumerate(text.split("\n")[:-1] if text.endswith("\n") else text.split("\n"), 1):
		if line.startswith("#") and not started:
			continue
		if line == "":
			if block is not None:
				blocks.append(block)
				block = None
			continue
		if line == "[CHANNEL]":
			if block is not None:
				bad(n, "a block without an empty line before it")
				blocks.append(block)
			block, started = (n, {}), True
			continue
		m = LINE.match(line)
		if not m or block is None:
			bad(n, f"not a [CHANNEL] heading or a tab-indented KEY = VALUE line in a block: {line[:60]!r}")
			continue
		key, value = m.groups()
		if key in block[1]:
			bad(n, f"{key} twice in one block")
		block[1][key] = (n, value)
	if block is not None:
		blocks.append(block)
	if not blocks:
		problems.append(f"{name}: no [CHANNEL] block")
	for start, fields in blocks:
		system = fields.get("DELIVERY_SYSTEM", (start, None))[1]
		if system not in FOLDER_SYSTEMS.get(folder, ()):
			bad(start, f"DELIVERY_SYSTEM {system!r} does not belong in {folder}/")
			continue
		for key in REQUIRED[system]:
			if key not in fields:
				bad(start, f"{key} missing")
		for key, (n, value) in fields.items():
			if key == "DELIVERY_SYSTEM":
				continue
			if key not in KEYS[system]:
				bad(n, f"{key} is not a key of {system}")
			elif key in VALUES:
				if value not in VALUES[key]:
					bad(n, f"{key} = {value}: not a value libdvbv5 knows")
			elif not value.isdigit():
				bad(n, f"{key} = {value}: not a whole number")
			elif key == "FREQUENCY":
				low, high = FREQUENCY_RANGE[folder]
				if not low <= int(value) <= high:
					bad(n, f"FREQUENCY = {value}: outside {low}-{high} ({'kHz' if folder == 'dvb-s' else 'Hz'})")
			elif key == "BANDWIDTH_HZ":
				if int(value) not in BANDWIDTHS:
					bad(n, f"BANDWIDTH_HZ = {value}: not a bandwidth libdvbv5 knows")
			elif key in NUMBER_RANGE:
				low, high = NUMBER_RANGE[key]
				if not low <= int(value) <= high:
					bad(n, f"{key} = {value}: outside {low}-{high}")
		if ("PLS_CODE" in fields) != ("PLS_MODE" in fields):
			bad(start, "PLS_CODE and PLS_MODE go together")
	return problems


def validate_folder(directory):
	"""validate() for every file of directory/dvb-s, dvb-c and dvb-t; a file in another place (other than README.md,
	SHA256SUMS and the archive) is a problem too. -> (number of files checked, problems)."""
	problems, count = [], 0
	for entry in sorted(os.listdir(directory)):
		path = os.path.join(directory, entry)
		if entry in FOLDER_SYSTEMS and os.path.isdir(path):
			for name in sorted(os.listdir(path)):
				with open(os.path.join(path, name), encoding="utf-8", errors="replace") as f:  # NOSONAR - file name made by this module (sanitised), folder from the caller
					problems += validate(f.read(), entry, f"{entry}/{name}")
				count += 1
		elif entry not in ("README.md", "SHA256SUMS", ARCHIVE):
			problems.append(f"{entry}: not a file of the dvbv5 folder")
	return count, problems


ARCHIVE = "dvbv5.tar.gz"


def archive(directory):
	"""directory/dvbv5.tar.gz with README.md and dvb-s/, dvb-c/, dvb-t/ under dvbv5/. -> its path."""
	return pack(directory, "dvbv5", ARCHIVE)
