#!/usr/bin/env python3
"""Check the services output before it is published (results workflow):

	checks/services.py SERVICES_DIR

For every folder SERVICES_DIR/<satellites|cables|terrestrial>/<group>/ (files next to the folders, such as a README.md, are skipped): services.json has the format of schemas/services.schema.json (the checks that
matter here, without a schema library), every namespace is one enigma2 can compute for that transponder
(dvbgen/namespace.py), and lamedb5 read the way enigma2 reads it (dvbgen/formats/lamedb5.py, a port of eDVBDB's lamedb5 reader)
gives exactly the transponders and services of services.json, channels.dvbv5 is there and channels.conf is a channel
list VDR reads (dvbgen/formats/vdr.py validate). Exit code 0 when all is well (also when the folder does
not exist: no services in this run), 1 otherwise; the problems are printed, at most 20 per group.
"""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

from dvbgen.formats import lamedb5, vdr  # noqa: E402
from dvbgen import deliveries, namespace, services  # noqa: E402
from dvbgen.model import DELIVERY_SYSTEMS, FOLDERS, POLARIZATIONS, Transponder  # noqa: E402

DELIVERY_OF_FOLDER = {folder: delivery for delivery, folder in FOLDERS.items()}

GROUP = {"satellite": re.compile(r"^\d{1,3}\.\d[EW]$"), "cable": re.compile(r"^[A-Z]{2}-[A-Za-z0-9._-]+$"),
	"terrestrial": re.compile(r"^[A-Z]{2}-[A-Za-z0-9._-]+$")}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _int(v, low, high):
	return isinstance(v, int) and not isinstance(v, bool) and low <= v <= high


def validate(data, delivery, folder):
	"""The structure of a services.json; folder: the name of the folder it is in. -> list of problems."""
	p = []
	group = str(data.get("group"))
	if data.get("delivery") != delivery or services.folder_name(delivery, group) != folder:
		p.append(f"delivery/group {data.get('delivery')!r}/{data.get('group')!r} do not match the folder {FOLDERS.get(delivery, delivery)}/{folder}")
	if delivery not in DELIVERY_SYSTEMS or not GROUP[delivery].match(group):
		p.append(f"group {group} is not valid")
	if not isinstance(data.get("generated"), str) or not DATE.match(data["generated"]):
		p.append("generated must be a date YYYY-MM-DD")
	if not isinstance(data.get("summary"), dict):
		p.append("summary is missing")
	tps = data.get("transponders")
	if not isinstance(tps, list) or not tps:
		return p + ["transponders must be a non-empty list"]
	for n, tp in enumerate(tps, 1):
		where = f"transponder {n}"
		if not isinstance(tp.get("namespace"), str) or not re.match(r"^[0-9a-f]{8}$", tp["namespace"]):
			p.append(f"{where}: namespace must be 8 lower-case hex digits")
			continue
		if not (_int(tp.get("tsid"), 0, 0xFFFF) and _int(tp.get("onid"), 0, 0xFFFF)):
			p.append(f"{where}: tsid and onid must be 0..65535")
			continue
		if delivery == "satellite":
			if not (_int(tp.get("position"), -1802, 3600) and _int(tp.get("frequency"), 1, 100000000)
					and tp.get("polarization") in POLARIZATIONS and _int(tp.get("symbol_rate"), 1, 1000000000)):
				p.append(f"{where}: position, frequency, polarization or symbol_rate missing or invalid")
				continue
			t = Transponder(frequency=tp["frequency"], polarization=POLARIZATIONS[tp["polarization"]], symbol_rate=tp["symbol_rate"])
			ns = int(tp["namespace"], 16)
			allowed = {namespace.satellite(tp["position"], t.frequency, t.polarization, tp["onid"], tp["tsid"]),
				namespace.satellite_hash(tp["position"], t.frequency, t.polarization)}
			if ns not in allowed:
				p.append(f"{where}: namespace {tp['namespace']} is not what enigma2 computes for it ({', '.join(sorted(map(namespace.text, allowed)))})")
		elif delivery == "cable" and int(tp["namespace"], 16) >> 16 != 0xFFFF:
			p.append(f"{where}: a cable namespace starts with ffff")
		elif delivery == "terrestrial" and int(tp["namespace"], 16) >> 16 != 0xEEEE:
			p.append(f"{where}: a terrestrial namespace starts with eeee")
		elif delivery not in ("cable", "terrestrial"):
			raise deliveries.unknown(delivery)
		svc = tp.get("services")
		if not isinstance(svc, list) or not svc:
			p.append(f"{where}: services must be a non-empty list")
			continue
		for m, s in enumerate(svc, 1):
			sw = f"{where}, service {m}"
			if not (_int(s.get("sid"), 1, 0xFFFF) and _int(s.get("type"), 0, 0xFF)):
				p.append(f"{sw}: sid or type invalid")
			for key in ("name", "provider"):
				if not isinstance(s.get(key), str) or s[key] != services.clean(s[key], provider=key == "provider"):
					p.append(f"{sw}: {key} {s.get(key)!r} is not stored as written (quote, comma, control character or too long)")
			if "lcn" in s and not _int(s["lcn"], 0, 0xFFFF):
				p.append(f"{sw}: lcn invalid")
			for key in ("first_seen", "last_seen"):
				if not isinstance(s.get(key), str) or not DATE.match(s[key]):
					p.append(f"{sw}: {key} must be a date")
			if not isinstance(s.get("confirmations"), dict):
				p.append(f"{sw}: confirmations missing")
	return p


def check_group(path, delivery, folder):
	problems = []
	try:
		with open(os.path.join(path, "services.json"), encoding="utf-8") as f:
			data = services.loads(f.read())
	except (OSError, ValueError) as e:
		return [f"services.json: {e}"]
	problems += validate(data, delivery, folder)
	if problems:
		return problems
	try:
		with open(os.path.join(path, "lamedb5"), encoding="utf-8") as f:
			reading = lamedb5.read(f.read())
	except (OSError, ValueError) as e:
		return [f"lamedb5: {e}"]
	problems += [f"lamedb5: {x}" for x in lamedb5.compare(reading, data)]
	if not os.path.isfile(os.path.join(path, "channels.dvbv5")):
		problems.append("channels.dvbv5 is missing")
	try:
		with open(os.path.join(path, "channels.conf"), encoding="utf-8") as f:
			text = f.read()
	except OSError:
		return problems + ["channels.conf is missing"]
	letter = deliveries.get(delivery).letter.upper()
	problems += [p for p in vdr.validate(text, letter, "channels.conf") if not p.endswith(": no channel")]
	return problems


def main(argv):
	if len(argv) != 1:
		print(__doc__)
		return 2
	root = argv[0]
	if not os.path.isdir(root):
		print(f"{root}: no services in this run")
		return 0
	bad, groups = 0, 0
	# Only folders are groups: a README.md next to them (or a delivery folder with only a README) is skipped.
	# The folders are plural (services/satellites/, cables/, terrestrial/), "delivery" in services.json is singular.
	for name in sorted(os.listdir(root)):
		if not os.path.isdir(os.path.join(root, name)):
			continue
		delivery = DELIVERY_OF_FOLDER.get(name, name)
		for group in sorted(os.listdir(os.path.join(root, name))):
			if not os.path.isdir(os.path.join(root, name, group)):
				continue
			groups += 1
			problems = check_group(os.path.join(root, name, group), delivery, group)
			if name not in DELIVERY_OF_FOLDER:
				problems.insert(0, f"folder {name}/ is not one of {', '.join(f + '/' for f in DELIVERY_OF_FOLDER)}")
			if problems:
				bad += 1
				print(f"{name}/{group}: {len(problems)} problems")
				for x in problems[:20]:
					print(f"  {x}")
	print(f"{groups} service groups checked, {bad} with problems")
	return 1 if bad else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
