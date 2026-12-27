#!/usr/bin/env python3
"""Check that enigma2 reads a satellites.xml, cables.xml or terrestrial.xml exactly as the generator meant it.

	checks/enigma2_parse.py FILE.XML [--model MODEL.XML]

Reads the file with enigma2's own rules (dvbgen/formats/enigma2.py, ports of eDVBDB::readSatellites, readCables and
readTerrestrials; the kind of file by its root element) and compares the result with what the generator's reader
(dvbgen/formats/satxml.py, dvbgen/formats/networkxml.py parse_layout) gets from it, or from --model when given. Exit code 0 when every
network and transponder arrives unchanged, 1 when anything is dropped, ignored or changed without a message.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen import deliveries  # noqa: E402
from dvbgen.formats import enigma2, networkxml, satxml  # noqa: E402


def check_networks(data, delivery, model_path=None):
	try:
		reading = enigma2.READERS[delivery](data)
	except ValueError as e:
		return [str(e)], None
	try:
		text = Path(model_path).read_text(encoding="utf-8") if model_path else data.decode("utf-8")
		model = networkxml.parse_layout(text, delivery)
	except (OSError, ValueError, KeyError, TypeError, UnicodeDecodeError) as e:
		return reading.problems + [f"the generator's reader can not read it either: {e}"], reading
	return reading.problems + enigma2.compare_networks(reading, model), reading


def check(path, model_path=None):
	data = Path(path).read_bytes()
	delivery = networkxml.delivery_of(data)
	if delivery in deliveries.NETWORK_KEYS:
		return check_networks(data, delivery, model_path)
	try:
		reading = enigma2.read(data)
	except ValueError as e:
		return [str(e)], None
	try:
		model = satxml.parse(Path(model_path).read_text(encoding="utf-8") if model_path else data.decode("utf-8"))
	except (OSError, ValueError, KeyError, UnicodeDecodeError) as e:
		return reading.problems + [f"the generator's reader can not read it either: {e}"], reading
	return reading.problems + enigma2.compare(reading, model), reading


def main(argv):
	if not argv or argv[0].startswith("-"):
		print(__doc__)
		return 2
	model = argv[argv.index("--model") + 1] if "--model" in argv else None
	problems, reading = check(argv[0], model)
	if problems:
		print(f"{argv[0]}: enigma2 would not read it as meant ({len(problems)} problems):")
		for p in problems[:50]:
			print(f"- {p}")
		if len(problems) > 50:
			print(f"- ... and {len(problems) - 50} more")
		return 1
	count = sum(len(v) for v in reading.transponders.values())
	if isinstance(reading, enigma2.NetworkReading):
		print(f"{argv[0]}: enigma2 reads {len(reading.networks)} networks and {count} transponders exactly as meant")
	else:
		print(f"{argv[0]}: enigma2 reads {len(reading.satellites)} satellites and {count} transponders exactly as meant")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
