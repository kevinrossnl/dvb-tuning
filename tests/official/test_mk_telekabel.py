"""Telekabel (MK cable): the frequencies per town
(dvbgen/official/parsers/cables_mk_telekabel.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official import registry as sources
from dvbgen.official.parsers import cables_mk_telekabel

from official_samples import by_network, folder_files

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"mk-telekabel": "telekabel"}


def test_telekabel_town_pages_and_premium_page():
	stats = Counter()
	lines = cables_mk_telekabel.parse(folder_files("telekabel"), stats)
	nets = {k: sorted(l.values["frequency"] // 1000 for l in v) for k, v in by_network(lines).items()}
	assert nets["MK-telekabelskopje"][:6] == [378, 386, 394, 418, 448, 498] and 786 in nets["MK-telekabelskopje"]
	assert 161 not in nets["MK-telekabelskopje"]  # the analogue channels are not read
	assert nets["MK-telekabelprilep"] == [306, 570] and nets["MK-telekabelnegotino"] == [642, 666]  # premium page only
	assert "MK-telekabelsvetinikole" in nets and "MK-telekabelvalandovo" in nets
	assert {(l.values["symbol_rate"], l.values["modulation"]) for l in lines} == {(6900000, 5)}
	assert cables_mk_telekabel.town_latin("Св.Николе") == "Sveti Nikole"


def test_telekabel_needs_the_premium_page_and_finds_the_town_pages():
	files = folder_files("telekabel")
	del files["premium-kanali.html"]
	with pytest.raises(ValueError):
		cables_mk_telekabel.parse(files, Counter())
	s = sources.BY_NAME["mk-telekabel"]
	html = '<a href="/frekvencii-bitola/">Битола</a><a href="/frekvencii-sveti-nikole/">x</a><a href="https://telekabel.com.mk/frekvencii-po-gradovi/">'
	assert s.file_entries(html) == [("frekvencii-bitola.html", "https://telekabel.com.mk/frekvencii-bitola/"),
		("frekvencii-sveti-nikole.html", "https://telekabel.com.mk/frekvencii-sveti-nikole/"),
		("premium-kanali.html", "https://telekabel.com.mk/premium-kanali/")]


def test_the_premium_line_of_telekabel_is_read_in_linear_time():
	"""[^–]*? also ran over line ends, so a page without the expected dash took quadratic time."""
	import time
	start = time.monotonic()
	assert cables_mk_telekabel.PREMIUM_LINE.findall("Скопје\n" * 40000) == []
	assert time.monotonic() - start < 5
	assert cables_mk_telekabel.PREMIUM_LINE.findall("Скопје – 602 000 Hz\n") == [("Скопје", "602")]
	assert cables_mk_telekabel.PREMIUM_LINE.findall(" Прилеп\xa0-\xa0610\xa0000 Hz") == [("Прилеп", "610")]  # no-break spaces
