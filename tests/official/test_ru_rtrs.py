"""RTRS (Russia), terrestrial: the regional pages "Сеть эфирного телевещания" (one subdomain per region) as text.
Samples: extracts of the tables of the first real read (2026-12-22, only the
technical data of the tables) in tests/data/cables-terrestrial/rtrs/."""
import json
import os
from collections import Counter

from dvbgen.official import registry
from dvbgen.official.common import BANDWIDTH_8MHZ, SYSTEM_DVB_T2
from dvbgen.official.parsers import terrestrial_ru_rtrs as rtrs

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "cables-terrestrial", "rtrs")
OPERATORS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "curated", "terrestrial", "operators.json")


def page(name):
	with open(os.path.join(DATA, name + ".txt"), encoding="utf-8") as f:
		return f.read()


def url(region):
	return f"https://{region}.rtrs.ru/tv/efirnoe-televeshchanie/"


def pages():
	"""moscow and mosoblast have the same page (the branch serves both), as in the real read."""
	out = {url(n): page(n) for n in ("moscow", "saratov", "novgorod", "chita", "ufa", "samara")}
	out[url("mosoblast")] = page("moscow").replace("Ваш регион Москва?", "Ваш регион Московская область?")
	return out


def test_channel_and_frequency_cells():
	assert rtrs.uhf_mhz(21) == 474 and rtrs.uhf_mhz(59) == 778 and rtrs.uhf_mhz(69) == 858
	assert rtrs.uhf_mhz(20) is None and rtrs.uhf_mhz(70) is None
	assert rtrs.cell_frequency("59 (778)") == (59, 778)
	assert rtrs.cell_frequency("36 / 594") == (36, 594)  # Saratov
	assert rtrs.cell_frequency("43 (650 МГц)") == (43, 650)  # Novgorod
	assert rtrs.cell_frequency(" 33 ") == (33, None)
	assert rtrs.cell_frequency("") == (None, None) and rtrs.cell_frequency("—") == (None, None)


def test_moscow_one_network_per_site_rtrs_1_and_2_only():
	stats = Counter()
	lines = rtrs.parse({url("moscow"): page("moscow")}, stats)
	assert len(lines) == 56 and len({l.network for l in lines}) == 28 and {l.area for l in lines} == {"Москва"}
	assert all(l.values["system"] == SYSTEM_DVB_T2 and l.values["bandwidth"] == BANDWIDTH_8MHZ for l in lines)
	assert all(474 <= l.values["centre_frequency"] // 1000000 <= 858 for l in lines)
	assert stats["rows left out: not an RTRS multiplex (РТРС-1, РТРС-2)"] == 1  # "Дополнительный пакет телеканалов"
	shishkino = sorted(l.values["centre_frequency"] // 1000000 for l in lines if l.name == "Волоколамск (Шишкино)")
	assert shishkino == [754, 778], shishkino


def test_all_samples_merged_pages_cells_and_other_stations():
	stats = Counter()
	lines = rtrs.parse(pages(), stats)
	assert len(lines) == 62 and len({l.network for l in lines}) == 32
	# the region as the page names it ("Ваш регион ...?"); moscow and mosoblast have the same page: one, both names
	assert {l.area for l in lines} == {"Москва / Московская область", "Саратовская область", "Новгородская область", "Республика Башкортостан",
		"Забайкальский край"}
	assert stats["pages with the same tables as another page (one kept)"] == 1
	assert stats["rows left out: not an RTRS multiplex (РТРС-1, РТРС-2)"] == 3  # Moscow 1, Samara 2 (regional TV)
	assert stats["rows: the MHz of the cell differs from the channel (the MHz of the cell is used)"] == 1  # Ufa
	assert stats["rows: the MHz of the cell is no channel (the channel of the cell is used)"] == 1  # Chita "30 (456)": 546
	assert stats["rows left out: no frequency in UHF"] == 0
	assert sorted(l.values["centre_frequency"] // 1000000 for l in lines if l.area == "Саратовская область") == [594, 626]
	assert [l.values["centre_frequency"] // 1000000 for l in lines if l.area == "Республика Башкортостан"] == [506]


def test_the_key_of_a_site_holds_its_region():
	"""The same village name is in many regions (Михайловка in 20 of the first read): the key holds the region."""
	values = {"centre_frequency": 778000000, "bandwidth": BANDWIDTH_8MHZ}
	a = rtrs.site_line("Михайловка", values, "Volgograd Oblast")
	b = rtrs.site_line("Михайловка", values, "Primorsky Krai")
	assert a.network != b.network and a.name == b.name == "Михайловка"
	assert a.network == "RU-mikhaylovkavolgogradoblast"


def test_a_page_without_the_table_is_an_error():
	try:
		rtrs.parse({url("moscow"): "Страница не найдена"}, Counter())
	except ValueError as e:
		assert "no table" in str(e)
	else:
		raise AssertionError("no error")
	assert rtrs.parse({"https://x.rtrs.ru/a/": "Страница не найдена", url("moscow"): page("moscow")}, Counter())


def test_region_named_on_the_page():
	assert rtrs.region_named("x\nВаш регион Республика Мордовия?\nДА") == "Республика Мордовия"
	assert rtrs.region_named("no region") is None


def test_region_of_a_page():
	assert rtrs.region_of(url("moscow")) == "Moscow"
	assert rtrs.region_of("https://krasnodar.rtrs.ru/prof/live-broadcasting/efirnoe-televeshchanie/") == "Krasnodar Krai"
	assert rtrs.region_of("https://unknown-x.rtrs.ru/tv/") == "unknown-x"


def test_crimea_and_sevastopol_as_the_source_publishes_them():
	"""The RTRS sites crimea and sevastopol are read and listed as the source
	publishes them (its regions and names), with a neutral note: the territory is disputed."""
	assert rtrs.REGIONS["crimea"] == "Republic of Crimea" and rtrs.REGIONS["sevastopol"] == "Sevastopol"
	assert rtrs.DISPUTED == {"crimea", "sevastopol"}
	with open(OPERATORS, encoding="utf-8") as f:
		page_ = json.load(f)["countries"]["RU"][0]["pages"][0]
	assert "listed as published by the source; territory disputed" in page_["note"]


def test_feed_is_delivered_by_the_maintainers_never_complete():
	f = rtrs.FEED
	assert f.name == "ru-rtrs" and f.country == "RU" and f.maintainers and not f.complete
	assert f in registry.MAINTAINERS and f not in registry.WORKFLOW
	assert "РТРС" in f.terms and "RTRS" in f.attribution
