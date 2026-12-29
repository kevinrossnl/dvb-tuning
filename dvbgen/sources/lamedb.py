"""Source: an enigma2 lamedb (v4 or lamedb5) from a receiver: the transponders it actually found when scanning.

	lamedb5:  t:00c00000:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:2:0:2
	          t:00ebaffd:0c9e:0003,s:12285000:30000000:1:2:235:2:0:1:2:0:2[,MIS/PLS:is_id:pls_code:pls_mode][,T2MI:plp:pid]
	lamedb v4 (transponders section):
		00c00000:03ea:0001
			s 11229000:22000000:1:2:192:2:0:1:2:0:2
		/
	s: frequency:symbol_rate:polarization:fec:orbital_position:inversion:flags[:system:modulation:rolloff:pilot[:is_id:pls_code:pls_mode[:t2mi_plp_id:t2mi_pid]]]
The orbital position is the position of the satellites.xml entry the receiver tuned with, band step included: enigma2
stores the position of the tuned entry (eDVBFrontendParametersSatellite.orbital_position, from the <sat position=...>
of satellites.xml), and a transponder found through the network information (NIT) gets the position of the transponder
it was found on when the NIT position is within 0.5 degree (eDVBScan, lib/dvb/scan.cpp). With the satellites.xml of
oe-alliance, OpenPLi or this project a C-band transponder of 37.5W is stored at -376 (3224) and a Ka-band one of 19.2E
at 194, so the position is taken as stored; no band step is added. A receiver with a satellites.xml that lists a
C- or Ka-band transponder at the real position stores the real position; the normal alignment (dvbgen/combine.py
align(), same band, within 0.3 degree) moves it to the position of the reference.

Services (lamedb5 only): the s: lines of a transponder are attached to its observation (Observation.tsid, onid,
namespace as stored, services), read as enigma2 reads them (dvbgen/formats/lamedb5.py). Cached PIDs, CA IDs and flags are
box-specific and dropped; a service without a name (a placeholder the receiver made without SDT data) is skipped.
The l: lines of a receiver upload (l:SID:NAMESPACE:TSID:ONID:NUMBER, the logical channel number the network gives the
service; enigma2 itself skips them) set Service.lcn. lamedb v4 files (the channel lists) give no services.

Satellite transponders (s:) are always read. Cable (c:) and terrestrial (t:) transponders of a lamedb5 are only read
for a receiver upload whose description (the .json next to the .lamedb5) has the explicit opt-in for that delivery
system ("opt_in": ["cable"] with "cable": {"country": "NL", "provider": "..."}; "terrestrial": {"country", "region"};
see scripts/checks/receiver_pr.py and receiver_networks()). Their network is "<ISO country>-<compact name>"
(dvbgen/networks.py network_key), the same normalisation as the open sources, so a receiver's provider or region falls
together with the same network of cables.xml / terrestrial.xml where the names agree. A cable or terrestrial line without
TSID and ONID (both 0) and without services is no evidence (no_evidence()): a tuner driver can report a lock where there is
nothing, and nothing else in the file shows that the transponder was received. It is not read; the rest of the scan is. Every other cable, terrestrial or
ATSC (a:) transponder is recognised and counted as skipped (skipped()).

What a receiver stores and what cables.xml / terrestrial.xml hold are the same enigma2 enums, with three differences
the reader smooths out: the terrestrial bandwidth is converted back from Hz to the enum (auto stays auto), a terrestrial
code rate enigma2 does not keep in terrestrial.xml (3/5, 4/5) becomes auto, as enigma2 reads it, and the inversion is
always auto (2): a receiver stores what its tuner found, which is no property of the network and would outvote the
"auto" of every open source.
"""
import json
import re
import sys
from collections import Counter

from .. import deliveries
from ..formats import lamedb5 as lamedb5_reader
from ..gate import real_tenths
from ..model import TERRESTRIAL, CableTransponder, Observation, Service, TerrestrialTransponder, Transponder, cable_fec, normalize_pls, signed_position

LAMEDB5 = re.compile(r"^t:[0-9a-f]{8}:[0-9a-f]{4}:[0-9a-f]{4},s:([-\d:]+)(?:,MIS/PLS:(-?\d+:\d+:\d+))?(?:,T2MI:(-?\d+:\d+))?\s*$", re.M)
LAMEDB4 = re.compile(r"^[0-9a-f]{8}:[0-9a-f]{4}:[0-9a-f]{4}\s*\n\s+s ([-\d:]+)\s*\n/", re.M)  # NOSONAR - polynomial at worst; one block of a file of a size limit


# The letter before the parameters of a transponder in lamedb, per delivery system; only "s" is read so far.
DELIVERY_OF = {d.letter: d.key for d in deliveries.DELIVERIES}
READ = {"s"}
ANY5 = re.compile(r"^t:[0-9a-f]{8}:[0-9a-f]{4}:[0-9a-f]{4},([a-z]):", re.M)
ANY4 = re.compile(r"^[0-9a-f]{8}:[0-9a-f]{4}:[0-9a-f]{4}\s*\n\s+([a-z]) ", re.M)  # NOSONAR - polynomial at worst; one block of a file of a size limit


def skipped(text, read=READ):
	"""Transponders of delivery systems that are not read, counted per delivery system: Counter. read: the letters
	that are read (s, plus c and/or t for a receiver upload with the opt-in; only for lamedb5)."""
	letters = [m.group(1) for m in ANY5.finditer(text) if m.group(1) not in read]
	letters += [m.group(1) for m in ANY4.finditer(text) if m.group(1) not in READ]
	return Counter(DELIVERY_OF.get(x, "unknown") for x in letters)


# --- cable and terrestrial of a receiver upload (only with the opt-in of its description) ---

LETTER = {d.key: d.letter for d in deliveries.NETWORKS if d.uploads}
NAME_KEY = {d.key: d.unit for d in deliveries.NETWORKS if d.uploads}  # the name of the network in the description, per delivery system
OTHER5 = re.compile(r"^t:([0-9a-f]{8}):([0-9a-f]{4}):([0-9a-f]{4}),([ct]):(-?\d+(?::-?\d+)*)\s*$", re.M)
NAME_MAX = 40
# Values of "tool" in the description of a scan whose lines only show that a transponder is there (Observation.presence).
# TVHeadend keeps the FEC, modulation, roll-off and pilot it was given, also after a successful scan: often the values of
# our own lists, which would come back as a measurement.
PRESENCE_TOOLS = frozenset({"tvheadend"})
TERRESTRIAL_FEC_AUTO, TERRESTRIAL_FEC_8_9 = 5, 7


def no_evidence(tsid, onid, services):
	"""Whether a cable or terrestrial line of a receiver shows nothing that was received there (see above)."""
	return not (tsid or onid or services)


def receiver_networks(meta):
	"""{delivery: (network key, name)} for the delivery systems the description of a receiver upload opts in to:
	"opt_in" lists it and its block has a valid ISO country code and a name (as scripts/checks/receiver_pr.py checks
	before merging; anything else here gives nothing, so no cable or terrestrial line is read without the opt-in)."""
	if not isinstance(meta, dict) or not isinstance(meta.get("opt_in"), list) or not meta["opt_in"]:
		return {}
	from .. import countries, networks
	out = {}
	for delivery, key in NAME_KEY.items():
		block = meta.get(delivery)
		if delivery not in meta["opt_in"] or not isinstance(block, dict):
			continue
		country, name = block.get("country"), block.get(key)
		if not (isinstance(country, str) and len(country) == 2 and country.isupper() and countries.alpha3(country)):
			continue
		if not (isinstance(name, str) and name.strip() and len(name) <= NAME_MAX):
			continue
		out[delivery] = (networks.network_key(country, name), name.strip())
	return out


def only_presence(meta):
	"""Whether the description of a receiver upload names a program of PRESENCE_TOOLS."""
	tool = meta.get("tool") if isinstance(meta, dict) else None
	return isinstance(tool, str) and tool in PRESENCE_TOOLS


def description(path):
	"""The description (.json next to the .lamedb5) of a receiver upload, or None."""
	if not path.endswith(".lamedb5"):
		return None
	try:
		with open(path[:-len(".lamedb5")] + ".json", encoding="utf-8") as file:  # NOSONAR - path from the caller (command line or workflow), not from external data
			return json.load(file)
	except (OSError, ValueError):
		return None


def other_transponder(letter, fields):
	"""A cable (c:) or terrestrial (t:) transponder of a lamedb5 as the transponder of cables.xml / terrestrial.xml
	(model.CableTransponder / TerrestrialTransponder), or None when it has no usable frequency."""
	values = lamedb5_reader.parse_frontend(f"{letter}:{fields}")[1]
	if values["frequency"] <= 0:
		return None
	if letter == "c":
		return CableTransponder(frequency=values["frequency"], symbol_rate=values["symbol_rate"],
			modulation=values["modulation"], fec_inner=cable_fec(values["fec_inner"]), inversion=2, system=values["system"])
	if letter != "t":
		raise deliveries.unknown(DELIVERY_OF.get(letter, letter))
	rates = [r if 0 <= r <= TERRESTRIAL_FEC_8_9 else TERRESTRIAL_FEC_AUTO for r in (values["code_rate_hp"], values["code_rate_lp"])]
	return TerrestrialTransponder(centre_frequency=values["frequency"],
		bandwidth=lamedb5_reader.HZ_BANDWIDTH.get(values["bandwidth"], lamedb5_reader.BANDWIDTH_AUTO),
		constellation=values["constellation"], code_rate_hp=rates[0], code_rate_lp=rates[1],
		guard_interval=values["guard_interval"], transmission_mode=values["transmission_mode"],
		hierarchy_information=values["hierarchy_information"], inversion=2, system=values["system"],
		plp_id=max(values["plp_id"], 0))


def unmeasured(tp):
	"""Whether a terrestrial line says DVB-T while everything else in it is "auto". Its tuner measured nothing: some drivers lock a
	DVB-T2 signal also when DVB-T is asked, and repeat what they were asked. So that DVB-T is no vote."""
	return tp.system == 0 and tp == TerrestrialTransponder(centre_frequency=tp.centre_frequency, bandwidth=tp.bandwidth,
		hierarchy_information=tp.hierarchy_information, inversion=tp.inversion, system=0, plp_id=tp.plp_id)


def transponder(fields):
	"""(position, model.Transponder) of the values of a satellite line (lamedb v4 order: frequency:symbol_rate:
	polarization:fec:orbital_position:inversion:flags[:system:modulation:rolloff:pilot[:is_id:pls_code:pls_mode
	[:t2mi_plp_id:t2mi_pid]]]), read as enigma2 reads them (dvbgen/formats/lamedb5.py parse_frontend: every value that is
	there counts, a missing one keeps enigma2's default), or (None, None) with fewer than 7 values."""
	if len(lamedb5_reader.sscanf(fields, "d" * 7)) < 7:
		return None, None
	v = lamedb5_reader.parse_frontend("s:" + fields)[1]
	values = dict(frequency=v["frequency"], symbol_rate=v["symbol_rate"], polarization=v["polarization"] & 3,
		fec_inner=v["fec_inner"], system=v["system"], modulation=v["modulation"])
	# is_id -1 (or 255) is "single stream"; the PLS is normalised as in every source (model.normalize_pls: root 1
	# and gold 0 are the default, a root code becomes its gold code; enigma2's reader already turned root into gold).
	if v["is_id"] not in (-1, 255):
		values.update(is_id=v["is_id"], pls_code=v["pls_code"], pls_mode=v["pls_mode"])
	if v["t2mi_plp_id"] >= 0 and v["t2mi_plp_id"] != 4096:
		values["t2mi_plp_id"] = v["t2mi_plp_id"]
		values["t2mi_pid"] = v["t2mi_pid"] if v["t2mi_pid"] != 4096 else None
	position = v["orbital_position"]
	return signed_position(position, values["frequency"]), normalize_pls(Transponder(**values))


def lamedb5_fields(m):
	"""The s: values of a lamedb5 line with its optional ,MIS/PLS: and ,T2MI: parts in the order of a lamedb v4 line."""
	fields = m.group(1)
	if m.group(3) and fields.count(":") >= 10:
		fields += ":" + (m.group(2) or "-1:0:1") + ":" + m.group(3)
	elif m.group(2) and fields.count(":") >= 10:
		fields += ":" + m.group(2)
	return fields


IDS5 = re.compile(r"^t:([0-9a-f]{8}):([0-9a-f]{4}):([0-9a-f]{4}),")


LCN = re.compile(r"^l:([0-9a-f]{4}):([0-9a-f]{8}):([0-9a-f]{4}):([0-9a-f]{4}):(\d{1,5})\s*$", re.M)


def lcns(text):
	"""{(sid, namespace, tsid, onid): number} from the l: lines of a receiver upload (numbers 1-65535; a service
	listed twice keeps its first number)."""
	out = {}
	for m in LCN.finditer(text):
		number = int(m.group(5))
		if 1 <= number <= 0xFFFF:
			out.setdefault(tuple(int(m.group(i), 16) for i in range(1, 5)), number)
	return out


def services_by_channel(text):
	"""{(namespace, tsid, onid): [Service]} from the s: lines of a lamedb5, as enigma2 reads them, with the channel
	number of its l: line; {} for other text."""
	try:
		reading = lamedb5_reader.read(text)
	except ValueError:
		return {}
	numbers = lcns(text)
	out = {}
	for (sid, namespace, tsid, onid, stype), data in sorted(reading.services.items()):
		if not data["name"]:
			continue
		out.setdefault((namespace, tsid, onid), []).append(Service(sid=sid, name=data["name"], provider=data["provider"],
			service_type=stype, lcn=numbers.get((sid, namespace, tsid, onid))))
	return out


def parse(text, source, receiver="", networks=None):
	"""Observations of a lamedb. networks: {delivery: (network key, name)} of receiver_networks(): the cable and
	terrestrial transponders that are read (lamedb5 only); without it only satellite."""
	out = []
	services = services_by_channel(text) if text.lstrip().startswith("eDVB services /5/") else {}
	matches = [(lamedb5_fields(m), IDS5.match(m.group(0))) for m in LAMEDB5.finditer(text)]
	matches += [(m.group(1), None) for m in LAMEDB4.finditer(text)]
	for fields, ids in matches:
		position, tp = transponder(fields)
		if tp is None:
			continue
		real = real_tenths(position, tp.frequency)  # for the name only: the position stays as stored (see above)
		o = Observation(source=source, position=position, satellite=f"{abs(real) / 10:.1f}{'W' if real < 0 else 'E'} ({receiver or source})", transponder=tp, index=len(out))
		if ids:
			o.namespace, o.tsid, o.onid = int(ids.group(1), 16), int(ids.group(2), 16), int(ids.group(3), 16)
			o.services = services.get((o.namespace, o.tsid, o.onid), [])
		out.append(o)
	if networks and text.lstrip().startswith("eDVB services /5/"):
		nothing = Counter()
		wanted = {LETTER[d]: (d, key, name) for d, (key, name) in networks.items() if d in LETTER}
		for m in OTHER5.finditer(text):
			if m.group(4) not in wanted:
				continue
			delivery, key, name = wanted[m.group(4)]
			tp = other_transponder(m.group(4), m.group(5))
			if tp is None:
				continue
			ids = tuple(int(m.group(i), 16) for i in (1, 2, 3))
			if no_evidence(ids[1], ids[2], services.get(ids)):
				nothing[delivery] += 1
				continue
			o = Observation(source=source, position=0, satellite=name, transponder=tp, index=len(out), delivery=delivery,
				network=key)
			o.namespace, o.tsid, o.onid = ids
			o.services = services.get(ids, [])
			if m.group(4) == "t" and unmeasured(tp):
				o.unstated = ("system", "plp_id")
			out.append(o)
		if nothing:
			counts = ", ".join(f"{n} {kind}" for kind, n in sorted(nothing.items()))
			print(f"{source}: {counts} transponders without TSID, ONID and services do not count", file=sys.stderr)
	return out


HEADER = re.compile(r"^eDVB services /(\d+)/", re.M)
KNOWN = {"4", "5"}


def check_format(text):
	"""Raises ValueError when the text is not a lamedb of a known version (/4/ or /5/)."""
	m = HEADER.search(text[:200])
	if not m:
		raise ValueError('not a lamedb file: the first line must be "eDVB services /5/" (or /4/)')
	if m.group(1) not in KNOWN:
		raise ValueError(f"lamedb version /{m.group(1)}/ is not supported (known: /4/ and /5/); update the generator")


def observations(path, name):
	with open(path, encoding="utf-8", errors="replace") as file:
		text = file.read()
	try:
		check_format(text)
	except ValueError as e:
		raise ValueError(f"{path}: {e}") from None
	meta = description(path) if "/" in name else None
	networks = receiver_networks(meta)
	other = skipped(text, READ | {LETTER[d] for d in networks})
	if other:
		counts = ", ".join(f"{n} {kind}" for kind, n in sorted(other.items()))
		why = ("only satellite, and cable or terrestrial of a receiver upload with the opt-in of its description, are read"
			if "/" in name else "only satellite is read from this source")
		print(f"{path}: skipped {counts} transponders ({why})", file=sys.stderr)
	found = parse(text, name, name, networks)
	if only_presence(meta):
		for o in found:
			o.presence = True
			# TVHeadend tunes a DVB-T2 multiplex without a PLP as well: 0 is then no PLP that was seen (networks.join_plp)
			if o.delivery == TERRESTRIAL and not o.transponder.plp_id:
				o.unstated = ("plp_id",)
	return found
