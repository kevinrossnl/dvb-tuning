"""The kinds of lists (delivery systems) in one place: satellite, cable, terrestrial, atsc. Every other module reads the names,
files and folders of a kind from here, so a new kind is one entry in DELIVERIES plus its own code (the transponder
class, the matching rules, the reader and writer of its file).

No default for an unknown kind: get(), by_folder(), by_file() and pick() raise UnknownDelivery (a ValueError), and code
that handles one kind after the other ends in `raise unknown(delivery)`, never in an else branch that takes every other
kind for terrestrial (tests/generator/test_deliveries.py).

On the command line, for the shell scripts and the workflows:

	python3 -m dvbgen.deliveries folders [--networks]     satellites, cables, terrestrial, atsc: one per line
	python3 -m dvbgen.deliveries table                    one line per network kind, the fields split by a tab: key,
	                                                      folder, element, title, source type, dtv-scan-tables source
	                                                      type and folder, units, the text of its file in the report

--networks: only the kinds with networks (cable providers, terrestrial regions) instead of orbital positions.
Standard library only and no import of the rest of the package: model.py imports this module.
"""
import sys
from dataclasses import dataclass


class UnknownDelivery(ValueError):
	"""A kind of list this project does not have."""


@dataclass(frozen=True)
class Delivery:
	key: str  # the value in the data files, singular: "delivery": "cable"
	folder: str  # file and folder names, plural as enigma2's files: curated/cables/, cables-changes.json
	title: str  # headings of the report and the site
	unit: str  # what its lines are grouped by
	units: str
	root: str  # the root element of its enigma2 file
	element: str  # the element of one satellite, provider or region
	frequency_field: str  # the attribute with the frequency
	frequency_unit: int  # that attribute in Hz: 1000 for kHz, 1 for Hz
	letter: str  # before the parameters of a transponder in lamedb
	dvbv5_folder: str  # in dtv-scan-tables and in the exports made in its layout
	default_flags: int = None  # networks: the scan flags most networks of the oe-alliance file have
	source_type: str = None  # networks: --source TYPE:... of `dvbgen networks` for an enigma2 file
	dtv_source_type: str = None  # networks: the same for the folder of dtv-scan-tables
	report_file: str = None  # networks: the text of its file in the run report
	parts: bool = True  # published in parts too (index.json, dvbgen/parts.py); False: only the full list
	uploads: bool = True  # receivers may upload its transponders and services (with the opt-in for networks)

	@property
	def filename(self):
		"""The file enigma2 reads: satellites.xml, cables.xml, terrestrial.xml."""
		return self.folder + ".xml"

	@property
	def networks(self):
		"""True for providers and regions (model.Network), False for orbital positions (model.Satellite)."""
		return self.key != "satellite"


DELIVERIES = (
	Delivery("satellite", "satellites", "Satellite", "position", "positions", "satellites", "sat", "frequency", 1000,
		"s", "dvb-s"),
	Delivery("cable", "cables", "Cable", "provider", "providers", "cables", "cable", "frequency", 1000, "c", "dvb-c",
		default_flags=9, source_type="cablesxml", dtv_source_type="dtv-c",
		report_file="cable providers (DVB-C start frequencies) for enigma2"),
	Delivery("terrestrial", "terrestrial", "Terrestrial", "region", "regions", "locations", "terrestrial",
		"centre_frequency", 1, "t", "dvb-t", default_flags=5, source_type="terrestrialxml", dtv_source_type="dtv-t",
		report_file="terrestrial regions (DVB-T/T2 start frequencies) for enigma2"),
	# No parts: the whole list is small (lists of channels, about 150 KB). No uploads: no receiver sends ATSC yet.
	Delivery("atsc", "atsc", "ATSC", "list", "lists", "locations", "atsc", "frequency_hz", 1, "a", "atsc",
		default_flags=1, source_type="atscxml", dtv_source_type="dtv-a",
		report_file="ATSC (8VSB) and QAM-B cable channels for enigma2", parts=False, uploads=False),
)
NETWORKS = tuple(d for d in DELIVERIES if d.networks)
KEYS = tuple(d.key for d in DELIVERIES)
NETWORK_KEYS = tuple(d.key for d in NETWORKS)
FOLDERS = tuple(d.folder for d in DELIVERIES)
NETWORK_FOLDERS = tuple(d.folder for d in NETWORKS)
FILES = tuple(d.filename for d in DELIVERIES)
_BY_KEY = {d.key: d for d in DELIVERIES}
_BY_FOLDER = {d.folder: d for d in DELIVERIES}
_BY_FILE = {d.filename: d for d in DELIVERIES}


def unknown(value):
	"""The error for a kind that is not handled (raise unknown(delivery))."""
	return UnknownDelivery(f"unknown delivery system {value!r} (known: {', '.join(KEYS)})")


def _find(table, value):
	try:
		return table[value]
	except (KeyError, TypeError):
		raise unknown(value) from None


def get(key):
	"""The Delivery of "satellite", "cable" or "terrestrial"."""
	return _find(_BY_KEY, key)


def by_folder(folder):
	"""The Delivery of "satellites", "cables" or "terrestrial" (a folder, or the start of a file name)."""
	return _find(_BY_FOLDER, folder)


def by_file(filename):
	"""The Delivery of "satellites.xml", "cables.xml" or "terrestrial.xml"."""
	return _find(_BY_FILE, filename)


def pick(delivery, table):
	"""table[delivery]: a choice per kind that has no answer for another kind (instead of `a if cable else b`)."""
	return _find(table, delivery)


def values(name, networks=False):
	"""{key: value of the field} of every kind (networks: only of the network kinds)."""
	return {d.key: getattr(d, name) for d in (NETWORKS if networks else DELIVERIES)}


def main(argv):
	if argv[:1] == ["folders"] and set(argv[1:]) <= {"--networks"}:
		print("\n".join(NETWORK_FOLDERS if "--networks" in argv else FOLDERS))
		return 0
	if argv == ["table"]:
		for d in NETWORKS:
			print("\t".join((d.key, d.folder, d.element, d.title, d.source_type, d.dtv_source_type, d.dvbv5_folder, d.units,
				d.report_file)))
		return 0
	print(__doc__, file=sys.stderr)
	return 2


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
