"""Sources: enigma2 cables.xml and terrestrial.xml (oe-alliance-tuxbox-common, OpenPLi/tuxbox-xml), read as enigma2
reads them (dvbgen/formats/enigma2.py read_cables / read_terrestrials): a network listed twice under one name gives the
transponders enigma2 keeps (the later list), once. Every transponder is an Observation with delivery cable or terrestrial,
network "<ISO country>-<compact name>" (dvbgen/networks.py, from countrycode and name), satellite = the name of the
network in the file and flags = its scan flags. A cable fec_inner of 9 (FEC_AUTO of the Linux DVB API in these lists)
or 15 (none) is read as auto (model.cable_fec).

oe-alliance's "All regions, <country>" (AU, DK, ES, GB, IE, NZ; Brazil: "Brazil, All Regions. ISDB-T Frequencies"; France: "France TNT"; Italy: "Italia") lists
every channel of a country, no transmitter: it is the scan list of that country (one region "<Country>: all possible
channels", with the lists of dtv-scan-tables), so it is no confirmation that a channel is in use (dvbgen/networks.py
is_scan_list).
"""
from dataclasses import replace

from ..formats import networkxml
from ..model import ATSC, CABLE, TERRESTRIAL, Observation, cable_fec


ALL_REGIONS = "allregions"  # the key of "All regions, <country>" without the country (networks.network_key)
ALL_REGIONS_KEYS = {"BR-allregionsfrequencies", "FR-tnt", "IT-italia"}  # the same list under another name


def network_of(net, delivery):
	"""(network key, name) of a network of the file: its own, or the scan list of the country for "All regions,
	<country>"."""
	from .. import countries, networks
	country = networks.country_of(net.key)
	every_channel = net.key == f"{country}-{ALL_REGIONS}" or net.key in ALL_REGIONS_KEYS
	if delivery == TERRESTRIAL and country != countries.NO_COUNTRY and every_channel:
		name = networks.scan_list_name(country)
		return networks.network_key(country, name), name
	return net.key, net.name


def _observations(path, name, delivery):
	from ..networks import is_scan_list
	out = []
	for net in networkxml.read(path, delivery):
		key, title = network_of(net, delivery)
		for tp in net.transponders:
			if delivery == CABLE:
				tp = replace(tp, fec_inner=cable_fec(tp.fec_inner, tuxbox_list=True))
			out.append(Observation(source=name, position=0, satellite=title, transponder=tp, index=len(out),
				delivery=delivery, network=key, flags=net.flags, scan_list=is_scan_list(key)))
	return out


def cables(path, name):
	return _observations(path, name, CABLE)


def terrestrial(path, name):
	return _observations(path, name, TERRESTRIAL)


def atsc(path, name):
	return _observations(path, name, ATSC)
