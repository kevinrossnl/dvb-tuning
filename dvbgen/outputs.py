"""The output files of the generator, per delivery system: how to write and read them, how enigma2 reads them and
where enigma2 looks for them.

satellites.xml (list of Satellite), cables.xml and terrestrial.xml (list of Network, dvbgen/networks.py): a writer in
the layout of the oe-alliance/OpenPLi file, a reader, and the port of enigma2's reader (eDVBDB::readSatellites,
readCables, readTerrestrials, readATSC in dvbgen/formats/enigma2.py) for the check before publishing.
"""
from dataclasses import dataclass

from . import deliveries
from .formats import enigma2, networkxml, satxml
from .model import ATSC, CABLE, SATELLITE, TERRESTRIAL

# Where enigma2 reads each file (lib/dvb/db.cpp): /etc/enigma2 first, /etc/tuxbox when that file is not readable.
ENIGMA2_PATHS = {d.key: (f"/etc/enigma2/{d.filename}", f"/etc/tuxbox/{d.filename}") for d in deliveries.DELIVERIES}


@dataclass(frozen=True)
class Output:
	filename: str
	write: object  # list of networks (e.g. Satellite) -> text
	read: object  # path -> list of networks
	enigma2_read: object  # bytes -> enigma2.Reading (the port of enigma2's reader)


OUTPUTS = {
	SATELLITE: Output("satellites.xml", satxml.format, satxml.read, enigma2.read),
	CABLE: Output("cables.xml", networkxml.format_cables, lambda path: networkxml.read(path, CABLE), enigma2.read_cables),
	TERRESTRIAL: Output("terrestrial.xml", networkxml.format_terrestrial, lambda path: networkxml.read(path, TERRESTRIAL),
		enigma2.read_terrestrials),
	ATSC: Output("atsc.xml", networkxml.format_atsc, lambda path: networkxml.read(path, ATSC), enigma2.read_atsc),
}


def output_for(delivery):
	try:
		return OUTPUTS[delivery]
	except KeyError:
		raise deliveries.UnknownDelivery(f"no output file for delivery system {delivery!r} yet (supported: {', '.join(sorted(OUTPUTS))})") from None
