"""UKE (PL): the TV licences in force
(dvbgen/official/parsers/terrestrial_pl_uke.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official import network_feed as feed, registry as sources

from official_samples import by_network, data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"pl-uke": "uke-sample.csv"}


def test_uke_one_network_per_town_from_the_licences_in_force():
	"""UKE (PL): pozwolenia_ntc_r_<date>.csv (Windows-1250). One network per town (the stations of Wrocław are one
	network, as the regions of the open lists), the system of the licence, auto for "DVB-T/T2" and for a town and
	frequency with a DVB-T and a DVB-T2 licence, 7 MHz in band III. Left out and counted: experimental licences (also
	5G Broadcast), a revocation and a licence for 5G Broadcast (made up). A row with an extra cell after the address
	(made up: the polarisation where the system should be) still gives its system."""
	from dvbgen.official.parsers import terrestrial_pl_uke as pl_uke
	stats = Counter()
	lines = feed.unique(pl_uke.parse(data("uke-sample.csv"), stats))
	nets = by_network(lines)
	assert set(nets) == {"PL-wroclaw", "PL-ornontowice", "PL-jeleniagora", "PL-krakow"}
	values = lambda key: sorted((l.frequency, l.values.get("system"), l.values["bandwidth"]) for l in nets[key])
	assert values("PL-wroclaw") == [(184500, None, 1), (482000, 1, 0), (506000, 1, 0), (522000, 0, 0), (674000, 1, 0),
		(682000, 1, 0)]
	assert values("PL-ornontowice") == [(682000, None, 0)]
	assert values("PL-krakow") == [(650000, 1, 0)]
	assert {l.name for l in nets["PL-jeleniagora"]} == {"Jelenia Góra"}
	assert {l.area for l in lines if l.network == "PL-wroclaw"} == {"Dolnośląskie"}
	assert {l.area for l in nets["PL-krakow"]} == {"Małopolskie"}
	assert stats["rows left out: experimental licence"] == 2
	assert stats["rows left out: no licence in force (revocation or other status)"] == 1
	assert stats["rows left out: 5G Broadcast"] == 1
	assert stats["rows with the system in another column or none"] == 1
	# the same file in UTF-8 gives the same lines
	utf8 = data("uke-sample.csv").decode("cp1250").encode("utf-8")
	assert feed.unique(pl_uke.parse(utf8, Counter())) == lines
	with pytest.raises(ValueError):
		pl_uke.parse("Lp.;Status;Nazwa stacji\r\n1;Pozwolenie;X\r\n".encode("cp1250"), Counter())


@pytest.mark.parametrize("station,town", [("WROCŁAW / Sky Tower", "Wrocław"), ("Wrocław Ślęża", "Wrocław"),
	("Jelenia Góra Śnieżne Kotły", "Jelenia Góra"), ("Koszalin Góra Chełmska", "Koszalin"), ("Kielce  EC", "Kielce"),
	("RTCN Zielona Góra/Jemiołów", "Zielona Góra"), ("Busko Zdrój", "Busko Zdrój"), ("Nowy Sącz Chruślice", "Nowy Sącz"),
	("ŚWIDNICA", "Świdnica"), ("Czeremcha-Wieś", "Czeremcha-Wieś"), ("Gorzów Wielkopolski ul. Podmie", "Gorzów Wielkopolski")])
def test_uke_the_town_of_a_station(station, town):
	from dvbgen.official.parsers import terrestrial_pl_uke as pl_uke
	assert pl_uke.town(station) == town


def test_uke_the_link_of_the_licences_in_force_is_taken_from_the_page():
	"""The page links the history (h) and the licences in force (r), with the date of the edition in the name: r is read."""
	from dvbgen.official.parsers import terrestrial_pl_uke as pl_uke
	page = ('<a href="/download/gfx/bip/pl/defaultaktualnosci/140/5/124/pozwolenia_ntc_h_2026-12-13.csv">h</a>'
		'<a href="/download/gfx/bip/pl/defaultaktualnosci/140/5/124/pozwolenia_ntc_r_2026-12-13.csv">r</a>')
	url = pl_uke.FEED.file_url(page)
	assert url == "https://bip.uke.gov.pl/download/gfx/bip/pl/defaultaktualnosci/140/5/124/pozwolenia_ntc_r_2026-12-13.csv"
	assert pl_uke.edition(url) == "2026-12-13"
	assert not pl_uke.FEED.maintainers and pl_uke.FEED.complete and pl_uke.FEED.name == "pl-uke"
	assert "UKE" in pl_uke.FEED.attribution and "processed" in pl_uke.FEED.attribution
	assert pl_uke.FEED in sources.WORKFLOW
