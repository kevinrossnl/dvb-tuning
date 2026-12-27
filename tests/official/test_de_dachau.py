"""Dachau CityCom (DE cable): the channel list with the scan values
(dvbgen/official/parsers/cables_de_dachau.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official.parsers import cables_de_dachau as dachau

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"de-dachau": "dachau-sample.txt"}


def test_dachau_every_frequency_with_the_scan_values_of_the_network():
	lines = dachau.parse(data("dachau-sample.txt", "r"), Counter())
	mhz = [l.frequency // 1000 for l in lines]
	assert mhz == sorted(set(mhz)) and {266, 274, 370, 442, 450, 562} <= set(mhz) and all(f % 8 == 2 for f in mhz)
	assert {(l.network, l.name, l.nid, l.values["symbol_rate"], l.values["modulation"]) for l in lines} == {
		("DE-dachaucitycom", "Dachau CityCom", 11111, 6900000, 5)}


def test_dachau_a_number_in_a_name_or_beside_the_raster_is_no_frequency():
	text, stats = data("dachau-sample.txt", "r"), Counter()
	before = dachau.parse(text, Counter())
	more = text + "\n          Radio 578          474      deu\n          Radio 2             500      deu\n"
	assert dachau.parse(more, stats) == before and sum(stats.values()) == 1


@pytest.mark.parametrize("old, new", [("6.900", ""), ("QAM 256", "QAM"), ("11111", ""), ("Senderübersicht", "Sender")])
def test_dachau_a_changed_document_is_refused(old, new):
	with pytest.raises(ValueError):
		dachau.parse(data("dachau-sample.txt", "r").replace(old, new), Counter())


def test_dachau_the_link_of_the_newest_edition():
	folder = "/fileadmin/Dachau_CityCom/DCC_Downloads/Senderlisten/"
	page = "".join(f'<a href="{folder}{n}.pdf">' for n in ("15_12_2026_SK_DCCVision_Senderliste", "Kabelfernsehen_TV-Radio-Senderliste_15122026_SK", "Kabel-HD_Liste"))
	assert dachau.FEED.file_url(page) == f"https://www.dachau-citycom.de{folder}Kabelfernsehen_TV-Radio-Senderliste_15122026_SK.pdf"
