"""The DVB namespace of a transponder, exactly as enigma2 computes it when it scans.

A service reference (1:0:19:SID:TSID:ONID:NAMESPACE:0:0:0) and a lamedb t:/s: line only point at a service when the
namespace is the one enigma2 stored. Port of:

  - eDVBFrontendParameters::getHash (lib/dvb/frontend.cpp): the hash of the tuned transponder
  - eDVBScan::isValidONIDTSID and eDVBScan::buildNamespace (lib/dvb/scan.cpp): which part of the hash is kept

as found in (identical in both apart from the name of the config call):
  - OpenATV enigma2, branch master, commit fc4d2a45f113176644c1d444c03a610a9f7cf259 (2026-12-13)
  - OpenPLi enigma2, branch develop, commit 144715639b83c258b35b0f1ec0c52c819f9d95bd (2025-11-04)

Licence: enigma2 is distributed under the GNU General Public License version 2 (GPL-2.0; the LICENSE file of both
repositories); this port is derived from it and follows those terms.

The C++ (scan.cpp, OpenATV; OpenPLi uses eConfigManager::getConfigBoolValue):

	int eDVBScan::isValidONIDTSID(int orbital_position, eOriginalNetworkID onid, eTransportStreamID tsid)
	{
		if(onid.get() == 0 || (onid.get() == 1 && tsid < 2) || onid.get() >= 0xFF00)
			return 0;
		return 1;
	}
	eDVBNamespace eDVBScan::buildNamespace(eOriginalNetworkID onid, eTransportStreamID tsid, unsigned long hash)
	{
		int orb_pos = (hash >> 16) & 0xFFFF;
		if (orb_pos == 0xFFFF) // cable
		{	if (eSimpleConfig::getBool("config.usage.subnetwork_cable", true)) hash &= ~0xFFFF; }
		else if (orb_pos == 0xEEEE) // terrestrial
		{	if (eSimpleConfig::getBool("config.usage.subnetwork_terrestrial", true)) hash &= ~0xFFFF; }
		else if (eSimpleConfig::getBool("config.usage.subnetwork", true)
			&& isValidONIDTSID(orb_pos, onid, tsid)) // on valid ONIDs, ignore frequency ("sub network") part
			hash &= ~0xFFFF;
		return eDVBNamespace(hash);
	}

and getHash (frontend.cpp):

	feSatellite:   hash = (sat.orbital_position << 16);
	               hash |= ((sat.frequency/1000)&0xFFFF)|((sat.polarisation&1) << 15);
	feCable:       hash = 0xFFFF0000; hash |= (cable.frequency/1000)&0xFFFF;
	feTerrestrial: hash = 0xEEEE0000; hash |= (terrestrial.frequency/1000000)&0xFFFF;

So: satellite = orbital position (0..3599, west as 3600 - x) in the upper 16 bits; the lower 16 bits (frequency in
MHz, bit 15 = polarization V/R) stay only when the ONID is 0, 0xFF00 or higher, or 1 with a TSID below 2. Cable is
0xFFFF0000 and terrestrial 0xEEEE0000, each with the frequency in MHz in the lower bits only when the receiver turned
the "subnetwork" setting off. The three settings (config.usage.subnetwork, _cable, _terrestrial) are on by default;
this module assumes the default (subnetwork=False reproduces a receiver that turned them off).

Collisions (OpenATV only, eDVBScan::channelDone in scan.cpp of the same commit; not in OpenPLi): when the database
already holds a satellite channel with the stripped namespace and the same TSID and ONID, and that channel is another
transponder (eDVBFrontendParameters::calculateDifference(..., exact=false) >= 2000: another position, polarization,
MIS/PLS or T2MI, or frequency plus symbol rate differing by 2000 or more), the new one keeps the full hash, frequency
included, "to keep services unique". Which of the two keeps the short namespace therefore depends on what the
receiver scanned first. assign() repeats this for a list of transponders in a fixed order, as if they were scanned one
after the other into the database (see docs/data/services.md).

The orbital position is the position of the satellite entry the receiver tuned with (satellites.xml, so including the
band step this generator uses for C and Ka band), as stored in the lamedb s: line.

Frequency units as in lamedb and satellites.xml: satellite and cable in kHz, terrestrial in Hz.
"""
from .deliveries import unknown
from .model import ATSC, CABLE, SATELLITE, TERRESTRIAL

COLLISION_DIFFERENCE = 2000  # scan.cpp: "Use the same threshold as sameChannel() (2000 for DVB-S)"

CABLE_NAMESPACE = 0xFFFF0000
TERRESTRIAL_NAMESPACE = 0xEEEE0000


def is_valid_onid_tsid(onid, tsid):
	"""eDVBScan::isValidONIDTSID (the orbital position is not used)."""
	if onid == 0 or (onid == 1 and tsid < 2) or onid >= 0xFF00:
		return False
	return True


def enigma2_position(position):
	"""Orbital position as enigma2 keeps it: tenths of a degree, west as 3600 - x (lib/dvb/db.cpp)."""
	return position + 3600 if position < 0 else position


def satellite_hash(position, frequency, polarization):
	"""getHash for feSatellite. position: tenths of a degree (west negative or as 3600 - x), frequency in kHz,
	polarization 0..3 (H, V, L, R)."""
	return ((enigma2_position(position) << 16) | ((frequency // 1000) & 0xFFFF) | ((polarization & 1) << 15)) & 0xFFFFFFFF


def cable_hash(frequency):
	"""getHash for feCable; frequency in kHz."""
	return CABLE_NAMESPACE | ((frequency // 1000) & 0xFFFF)


def terrestrial_hash(frequency):
	"""getHash for feTerrestrial; frequency in Hz."""
	return TERRESTRIAL_NAMESPACE | ((frequency // 1000000) & 0xFFFF)


def build(onid, tsid, hash_value, subnetwork=True):
	"""eDVBScan::buildNamespace with the three subnetwork settings at the value of `subnetwork` (default on)."""
	orb_pos = (hash_value >> 16) & 0xFFFF
	if orb_pos in (0xFFFF, 0xEEEE):
		if subnetwork:
			hash_value &= ~0xFFFF
	elif subnetwork and is_valid_onid_tsid(onid, tsid):
		hash_value &= ~0xFFFF
	return hash_value & 0xFFFFFFFF


def satellite(position, frequency, polarization, onid, tsid, subnetwork=True):
	return build(onid, tsid, satellite_hash(position, frequency, polarization), subnetwork)


def cable(frequency, onid=None, tsid=None, subnetwork=True):
	return build(onid or 0, tsid or 0, cable_hash(frequency), subnetwork)


def terrestrial(frequency, onid=None, tsid=None, subnetwork=True):
	return build(onid or 0, tsid or 0, terrestrial_hash(frequency), subnetwork)


def atsc_hash(frequency, system=0):
	"""getHash for feATSC; frequency in Hz: ATSC (system 0) as terrestrial, DVB-C Annex B (1) as cable."""
	return {0: TERRESTRIAL_NAMESPACE, 1: CABLE_NAMESPACE}[system] | ((frequency // 1000000) & 0xFFFF)


def atsc(frequency, onid=None, tsid=None, subnetwork=True, system=0):
	return build(onid or 0, tsid or 0, atsc_hash(frequency, system), subnetwork)


def of(delivery, onid, tsid, *, position=None, frequency, polarization=None, subnetwork=True, system=0):
	"""The namespace for a transponder of any delivery system (see the frequency units above)."""
	if delivery == SATELLITE:
		return satellite(position, frequency, polarization, onid, tsid, subnetwork)
	if delivery == CABLE:
		return cable(frequency, onid, tsid, subnetwork)
	if delivery == TERRESTRIAL:
		return terrestrial(frequency, onid, tsid, subnetwork)
	if delivery == ATSC:
		return atsc(frequency, onid, tsid, subnetwork, system)
	raise unknown(delivery)


def text(namespace):
	"""As in lamedb and service references: 8 lower-case hex digits."""
	return f"{namespace:08x}"


def _sat_values(position, tp):
	"""The values calculateDifference compares, with enigma2's defaults (dvbgen.formats.enigma2.expected)."""
	from .formats.enigma2 import expected
	v = expected(tp)
	v["orbital_position"] = enigma2_position(position)
	return v


def satellite_difference(position_a, a, position_b, b):
	"""eDVBFrontendParameters::calculateDifference(other, diff, exact=false) for two satellite transponders
	(model.Transponder with its position): -> diff."""
	x, y = _sat_values(position_a, a), _sat_values(position_b, b)
	if x["orbital_position"] != y["orbital_position"]:
		return 1 << 29
	if x["polarization"] != y["polarization"]:
		return 1 << 28
	for key in ("is_id", "pls_mode", "pls_code", "t2mi_plp_id", "t2mi_pid"):
		if x[key] != y[key]:
			return 1 << 27
	return abs(x["frequency"] - y["frequency"]) + abs(x["symbol_rate"] - y["symbol_rate"])


def assign(transponders, subnetwork=True):
	"""Namespaces for satellite transponders scanned one after the other, with OpenATV's collision rule.
	transponders: list of (position, model.Transponder, onid, tsid) in scan order. -> list of (namespace, state) in the
	same order; state is "default" (the rule of build()), "collision" (full hash, because an earlier transponder already
	has the short namespace with the same TSID and ONID) or "same" (enigma2 takes it for the same channel as an earlier
	one: difference below COLLISION_DIFFERENCE, one entry in lamedb)."""
	out, seen = [], {}
	for position, tp, onid, tsid in transponders:
		ns = satellite(position, tp.frequency, tp.polarization, onid, tsid, subnetwork)
		earlier = seen.get((ns, tsid, onid))
		if earlier is None:
			seen[(ns, tsid, onid)] = (position, tp)
			out.append((ns, "default"))
		elif satellite_difference(position, tp, *earlier) >= COLLISION_DIFFERENCE:
			out.append((satellite_hash(position, tp.frequency, tp.polarization), "collision"))
		else:
			out.append((ns, "same"))
	return out
