"""ONT (TN): the text file the maintainers make of the search page (dvbgen/official/parsers/terrestrial_tn_ont.py). The rows are made up in the form of the page."""
import pytest

from dvbgen.official import channelplan
from dvbgen.official.common import Stats
from dvbgen.official.parsers import terrestrial_tn_ont as ont

MISSING = ("Kebili", "Medenine", "Tataouine", "Tozeur")
NAMES = {"Beja": "Béja", "Kef": "LE KEF", "Manouba": "La Manouba", "Ariana": "L'ARIANA", "Gabes": "Gabès", "Tunis": "TUNIS"}
HEAD = "Gouvernerat\tDélégation\tChaîne\tStation\tFréquence/canal"


def text(areas=None, head=HEAD, extra=(), places=10):
	"""places rows per governorate, all on channel 35."""
	areas = [a for a in ont.AREAS if a not in MISSING] if areas is None else areas
	rows = [f"{NAMES.get(a, a)}\tPlace {i}\tBouquet numerique (TNT)\tSITE\t35" for a in areas for i in range(places)]
	return "\n".join([head, *rows, *extra]) + "\n"


def test_one_region_per_governorate_with_the_channels_of_its_stations():
	stats = Stats()
	lines = ont.parse(text(extra=["Tunis\tX\tBouquet numerique (TNT)\tBOUKORNINE\t45", "Béja\tY\tBouquet numerique (TNT)\tSIDI-SALEM\t37/28"]).encode(), stats)
	got = {n: [x.values["centre_frequency"] // 1000000 for x in lines if x.network == n] for n in ("TN-tunis", "TN-beja")}
	assert got == {"TN-tunis": [586, 666], "TN-beja": [530, 586, 602]} and all("system" not in x.values for x in lines)
	assert len({x.network for x in lines}) == 20 and list(stats.items()) == [("governorates that are not in the list: Kebili, Medenine, Tataouine, Tozeur", 4)]
	assert channelplan.problems(lines, "TN") == []


@pytest.mark.parametrize("cell", ["98.2", "7", "", "35 projet", "35-36-37", "61", "586"])
def test_a_cell_that_is_no_channel_is_refused(cell):
	with pytest.raises(ValueError):
		ont.parse(text(extra=[f"Tunis\tX\tBouquet numerique (TNT)\tSITE\t{cell}"]), Stats())


@pytest.mark.parametrize("bad", [text(ont.AREAS[:12], places=20), text(places=5), text(head="Emetteur\tPuissance"), text(extra=["Tunis\tX\tRadio Nationale\tSITE\t45"]),
	text(extra=["Paris\tX\tBouquet numerique (TNT)\tSITE\t45"]), text(extra=["Tunis\t45"]), "", "<html>403</html>"],
	ids=["too few governorates", "too few rows", "another heading", "a radio programme", "another place", "a short row", "empty", "a page"])
def test_another_file_is_refused(bad):
	with pytest.raises(ValueError):
		ont.parse(bad, Stats())


def test_the_feed_is_of_the_maintainers():
	assert ont.FEED.maintainers and ont.FEED.feed == "terrestrial/tn-ont.json" and len(ont.AREAS) == 24
