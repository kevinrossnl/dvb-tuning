#!/usr/bin/env python3
"""Put the dvbv5 files of the dvb-tuning project into TVHeadend as muxes, through TVHeadend's HTTP API.

TVHeadend can read the dvbv5 files of formats/dvbv5/ as "pre-defined muxes" itself (setting "DVB scan files path"),
but its reader skips every transponder whose MODULATION it does not know, without a message outside the trace log,
and it does not know the libdvbv5 names APSK/16, APSK/32 and APSK/64 (it knows 16APSK, 32APSK, 64APSK). With those
files all APSK transponders are missing. This helper reads the files itself and creates the muxes through the API
(api/mpegts/network/mux_create), with the names TVHeadend uses, so every transponder of the list arrives.

Standalone: Python 3 standard library only. It downloads the chosen files of the results branch (or reads a local
copy, or a dvbv5 file given by path), checks them against formats/dvbv5/SHA256SUMS, converts every [CHANNEL] block
and stops before any change when one block cannot be converted. Then, per file, it finds or creates a network (DVB-S,
DVB-C or DVB-T, named after the file unless --network is given; for DVB-S with the orbital position from the end of
the file name), creates the muxes the network does not have yet and corrects the tuning values of muxes it already
has (a mux of the network matches a transponder of the file with the same polarisation and stream ID / PLP within a
small frequency distance). An existing network of another kind is refused. It never deletes or disables a mux: muxes
of the network that the file does not have (for example found through the NIT) are only counted.

Usage:
	channel_lists_update_tvheadend.py list [PATTERN]
	channel_lists_update_tvheadend.py [options] install NAME|FILE...

	--tvh URL          TVHeadend's web address (default http://localhost:9981)
	--user NAME        a TVHeadend user with admin rights (none: no login); the password comes from the
	                   environment variable TVH_PASSWORD or from --password-file, never from the command line
	--password-file F  a file whose first line is the password
	--network NAME     the network name (one file only; default the file name, e.g. Astra-1N-1P-19.2E)
	--scan             queue the muxes of the network for a scan afterwards (new muxes are scanned anyway)
	-u URL             the results branch (default https://raw.githubusercontent.com/kevinrossnl/dvb-tuning/results)
	-s DIR             a local copy of the results branch, or an unpacked dvbv5.tar.gz (the folder dvbv5/)
	-n                 dry run: read, check and say what would change; TVHeadend is only read
	-q                 quiet: only the summary

A NAME is a list name (dvb-s/Astra-1N-1P-19.2E) or a part that only one name contains (19.2E). A FILE is a path to a
dvbv5 file (no checksum check then). Exit code 0: done, unchanged or dry run; 1: refused or failed; 2: wrong usage.
"""
import argparse
import hashlib
import http.client
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_URL = "https://raw.githubusercontent.com/kevinrossnl/dvb-tuning/results"
DEFAULT_TVH = "http://localhost:9981"
SUMS = "formats/dvbv5/SHA256SUMS"
TIMEOUT = 60


class Refused(Exception):
	"""Something that stops the run before (or instead of) a change."""


def read_file(path):
	"""The bytes of a local file."""
	try:
		with open(path, "rb") as handle:  # NOSONAR - file named on the command line by the user
			return handle.read()
	except OSError as error:
		raise Refused("can not read %s: %s" % (path, error.strerror or error))


def text_of(data, name):
	try:
		return data.decode("utf-8")
	except UnicodeDecodeError:
		raise Refused("%s: not UTF-8 text" % name)


# --- reading dvbv5 files -------------------------------------------------------------------------------------------

def parse_dvbv5(text):
	"""The [CHANNEL] blocks of a dvbv5 file as a list of dicts (KEY -> VALUE, both stripped), and the first comment."""
	blocks, cur, title = [], None, ""
	for number, raw in enumerate(text.splitlines(), 1):
		line = raw.strip()
		if not line:
			continue
		if line.startswith("#"):
			if not title and not blocks:
				title = line.lstrip("#").strip()
			continue
		if line.startswith("[") and line.endswith("]"):
			cur = {"_line": number}
			blocks.append(cur)
			continue
		if "=" not in line or cur is None:
			raise Refused("line %d: not KEY = VALUE inside a [CHANNEL] block: %r" % (number, raw))
		key, value = (part.strip() for part in line.split("=", 1))
		cur[key.upper()] = value
	return blocks, title


# --- converting to TVHeadend's mux fields --------------------------------------------------------------------------

S_MODULATION = {"QPSK": "QPSK", "PSK/8": "PSK/8", "8PSK": "PSK/8", "APSK/16": "16APSK", "16APSK": "16APSK",
	"APSK/32": "32APSK", "32APSK": "32APSK", "APSK/64": "64APSK", "64APSK": "64APSK", "QAM/16": "QAM/16", "AUTO": "AUTO"}
S_FEC = {"AUTO", "NONE", "1/2", "2/3", "3/4", "3/5", "4/5", "5/6", "7/8", "8/9", "9/10", "1/3", "1/4", "4/15", "5/9", "7/9",
	"7/15", "8/15", "9/20", "11/15", "11/20", "11/45", "13/18", "13/45", "14/45", "23/36", "25/36", "26/45", "28/45",
	"32/45", "77/90"}
S_ROLLOFF = {"AUTO": "AUTO", "5": "05", "05": "05", "10": "10", "15": "15", "20": "20", "25": "25", "35": "35"}
PILOT = {"AUTO": "AUTO", "ON": "ON", "OFF": "OFF"}
POLARISATION = {"H": "H", "V": "V", "L": "L", "R": "R"}
PLS_MODE = {"0": "ROOT", "1": "GOLD", "2": "COMBO", "ROOT": "ROOT", "GOLD": "GOLD", "COMBO": "COMBO"}
C_SYSTEM = {"DVBC/ANNEX_A": "DVB-C", "DVBC": "DVB-C", "DVBC/ANNEX_C": "DVB-C/ANNEX-C"}
C_MODULATION = {"QAM/AUTO", "QAM/16", "QAM/32", "QAM/64", "QAM/128", "QAM/256"}
C_FEC = {"AUTO", "NONE", "1/2", "2/3", "3/4", "4/5", "5/6", "8/9", "9/10"}
T_SYSTEM = {"DVBT": "DVB-T", "DVBT2": "DVB-T2"}
T_MODULATION = {"QAM/AUTO", "QPSK", "QAM/16", "QAM/64", "QAM/256"}
T_MODE = {"AUTO": "AUTO", "1K": "1k", "2K": "2k", "8K": "8k", "16K": "16k", "32K": "32k"}
T_GUARD = {"AUTO", "1/32", "1/16", "1/8", "1/4", "1/128", "19/128", "19/256"}
T_HIERARCHY = {"AUTO", "NONE", "1", "2", "4"}
T_FEC = {"AUTO", "1/2", "2/3", "3/4", "3/5", "4/5", "5/6", "7/8"}
T_BANDWIDTH = {1712000: "1.712MHz", 5000000: "5MHz", 6000000: "6MHz", 7000000: "7MHz", 8000000: "8MHz", 10000000: "10MHz"}

KIND = {"DVBS": "dvbs", "DVBS2": "dvbs", "DVBC/ANNEX_A": "dvbc", "DVBC/ANNEX_C": "dvbc", "DVBC": "dvbc", "DVBT": "dvbt",
	"DVBT2": "dvbt"}
KIND_NAME = {"dvbs": "DVB-S", "dvbc": "DVB-C", "dvbt": "DVB-T"}
NETWORK_CLASS = {"dvbs": "dvb_network_dvbs", "dvbc": "dvb_network_dvbc", "dvbt": "dvb_network_dvbt"}


def _int(block, key, default=None):
	value = block.get(key)
	if value is None or value == "":
		if default is None:
			raise Refused("line %d: %s missing" % (block["_line"], key))
		return default
	try:
		return int(value)
	except ValueError:
		raise Refused("line %d: %s = %r is not a number" % (block["_line"], key, value))


def _pick(block, key, table, default, notes, fallback=None):
	"""The TVHeadend name of block[key] (table: a dict old -> new or a set of names that stay). A value TVHeadend has no
	name for: fallback (with a note) when given, else refused."""
	value = block.get(key, default).upper()
	if isinstance(table, dict):
		if value in table:
			return table[value]
	elif value in table:
		return value
	if fallback is not None:
		notes.append("line %d: %s = %s unknown to TVHeadend, %s used" % (block["_line"], key, value, fallback))
		return fallback
	raise Refused("line %d: %s = %s has no TVHeadend equivalent" % (block["_line"], key, value))


def mux_conf(block, notes=None):
	"""(kind, conf): the network kind (dvbs, dvbc, dvbt) and the fields of api/mpegts/network/mux_create for one
	[CHANNEL] block. Units as in the file: DVB-S kHz, DVB-C and DVB-T Hz (TVHeadend uses the same)."""
	notes = [] if notes is None else notes
	system = block.get("DELIVERY_SYSTEM", "").upper()
	kind = KIND.get(system)
	if kind is None:
		raise Refused("line %d: DELIVERY_SYSTEM = %r not supported" % (block["_line"], block.get("DELIVERY_SYSTEM")))
	if kind == "dvbs":
		s2 = system == "DVBS2"
		pol = block.get("POLARIZATION", "").upper()[:1]
		if pol not in POLARISATION:
			raise Refused("line %d: POLARIZATION = %r" % (block["_line"], block.get("POLARIZATION")))
		conf = {"delsys": "DVB-S2" if s2 else "DVB-S", "frequency": _int(block, "FREQUENCY"),
			"polarisation": POLARISATION[pol], "symbolrate": _int(block, "SYMBOL_RATE"),
			"modulation": _pick(block, "MODULATION", S_MODULATION, "AUTO" if s2 else "QPSK", notes),
			"fec": _pick(block, "INNER_FEC", S_FEC, "AUTO", notes, "AUTO"),
			"rolloff": _pick(block, "ROLLOFF", S_ROLLOFF, "AUTO" if s2 else "35", notes, "AUTO"),
			"pilot": _pick(block, "PILOT", PILOT, "AUTO", notes, "AUTO"),
			"stream_id": _int(block, "STREAM_ID", -1), "pls_mode": "ROOT", "pls_code": 1}
		if "PLS_CODE" in block:
			conf["pls_code"] = _int(block, "PLS_CODE")
			conf["pls_mode"] = _pick(block, "PLS_MODE", PLS_MODE, "1", notes)
		elif "PLS_MODE" in block:
			conf["pls_mode"] = _pick(block, "PLS_MODE", PLS_MODE, "0", notes)
		if not s2 and conf["modulation"] not in ("QPSK", "AUTO"):
			raise Refused("line %d: DVB-S with MODULATION %s" % (block["_line"], block.get("MODULATION")))
		if not 1000000 <= conf["frequency"] <= 40000000:
			raise Refused("line %d: FREQUENCY %d is not in kHz" % (block["_line"], conf["frequency"]))
		return kind, conf
	if kind == "dvbc":
		conf = {"delsys": C_SYSTEM[system], "frequency": _int(block, "FREQUENCY"),
			"symbolrate": _int(block, "SYMBOL_RATE", 6900000),
			"constellation": _pick(block, "MODULATION", C_MODULATION, "QAM/AUTO", notes),
			"fec": _pick(block, "INNER_FEC", C_FEC, "AUTO", notes, "AUTO")}
		if not 40000000 <= conf["frequency"] <= 1100000000:
			raise Refused("line %d: FREQUENCY %d is not in Hz" % (block["_line"], conf["frequency"]))
		return kind, conf
	bandwidth = block.get("BANDWIDTH_HZ")
	if bandwidth is None or bandwidth.upper() == "AUTO":
		bw = "AUTO"
	elif _int(block, "BANDWIDTH_HZ") in T_BANDWIDTH:
		bw = T_BANDWIDTH[int(bandwidth)]
	else:
		raise Refused("line %d: BANDWIDTH_HZ = %s" % (block["_line"], bandwidth))
	conf = {"delsys": T_SYSTEM[system], "frequency": _int(block, "FREQUENCY"), "bandwidth": bw,
		"constellation": _pick(block, "MODULATION", T_MODULATION, "QAM/AUTO", notes),
		"transmission_mode": _pick(block, "TRANSMISSION_MODE", T_MODE, "AUTO", notes, "AUTO"),
		"guard_interval": _pick(block, "GUARD_INTERVAL", T_GUARD, "AUTO", notes, "AUTO"),
		"hierarchy": _pick(block, "HIERARCHY", T_HIERARCHY, "AUTO", notes, "AUTO"),
		"fec_hi": _pick(block, "CODE_RATE_HP", T_FEC, "AUTO", notes, "AUTO"),
		"fec_lo": _pick(block, "CODE_RATE_LP", T_FEC, "AUTO", notes, "AUTO"),
		"plp_id": _int(block, "STREAM_ID", -1)}
	if not 40000000 <= conf["frequency"] <= 1100000000:
		raise Refused("line %d: FREQUENCY %d is not in Hz" % (block["_line"], conf["frequency"]))
	return kind, conf


def convert(text):
	"""(kind, [conf, ...], notes, title) of a whole dvbv5 file; refused when a block cannot be converted, when the
	file mixes network kinds or has no block."""
	blocks, title = parse_dvbv5(text)
	if not blocks:
		raise Refused("no [CHANNEL] block")
	notes, confs, kinds = [], [], set()
	for block in blocks:
		kind, conf = mux_conf(block, notes)
		kinds.add(kind)
		confs.append(conf)
	if len(kinds) > 1:
		raise Refused("one file with several delivery kinds: %s" % ", ".join(sorted(kinds)))
	return kinds.pop(), confs, notes, title


POSITION = re.compile(r"-(\d{1,3}(?:\.\d)?)([EW])$")


def orbital_position(name):
	"""'19.2E' from 'Astra-1N-1P-19.2E' (the position at the end of a dvb-s file name), None without one."""
	match = POSITION.search(os.path.basename(name))
	return "%s%s" % (match.group(1) if "." in match.group(1) else match.group(1) + ".0", match.group(2)) if match else None


# --- matching against what TVHeadend has ---------------------------------------------------------------------------

def tolerance(kind, conf):
	"""How far (in the file's unit) a mux of TVHeadend may be from the transponder and still be the same: for DVB-S
	half the symbol rate, at most 1 MHz and at least 100 kHz (narrow carriers can be 1 MHz apart); 100 kHz otherwise."""
	if kind == "dvbs":
		return max(100, min(1000, conf["symbolrate"] // 2000))
	return 100000


def _key(kind, conf):
	if kind == "dvbs":
		return (conf.get("polarisation"), int(conf.get("stream_id", -1)))
	return (None, int(conf.get("plp_id", -1)))  # no polarisation on cable and terrestrial: the same shape as above


def plan(kind, confs, existing):
	"""(create, update, unchanged, extra): the confs TVHeadend lacks, (uuid, changed fields, conf) of the muxes whose
	tuning values differ, the number that are the same and the number of muxes of the network the file does not have.
	A mux matches a transponder with the same key within tolerance(); each mux matches once. Muxes that are the same
	are taken first, so two transponders on one frequency (another symbol rate, FEC or PLS) are not swapped at every
	run; the others go to the nearest mux, and of equally near ones to the one with the fewest other values."""
	def changed(mux, conf):
		return {k: v for k, v in conf.items() if k in mux and str(mux[k]) != str(v)}

	free = list(existing)
	left, create, update = [], [], []
	for conf in confs:
		equal = next((mux for mux in free if _key(kind, mux) == _key(kind, conf) and "frequency" in mux
			and not changed(mux, conf)), None)
		if equal is None:
			left.append(conf)
		else:
			free.remove(equal)
	for conf in left:
		near = [(abs(int(mux.get("frequency", 0)) - conf["frequency"]), len(changed(mux, conf)), n)
			for n, mux in enumerate(free) if _key(kind, mux) == _key(kind, conf)]
		near = [entry for entry in near if entry[0] <= tolerance(kind, conf)]
		if not near:
			create.append(conf)
			continue
		mux = free.pop(min(near)[2])
		update.append((mux["uuid"], changed(mux, conf), conf))
	same = len(confs) - len(left)
	return create, update, same, len(free)


# --- TVHeadend's API ------------------------------------------------------------------------------------------------

class Tvheadend:
	def __init__(self, url, user=None, password=None, dry_run=False):
		self.base = url.rstrip("/") + "/api/"
		self.dry_run = dry_run
		handlers = []
		if user:
			manager = urllib.request.HTTPPasswordMgrWithDefaultRealm()
			manager.add_password(None, url, user, password or "")
			handlers += [urllib.request.HTTPDigestAuthHandler(manager), urllib.request.HTTPBasicAuthHandler(manager)]
		self.opener = urllib.request.build_opener(*handlers)

	def call(self, path, write=False, **params):
		if write and self.dry_run:
			return {}
		data = urllib.parse.urlencode({k: json.dumps(v) if isinstance(v, (dict, list, bool)) else v
			for k, v in params.items()}).encode()
		try:
			body = self.opener.open(self.base + path, data, timeout=TIMEOUT).read()
		except urllib.error.HTTPError as error:
			raise Refused("TVHeadend %s: HTTP %d%s" % (path, error.code,
				" (user, password or admin rights?)" if error.code in (401, 403) else ""))
		except (OSError, http.client.HTTPException, ValueError) as error:  # ValueError: no http:// in the address
			raise Refused("TVHeadend not reachable (%s): %s" % (self.base, getattr(error, "reason", error)))
		try:
			return json.loads(body) if body.strip() else {}
		except ValueError:
			raise Refused("TVHeadend %s: no JSON answer" % path)

	def network(self, name):
		for net in self.call("mpegts/network/grid", start=0, limit=999999).get("entries", []):
			if net.get("networkname") == name:
				return net
		return None

	def network_class(self, uuid):
		"""The kind of a network (NETWORK_CLASS); the grid does not give it. None when TVHeadend does not say."""
		entries = self.call("idnode/load", uuid=uuid).get("entries") or [{}]
		return entries[0].get("class")

	def create_network(self, kind, name, position):
		conf = {"networkname": name, "autodiscovery": 0, "skipinitscan": False, "idlescan": False}
		if kind == "dvbs":
			conf["orbital_pos"] = position
		if self.dry_run:
			return None
		uuid = self.call("mpegts/network/create", write=True, **{"class": NETWORK_CLASS[kind], "conf": conf}).get("uuid")
		if not uuid:
			raise Refused("TVHeadend made no network %r" % name)
		return uuid

	def muxes(self, network_uuid, network_name):
		# hidemode none: also the muxes of a disabled network, else every one would be made again
		entries = self.call("mpegts/mux/grid", start=0, limit=999999, hidemode="none").get("entries", [])
		return [m for m in entries if m.get("network_uuid") == network_uuid
			or (m.get("network_uuid") is None and m.get("network") == network_name)]

	def create_mux(self, network_uuid, conf):
		return self.call("mpegts/network/mux_create", write=True, uuid=network_uuid, conf=conf)

	def update_mux(self, uuid, changed):
		node = dict(changed)
		node["uuid"] = uuid
		return self.call("idnode/save", write=True, node=node)

	def scan(self, network_uuid):
		return self.call("mpegts/network/scan", write=True, uuid=network_uuid)


# --- the files of the results branch --------------------------------------------------------------------------------

def fetch(url, binary=False):
	if not url.startswith("https://"):
		raise Refused("only https:// for the results branch: %s" % url)
	try:
		data = urllib.request.urlopen(url, timeout=TIMEOUT).read()
	except (OSError, http.client.HTTPException) as error:
		raise Refused("download failed: %s (%s)" % (url, getattr(error, "reason", error)))
	return data if binary else text_of(data, url)


class Source:
	"""The dvbv5 files of the results branch: online (-u) or a local copy (-s: a results branch folder or an unpacked
	dvbv5.tar.gz)."""

	def __init__(self, url=DEFAULT_URL, directory=None):
		self.url, self.directory = url.rstrip("/"), directory
		self.root = None
		if directory:
			for candidate in (os.path.join(directory, "formats", "dvbv5"), os.path.join(directory, "dvbv5"), directory):
				if os.path.isdir(os.path.join(candidate, "dvb-s")) or os.path.isfile(os.path.join(candidate, "SHA256SUMS")):
					self.root = candidate
					break
			if self.root is None:
				raise Refused("no dvbv5 files in %s" % directory)

	def sums(self):
		"""{name: sha256} of the lists (dvb-s/..., dvb-c/..., dvb-t/...); a local folder without SHA256SUMS: its files,
		with no checksum."""
		if self.root and not os.path.isfile(os.path.join(self.root, "SHA256SUMS")):
			found = {}
			for sub in ("dvb-s", "dvb-c", "dvb-t"):
				folder = os.path.join(self.root, sub)
				if os.path.isdir(folder):
					found.update({sub + "/" + f: None for f in sorted(os.listdir(folder))})
			return found
		text = text_of(self._read("SHA256SUMS"), "SHA256SUMS")
		out = {}
		for line in text.splitlines():
			parts = line.split(None, 1)
			if len(parts) == 2 and parts[1].strip().lstrip("*").split("/")[0] in ("dvb-s", "dvb-c", "dvb-t"):
				out[parts[1].strip().lstrip("*")] = parts[0].lower()
		return out

	def _read(self, name):
		if self.root:
			return read_file(os.path.join(self.root, *name.split("/")))
		return fetch(self.url + "/formats/dvbv5/" + urllib.parse.quote(name), binary=True)

	def get(self, name, sha256):
		data = self._read(name)
		if sha256 and hashlib.sha256(data).hexdigest() != sha256:
			raise Refused("%s: checksum does not match SHA256SUMS" % name)
		return text_of(data, name)


def resolve(names, available):
	"""The full list names for the given names or unique parts of names."""
	out = []
	for name in names:
		if name in available:
			out.append(name)
			continue
		hits = [n for n in available if name in n]
		if len(hits) != 1:
			raise Refused("%r matches %s" % (name, "no list" if not hits else "%d lists: %s" % (len(hits),
				", ".join(hits[:8]) + (" ..." if len(hits) > 8 else ""))))
		out.append(hits[0])
	return out


# --- install --------------------------------------------------------------------------------------------------------

def install_one(tvh, name, text, network_name=None, scan=False, say=print):
	"""Put one dvbv5 file into TVHeadend; returns a dict with the counts."""
	kind, confs, notes, _title = convert(text)
	base = os.path.basename(name)
	position = orbital_position(base) if kind == "dvbs" else None
	if kind == "dvbs" and position is None:
		raise Refused("%s: no orbital position at the end of the file name" % name)
	network_name = network_name or base
	net = tvh.network(network_name)
	if net is not None:
		have = tvh.network_class(net["uuid"])
		if have and have != NETWORK_CLASS[kind]:
			raise Refused("network %r is not a %s network but %s" % (network_name, KIND_NAME[kind], have))
	if net is not None and net.get("orbital_pos") and position and _norm_pos(net["orbital_pos"]) != _norm_pos(position):
		raise Refused("network %r is for %s, the file for %s" % (network_name, net["orbital_pos"], position))
	new_network = net is None
	uuid = net["uuid"] if net else tvh.create_network(kind, network_name, position)
	existing = tvh.muxes(uuid, network_name) if net else []
	create, update, same, extra = plan(kind, confs, existing)
	for note in notes:
		say("  note: " + note)
	for conf in create:
		tvh.create_mux(uuid, conf) if uuid else None
	for mux_uuid, changed, _conf in update:
		say("  update %s: %s" % (describe(kind, _conf), ", ".join("%s=%s" % kv for kv in sorted(changed.items()))))
		tvh.update_mux(mux_uuid, changed)
	if scan and uuid:
		tvh.scan(uuid)
	apsk = sum(1 for c in create if c.get("modulation", "").endswith("APSK"))
	return {"name": name, "network": network_name, "new_network": new_network, "transponders": len(confs),
		"created": len(create), "created_apsk": apsk, "updated": len(update), "unchanged": same, "extra": extra}


def _norm_pos(text):
	match = re.match(r"^\s*(\d+(?:\.\d+)?)\s*([EW])\s*$", str(text).upper())
	return (round(float(match.group(1)), 1), match.group(2)) if match else str(text)


def describe(kind, conf):
	if kind == "dvbs":
		return "%d %s %d" % (conf["frequency"] // 1000, conf["polarisation"], conf["symbolrate"] // 1000)
	return "%.3f MHz" % (conf["frequency"] / 1e6)


def read_password(args):
	if args.password_file:
		return text_of(read_file(args.password_file), args.password_file).split("\n")[0].rstrip("\r")
	return os.environ.get("TVH_PASSWORD", "")


def main(argv=None):
	parser = argparse.ArgumentParser(description="Put the dvbv5 files of dvb-tuning into TVHeadend as muxes (API).")
	parser.add_argument("--tvh", default=os.environ.get("TVH_URL", DEFAULT_TVH))
	parser.add_argument("--user", default=os.environ.get("TVH_USER"))
	parser.add_argument("--password-file")
	parser.add_argument("--network")
	parser.add_argument("--scan", action="store_true")
	parser.add_argument("-u", dest="url", default=DEFAULT_URL)
	parser.add_argument("-s", dest="directory")
	parser.add_argument("-n", dest="dry_run", action="store_true")
	parser.add_argument("-q", dest="quiet", action="store_true")
	parser.add_argument("command", choices=("list", "install"))
	parser.add_argument("names", nargs="*")
	args = parser.parse_args(argv)
	say = (lambda *_: None) if args.quiet else print
	try:
		if args.command == "list":
			names = sorted(Source(args.url, args.directory).sums())
			for name in names:
				if not args.names or any(p in name for p in args.names):
					print(name)
			return 0
		if not args.names:
			parser.error("install needs at least one NAME or FILE")
		if args.network and len(args.names) > 1:
			parser.error("--network with one file only")
		files = []
		online = [n for n in args.names if not os.path.isfile(n)]
		if online:
			source = Source(args.url, args.directory)
			sums = source.sums()
			files += [(name, source.get(name, sums[name])) for name in resolve(online, sums)]
		for name in args.names:
			if os.path.isfile(name):
				files.append((name, text_of(read_file(name), name)))
		for name, text in files:
			convert(text)  # every file is checked before the first change
		tvh = Tvheadend(args.tvh, args.user, read_password(args) if args.user else None, args.dry_run)
		for name, text in files:
			say("%s:" % name)
			result = install_one(tvh, name, text, args.network, args.scan, say)
			print("%s%s: network %r%s, %d transponders: %d new (%d APSK), %d corrected, %d unchanged, %d other muxes "
				"kept" % ("dry run: " if args.dry_run else "", name, result["network"],
				" (new)" if result["new_network"] else "", result["transponders"], result["created"],
				result["created_apsk"], result["updated"], result["unchanged"], result["extra"]))
		return 0
	except Refused as error:
		print("refused: %s" % error, file=sys.stderr)
		return 1


if __name__ == "__main__":
	sys.exit(main())
