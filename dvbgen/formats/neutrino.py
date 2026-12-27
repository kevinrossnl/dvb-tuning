"""satellites.xml, cables.xml and terrestrial.xml in the format of Neutrino (the Tuxbox-Project's gui-neutrino and its
forks, such as neutrino-ddt and neutrino-tangos). Format and sources: docs/data/formats/neutrino.md.

Neutrino reads its scan lists from CONFIGDIR (/var/tuxbox/config) in zapit's CServiceManager::LoadScanXml and
ParseSatTransponders (src/zapit/getservices.cpp). The element and attribute names are those of enigma2's lists, but
the values of cable and terrestrial lines are the enums of the Linux DVB API (linux/dvb/frontend.h), which zapit puts
into the DTV_* properties as they are, and some defaults differ. What this module writes:

	satellites.xml   <sat name flags position>, position in tenths of a degree, west negative (as enigma2)
	                 <transponder frequency (kHz) symbol_rate polarization fec_inner system modulation
	                  [is_id] [pls_mode pls_code]>
	                 polarization, fec_inner and system: the values of enigma2; modulation: enigma2's, but 3 (QAM16
	                 in enigma2, 8APSK in Neutrino) is written as 0 (auto); is_id only when above 0 (Neutrino reads 0
	                 as "no stream filter"); PLS always as a gold code (pls_mode 1): zapit hands pls_code to the
	                 driver as the scrambling sequence index and reads pls_mode 0 as gold.
	cables.xml       <cable name flags><transponder frequency (kHz) symbol_rate fec_inner modulation system>
	                 fec_inner and modulation: Linux DVB API enums (FEC_AUTO 9, QAM_AUTO 6); system 0 (DVB-C).
	terrestrial/<country>.xml
	                 <terrestrial name flags><transponder frequency (kHz) bandwidth constellation transmission_mode
	                  code_rate_HP code_rate_LP guard_interval hierarchy system [plp_id]>
	                 all Linux DVB API enums; enigma2's "DVB-T or T2" becomes two lines, system 0 and system 1, as
	                 Neutrino has no automatic choice (a line without system is DVB-T2 there).

Neutrino numbers cable and terrestrial entries with made-up positions (terrestrial 0xE11.., cable 0xF01..) and tells
the two apart by those positions (SAT_POSITION_TERR, SAT_POSITION_CABLE in src/zapit/satconfig.h): a file with more
than MAX_TERRESTRIAL terrestrial or MAX_CABLE cable entries gives the later ones the wrong frontend. Terrestrial is
therefore one file per country (split in parts when a country has more), cable one file (split in parts when needed).
Entries are found back by name (CServiceManager::GetSatellitePosition), so every name is unique among the satellites,
the cable providers and the terrestrial file it is in.

Values that have no field in Neutrino's lists are left out: inversion (zapit always tunes with INVERSION_AUTO), the
countrycode, the T2MI values of a satellite transponder (t2mi_plp_id, t2mi_pid) and DVB-C annex C (written as DVB-C,
system 1 is ISDB-C in Neutrino). Satellite transponders whose only sources are channel lists with a restricted
licence are left out, as in every export (dvbgen/formats/licence.py).
"""
import math
import os
import re
from xml.sax.saxutils import escape

from .. import deliveries
from ..model import CABLE, FREQUENCY_LIMITS, PLS_GOLD, PLS_GOLD_MAX, PLS_ROOT, SATELLITE, SYMBOL_RATE_LIMITS, TERRESTRIAL
from .packing import pack

MAX_TERRESTRIAL = 0xEFF - 0xE11 + 1  # 239: 0xE11 .. 0xEFF
MAX_CABLE = 0xFFF - 0xF01 + 1  # 255: 0xF01 .. 0xFFF
GENERIC = "generic"  # file name of the terrestrial lists without a country

# enigma2 -> Neutrino
SAT_MODULATION = {0: 0, 1: 1, 2: 2, 3: 0, 4: 4, 5: 5}  # 3: QAM16 in enigma2, 8APSK in Neutrino: auto
# Linux DVB API (enum fe_code_rate): FEC_NONE 0, 1/2 1, 2/3 2, 3/4 3, 4/5 4, 5/6 5, 6/7 6, 7/8 7, 8/9 8, AUTO 9,
# 3/5 10, 9/10 11
CABLE_FEC = {0: 9, 1: 1, 2: 2, 3: 3, 4: 5, 5: 7, 6: 8, 7: 10, 8: 4, 9: 11, 10: 6, 15: 0}
CABLE_MODULATION = {0: 6, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5}  # enum fe_modulation: QAM_16 1 .. QAM_256 5, QAM_AUTO 6
T_FEC = {0: 1, 1: 2, 2: 3, 3: 5, 4: 7, 5: 9, 6: 6, 7: 8}  # enigma2 terrestrial FEC -> enum fe_code_rate
T_BANDWIDTH = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 6, 6: 5}  # enum fe_bandwidth: 8 0, 7 1, 6 2, AUTO 3, 5 4, 10 5, 1.712 6
T_CONSTELLATION = {0: 0, 1: 1, 2: 3, 3: 6, 4: 5}  # QPSK 0, QAM_16 1, QAM_64 3, QAM_256 5, QAM_AUTO 6
T_MODE = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6}  # enum fe_transmit_mode: the same numbers as enigma2
T_GUARD = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 7}  # enum fe_guard_interval: the same numbers as enigma2
T_HIERARCHY = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4}  # enum fe_hierarchy: the same numbers as enigma2
T_AUTO = {"bandwidth": 3, "constellation": 6, "transmission_mode": 2, "code_rate": 9, "guard_interval": 4,
	"hierarchy": 4}


def _attr(text):
	return escape(str(text), {'"': "&quot;"})


def _header(root, what, header):
	out = ['<?xml version="1.0" encoding="UTF-8"?>', "<!--", f"\tNeutrino {what}, made from the enigma2 lists of this run"]
	if header:
		out.append(f"\t{header}".replace("--", "-"))
	out += ["\tFormat and values: docs/data/formats/neutrino.md of the main branch", "-->", f"<{root}>"]
	return out


def _gold(root):
	from .enigma2 import root2gold
	return root2gold(root)


def unique_name(name, taken):
	"""name, or "name (2)", "name (3)", ... when it is taken (Neutrino finds cable and terrestrial entries by name);
	the result is added to taken."""
	name = re.sub(r"\s+", " ", str(name)).strip() or "unnamed"
	result, n = name, 2
	while result in taken:
		result = f"{name} ({n})"
		n += 1
	taken.add(result)
	return result


# --- satellites -------------------------------------------------------------------------------------------------------
def sat_transponder(tp):
	"""<transponder .../> of a model.Transponder."""
	attrs = [f'frequency="{tp.frequency}"', f'symbol_rate="{tp.symbol_rate}"', f'polarization="{tp.polarization}"',
		f'fec_inner="{tp.fec_inner}"', f'system="{tp.system}"', f'modulation="{SAT_MODULATION.get(tp.modulation, 0)}"']
	if tp.is_id is not None and tp.is_id > 0:
		attrs.append(f'is_id="{tp.is_id}"')
	if tp.pls_mode is not None or tp.pls_code is not None:
		mode = PLS_GOLD if tp.pls_mode is None else tp.pls_mode
		code = 0 if tp.pls_code is None else tp.pls_code
		if mode == PLS_ROOT:
			code = _gold(code)
		if code:
			attrs += [f'pls_mode="{PLS_GOLD}"', f'pls_code="{code}"']
	return f"\t\t<transponder {' '.join(attrs)} />"


def satellites_xml(satellites, header=None, taken=None):
	"""-> the text. Neutrino keeps the transponders per position and empties them for every <sat> it reads, so two entries
	with one position become one (the first name)."""
	taken = set() if taken is None else taken
	entries = {}
	for sat in satellites:
		lines = [sat_transponder(tp) for tp in sat.transponders]
		if not lines:
			continue
		if sat.position in entries:
			entries[sat.position][2].extend(lines)
		else:
			entries[sat.position] = (unique_name(sat.name, taken), sat.flags, lines)
	out = _header("satellites", "satellites.xml (/var/tuxbox/config/satellites.xml)", header)
	for position, (name, flags, lines) in entries.items():
		out.append(f'\t<sat name="{_attr(name)}" flags="{flags}" position="{position}">')
		out += lines
		out.append("\t</sat>")
	out.append("</satellites>")
	return "\n".join(out) + "\n"


# --- cable and terrestrial ------------------------------------------------------------------------------------------
def cable_transponder(tp):
	return (f'\t\t<transponder frequency="{tp.frequency}" symbol_rate="{tp.symbol_rate}" '
		f'fec_inner="{CABLE_FEC.get(tp.fec_inner, 9)}" modulation="{CABLE_MODULATION.get(tp.modulation, 6)}" system="0" />')


def terrestrial_transponders(tp):
	"""One <transponder .../> per delivery system: DVB-T (system 0), DVB-T2 (system 1, with plp_id), or both for
	enigma2's "DVB-T or T2" (-1)."""
	common = (f'frequency="{(tp.centre_frequency + 500) // 1000}" '
		f'bandwidth="{T_BANDWIDTH.get(tp.bandwidth, T_AUTO["bandwidth"])}" '
		f'constellation="{T_CONSTELLATION.get(tp.constellation, T_AUTO["constellation"])}" '
		f'transmission_mode="{T_MODE.get(tp.transmission_mode, T_AUTO["transmission_mode"])}" '
		f'code_rate_HP="{T_FEC.get(tp.code_rate_hp, T_AUTO["code_rate"])}" '
		f'code_rate_LP="{T_FEC.get(tp.code_rate_lp, T_AUTO["code_rate"])}" '
		f'guard_interval="{T_GUARD.get(tp.guard_interval, T_AUTO["guard_interval"])}" '
		f'hierarchy="{T_HIERARCHY.get(tp.hierarchy_information, T_AUTO["hierarchy"])}"')
	systems = (0, 1) if tp.system not in (0, 1) else (tp.system,)
	return [f'\t\t<transponder {common} system="{s}"' + (f' plp_id="{tp.plp_id or 0}"' if s == 1 else "") + " />"
		for s in systems]


def parts(items, limit):
	"""items split in the fewest parts of at most limit, of nearly equal size, in their order."""
	if len(items) <= limit:
		return [items]
	n = math.ceil(len(items) / limit)
	size = math.ceil(len(items) / n)
	return [items[i:i + size] for i in range(0, len(items), size)]


def _networks_xml(delivery, networks, taken, header, note):
	kind = deliveries.get(delivery)
	root, element = kind.root, kind.element
	what, lines_of = deliveries.pick(delivery, {
		"cable": ("cables.xml (/var/tuxbox/config/cables.xml)", lambda tp: [cable_transponder(tp)]),
		"terrestrial": ("terrestrial.xml (install as /var/tuxbox/config/terrestrial.xml)", terrestrial_transponders)})
	out = _header(root, what, header)
	if note:
		out.insert(-3, f"\t{note}".replace("--", "-"))
	names = set(taken)
	for net in networks:
		out.append(f'\t<{element} name="{_attr(unique_name(net.name, names))}" flags="{net.flags}">')
		for tp in net.transponders:
			out += lines_of(tp)
		out.append(f"\t</{element}>")
	out.append(f"</{root}>")
	return "\n".join(out) + "\n", names


def _numbered(base, chunks):
	return [(base if len(chunks) == 1 else f"{base}-{i}", chunk) for i, chunk in enumerate(chunks, 1)]


def cables_files(networks, header=None, taken=None):
	"""-> {file name: text}: "cables.xml", or "cables-1.xml", "cables-2.xml", ... when there are more than MAX_CABLE
	providers. The names of the providers are added to taken."""
	taken = set() if taken is None else taken
	nets = [n for n in networks if n.transponders]
	chunks = parts(nets, MAX_CABLE)
	files, names = {}, set(taken)
	for i, (base, chunk) in enumerate(_numbered("cables", chunks), 1):
		note = f"Part {i} of {len(chunks)}" if len(chunks) > 1 else None
		files[f"{base}.xml"], new = _networks_xml("cable", chunk, names, header, note)
		names |= new
	taken |= names
	return files


def cable_country_files(networks, header=None, taken=None):
	"""-> {"cables/<country>.xml": text}: the providers of cables.xml per country (GENERIC: the search lists), for a
	receiver that takes only its own countries. taken: the names of the satellites. A country above MAX_CABLE is left
	out (cables.xml is then in parts itself)."""
	by_country = {}
	for net in networks:
		if net.transponders:
			by_country.setdefault(country_file(net), []).append(net)
	return {f"cables/{cc}.xml": _networks_xml("cable", nets, taken or set(), header, None)[0]
		for cc, nets in sorted(by_country.items()) if len(nets) <= MAX_CABLE}


def country_file(net):
	"""File name (without .xml) of a terrestrial network: its ISO 3166-1 alpha-2 code in lower case, GENERIC without
	a country."""
	from ..countries import NO_COUNTRY
	from ..networks import country_of
	cc = country_of(net.key)
	return GENERIC if cc == NO_COUNTRY or not cc else cc.lower()


def terrestrial_files(networks, header=None, taken=None):
	"""-> {"terrestrial/<country>.xml": text}, a country with more than MAX_TERRESTRIAL regions in parts
	("terrestrial/<country>-1.xml", ...). taken: the names of the satellites and cable providers; each file only
	needs its own names unique among those."""
	taken = set() if taken is None else taken
	by_country = {}
	for net in networks:
		if net.transponders:
			by_country.setdefault(country_file(net), []).append(net)
	files = {}
	for cc in sorted(by_country):
		chunks = parts(by_country[cc], MAX_TERRESTRIAL)
		for i, (base, chunk) in enumerate(_numbered(cc, chunks), 1):
			note = f"Part {i} of {len(chunks)} of this country" if len(chunks) > 1 else None
			files[f"terrestrial/{base}.xml"] = _networks_xml("terrestrial", chunk, taken, header, note)[0]
	return files


README = """# Neutrino scan lists

The transponders of this run for Neutrino (the Tuxbox-Project's gui-neutrino and forks such as neutrino-ddt and
neutrino-tangos), which reads its scan lists from `/var/tuxbox/config`:

- `satellites.xml`: copy to `/var/tuxbox/config/satellites.xml`.
- `cables.xml`: copy to `/var/tuxbox/config/cables.xml`.
- `cables/<country>.xml`: the providers of one country (`generic.xml`: the search lists), to use as `cables.xml`
  instead of the whole list.
- `terrestrial/<country>.xml`: one file per country (lower-case ISO country code, `generic.xml` for the lists meant
  for any country); copy the one of your country to `/var/tuxbox/config/terrestrial.xml`. A country with more than
  239 regions is split in parts (`<country>-1.xml`, `<country>-2.xml`): Neutrino can not tell more terrestrial
  entries in one file apart from cable entries.

Restart Neutrino (or the box) and scan. The values are those of Neutrino's own lists: cable and terrestrial values
are the enums of the Linux DVB API, frequencies in kHz. enigma2's "DVB-T or T2" is written as two lines (DVB-T and
DVB-T2), because Neutrino does not try both. Not in the format and left out: inversion, the country code, the T2MI
values of satellite transponders. Left out as well: satellite transponders that only the channel list HansSettings
knows (its licence, CC BY-NC 4.0, does not allow free reuse).
The format and every value: `docs/data/formats/neutrino.md` of the main branch.
Licence of these files: the same terms as the enigma2 lists (see the README of the main branch).
"""


def export(lists, header=None):
	"""lists: {delivery type: its list} (dvbgen/formats/registry.py). -> ({relative path: text}, None: nothing is left
	out)."""
	taken = set()
	files = {"satellites.xml": satellites_xml(lists.get("satellite") or [], header, taken)}
	if lists.get("cable"):
		files.update(cable_country_files(lists["cable"], header, taken))
		files.update(cables_files(lists["cable"], header, taken))
	if lists.get("terrestrial"):
		files.update(terrestrial_files(lists["terrestrial"], header, taken))
	files["README.md"] = README
	return files, None


# --- check of the files as published, and the archive ----------------------------------------------------------------
ARCHIVE = "neutrino.tar.gz"
SAT_FEC = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 15}
# element -> (required attributes and the values each may have; a range is (low, high) inclusive)
CHECKS = {
	"sat": {"frequency": FREQUENCY_LIMITS[SATELLITE], "symbol_rate": SYMBOL_RATE_LIMITS[SATELLITE], "polarization": {0, 1, 2, 3},
		"fec_inner": SAT_FEC, "system": {0, 1}, "modulation": set(SAT_MODULATION.values())},
	# Neutrino reads a cable frequency above 1000000 as Hz and a terrestrial one below 1000000 as kHz: kHz below 1000000
	"cable": {"frequency": FREQUENCY_LIMITS[CABLE], "symbol_rate": SYMBOL_RATE_LIMITS[CABLE], "fec_inner": set(CABLE_FEC.values()),
		"modulation": set(CABLE_MODULATION.values()), "system": {0}},
	"terrestrial": {"frequency": FREQUENCY_LIMITS[TERRESTRIAL], "bandwidth": set(T_BANDWIDTH.values()),
		"constellation": set(T_CONSTELLATION.values()), "transmission_mode": set(T_MODE.values()),
		"code_rate_HP": set(T_FEC.values()), "code_rate_LP": set(T_FEC.values()), "guard_interval": set(T_GUARD.values()),
		"hierarchy": set(T_HIERARCHY.values()), "system": {0, 1}},
}
OPTIONAL_CHECKS = {"sat": {"is_id": (1, 255), "pls_mode": {PLS_GOLD}, "pls_code": (1, PLS_GOLD_MAX)},
	"terrestrial": {"plp_id": (0, 255)}}
ROOTS = {"sat": "satellites", "cable": "cables", "terrestrial": "locations"}
LIMITS = {"cable": MAX_CABLE, "terrestrial": MAX_TERRESTRIAL}


def _value_ok(value, allowed):
	try:
		n = int(value)
	except (TypeError, ValueError):
		return False
	if str(n) != value:
		return False
	return allowed[0] <= n <= allowed[1] if isinstance(allowed, tuple) else n in allowed


def validate(text, element, name, taken=()):
	"""Problems of one file as Neutrino reads it: XML, root, entries (at most LIMITS, unique names, also against taken:
	the names of the other files a box loads with it; satellites: unique positions), every transponder with the
	attributes of CHECKS and values Neutrino understands. -> (problems, names of the entries)."""
	import xml.etree.ElementTree as ET
	try:
		root = ET.fromstring(text.encode("utf-8"))
	except ET.ParseError as e:
		return [f"{name}: no valid XML ({e})"], set()
	problems, names, positions = [], set(), set()
	if root.tag != ROOTS[element]:
		problems.append(f"{name}: root <{root.tag}>, expected <{ROOTS[element]}>")
	entries = list(root)
	if any(e.tag != element for e in entries):
		problems.append(f"{name}: an element other than <{element}> under the root")
	entries = [e for e in entries if e.tag == element]
	if element in LIMITS and len(entries) > LIMITS[element]:
		problems.append(f"{name}: {len(entries)} entries, Neutrino tells at most {LIMITS[element]} apart")
	for e in entries:
		label = e.get("name") or ""
		if not label.strip():
			problems.append(f"{name}: an entry without a name")
		elif label in names or label in taken:
			problems.append(f"{name}: the name {label!r} is used twice")
		names.add(label)
		if element == "sat":
			if not _value_ok(e.get("position"), (-1800, 1802)):
				problems.append(f"{name}: {label}: position {e.get('position')!r}")
			elif e.get("position") in positions:
				problems.append(f"{name}: position {e.get('position')} twice (Neutrino keeps one)")
			positions.add(e.get("position"))
		tps = list(e)
		if not tps:
			problems.append(f"{name}: {label}: no transponders")
		for tp in tps:
			if tp.tag != "transponder":
				problems.append(f"{name}: {label}: <{tp.tag}>")
				continue
			known = {**CHECKS[element], **OPTIONAL_CHECKS.get(element, {})}
			for key, allowed in known.items():
				value = tp.get(key)
				if value is None:
					if key in CHECKS[element]:
						problems.append(f"{name}: {label}: a transponder without {key}")
				elif not _value_ok(value, allowed):
					problems.append(f"{name}: {label}: {key}={value!r}")
			for key in tp.attrib:
				if key not in known:
					problems.append(f"{name}: {label}: unknown attribute {key}")
			if (tp.get("pls_mode") is None) != (tp.get("pls_code") is None):
				problems.append(f"{name}: {label}: pls_mode and pls_code go together")
			if element == "terrestrial" and (tp.get("plp_id") is not None) != (tp.get("system") == "1"):
				problems.append(f"{name}: {label}: plp_id on DVB-T2 lines only, and on each")
	return problems, names


def validate_folder(directory):
	"""validate() for satellites.xml, cables.xml (or its parts) and every terrestrial/<country>.xml of a Neutrino
	folder; any other file (than README.md, SHA256SUMS and the archive) is a problem. -> (files checked, problems)."""
	problems, count, taken = [], 0, set()

	def read(rel):
		with open(os.path.join(directory, *rel.split("/")), encoding="utf-8", errors="replace") as f:
			return f.read()

	entries = sorted(os.listdir(directory))
	if "satellites.xml" not in entries:
		problems.append("satellites.xml: missing")
	else:
		found, names = validate(read("satellites.xml"), "sat", "satellites.xml")
		problems += found
		taken |= names
		count += 1
	satellites = set(taken)
	cables = [n for n in entries if re.fullmatch(r"cables(-\d+)?\.xml", n)]
	for n in cables:
		found, names = validate(read(n), "cable", n, taken)
		problems += found
		taken |= names
		count += 1
	if "cables.xml" in cables and len(cables) > 1:
		problems.append("cables.xml next to cables-<n>.xml")
	for n in entries:
		path = os.path.join(directory, n)
		if n == "cables" and os.path.isdir(path):
			for t in sorted(os.listdir(path)):
				if not re.fullmatch(r"([a-z]{2}|" + GENERIC + r")\.xml", t):
					problems.append(f"cables/{t}: not a <country>.xml")
					continue
				problems += validate(read(f"cables/{t}"), "cable", f"cables/{t}", satellites)[0]
				count += 1
		elif n == "terrestrial" and os.path.isdir(path):
			for t in sorted(os.listdir(path)):
				if not re.fullmatch(r"([a-z]{2}|" + GENERIC + r")(-\d+)?\.xml", t):
					problems.append(f"terrestrial/{t}: not a <country>.xml")
					continue
				problems += validate(read(f"terrestrial/{t}"), "terrestrial", f"terrestrial/{t}", taken)[0]
				count += 1
		elif n not in ("satellites.xml", "README.md", "SHA256SUMS", ARCHIVE) and n not in cables:
			problems.append(f"{n}: not a file of the Neutrino folder")
	return count, problems


def archive(directory):
	"""directory/neutrino.tar.gz with README.md, satellites.xml, cables*.xml, cables/ and terrestrial/ under neutrino/. -> its
	path."""
	return pack(directory, "neutrino", ARCHIVE)
