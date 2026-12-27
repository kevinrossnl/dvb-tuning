"""A damaged page with a very long run of blanks costs the parsers no time: their regular expressions read it once, not once per
blank. The same values as before come out of the usual lines."""
import re
import time

import pytest

from dvbgen.official.parsers import _jorf as jorf
from dvbgen.official.parsers import cables_at_magenta as magenta
from dvbgen.official.parsers import cables_fi_mpy as mpy
from dvbgen.official.parsers import cables_li_dorfnetz as dorfnetz
from dvbgen.official.parsers import cables_mk_telekabel as telekabel
from dvbgen.official.parsers import cables_nl_ziggo as ziggo
from dvbgen.official.parsers import terrestrial_ee_levira as levira
from dvbgen.official.parsers import terrestrial_fr_jorf as fr_jorf
from dvbgen.official.parsers import terrestrial_ma_haca as haca
from dvbgen.official.parsers import terrestrial_nz_rsm as rsm
from dvbgen.official.parsers import terrestrial_ru_rtrs as rtrs
from dvbgen.official.parsers import terrestrial_uz_uzdtv as uzdtv

BLANKS = " " * 20000


@pytest.mark.parametrize("read, text", [
	(ziggo.FREQUENCY.search, "Frequentie" + BLANKS + "x"),
	(ziggo.MODULATION.search, "Modulatie" + BLANKS + "x"),
	(ziggo.MODULATION.search, "Modulatie 64" + BLANKS + "x"),
	(ziggo.SYMBOL_RATE.search, "Symboolrate" + BLANKS + "x"),
	(ziggo.NETWORK_ID.search, "Netwerk" + BLANKS + "x"),
	(ziggo.NETWORK_ID.search, "Netwerk ID" + BLANKS + "x"),
	(lambda line: levira.site_of(line), "1 Tallinn" + BLANKS + "x"),
	(lambda line: levira.site_of(line), "1 " + "a  " * 7000),
	(rsm.version, "Version: a" + BLANKS + "x"),
	(rtrs.cell_frequency, "59 (778" + " " * 2000 + "x"),
	(rtrs.region_named, "Ваш регион" + BLANKS + "x"),
	(rtrs.region_named, "Ваш регион x" + "?  " * 7000 + "x"),
	(magenta.NID.search, BLANKS + "x"),
	(magenta.NID.search, "Wien" + BLANKS + "x"),
	(lambda page: re.search(dorfnetz.FEED.pattern, page), 'href="https://dorfnetz.li/wp-content/uploads/' + "SenderlisteFrequenz" * 600),
	(telekabel._text, "<script " * 5000),
	(telekabel._text, "<style>" * 5000 + "</script>"),
	(telekabel._text, "<" * 30000),
	(lambda text: telekabel.premium(text), "Symbol rate 6900 QAM 256" + "Symbol rate 6900" + BLANKS + "x"),
	(lambda text: telekabel.premium("Symbol rate 6900 QAM 256" + text), "Symbolrate6900" * 7000),
	(mpy.HEAD.search, "taajuus" + BLANKS + "x"),
	(fr_jorf.nice, "A" + BLANKS + "x"),
	(haca.ROW.fullmatch, "Rabat  514 MHz / 26" + BLANKS + "\n x"),
	(haca.ROW.fullmatch, "Rabat" + "  514 MHz" * 2000 + "\nx"),
	(uzdtv.CELL.search, "22 ТВК (" + " " * 2000 + "x"),
	(uzdtv.CELL.search, "22 ТВК (DVB-T2" + BLANKS + "x"),
	(jorf.RELAY_PLACE.search, "le syndicat" + " x" * 10000),
], ids=["ziggo-frequency", "ziggo-modulation", "ziggo-qam", "ziggo-symbol-rate", "ziggo-network", "ziggo-network-id", "levira-site", "levira-words",
	"rsm-version", "rtrs-cell", "rtrs-region", "rtrs-question-marks", "magenta-blanks", "magenta-network-id", "dorfnetz-link", "telekabel-scripts",
	"telekabel-styles", "telekabel-tags", "telekabel-symbol-rate", "telekabel-symbol-rates",
	"mpy-heading", "jorf-name", "haca-blanks", "haca-cells", "uzdtv-blanks", "uzdtv-label", "jorf-syndicate"])
def test_a_long_run_of_blanks_takes_no_time(read, text):
	start = time.perf_counter()
	read(text)
	assert time.perf_counter() - start < 0.5


@pytest.mark.parametrize("text, found", [("Frequentie: 474,00 MHz", "474,00"), ("frequentie  :  474MHz", "474"), ("Frequentie 474 MHz", "474")])
def test_ziggo_frequency(text, found):
	assert ziggo.FREQUENCY.findall(text) == [found]


@pytest.mark.parametrize("text", ["Modulatie: QAM256", "Modulatie : QAM - 256", "Modulatie 256-QAM", "Modulatie: 256 QAM", "ModulatieQAM-256"])
def test_ziggo_modulation(text):
	assert "256" in ziggo.MODULATION.findall(text)[0]


@pytest.mark.parametrize("text", ["Netwerk ID: 3333", "Netwerk-ID 3333", "netwerkid : 3333", "Netwerk - ID:3333"])
def test_ziggo_network_id(text):
	assert ziggo.NETWORK_ID.findall(text) == ["3333"]


@pytest.mark.parametrize("line, site", [
	("  1   Tallinn,Teletorn      59°28'", "Tallinn Teletorn"), ("12 Haapsalu,  Uuemõisa  58 ˚", "Haapsalu Uuemõisa"),
	("3 A 5  58º", "A 5"), ("4 Tallinn 59°", None), ("Tallinn  59°", None), ("5 Tallinn", None), ("", None)])
def test_the_site_of_a_row_of_levira(line, site):
	assert levira.site_of(line) == site


def test_the_version_of_the_table_of_rsm():
	assert rsm.version("x\nVersion:  November 2024  \ny") == "November 2024" and rsm.version("Version:  ") is None


@pytest.mark.parametrize("text, found", [("59 (778)", (59, 778)), (" 36 / 594 ", (36, 594)), ("43 (650 МГц)", (43, 650)), ("43(650,5MHz )", (43, 650)),
	("33", (33, None)), ("33 (778", (33, 778)), ("33 (", (None, None)), ("33 x", (None, None)), (None, (None, None)), ("59 (778) 1", (None, None))])
def test_the_frequency_of_a_cell_of_rtrs(text, found):
	assert rtrs.cell_frequency(text) == found


@pytest.mark.parametrize("text, found", [("x\nВаш регион Республика Мордовия?\ny", "Республика Мордовия"), ("Ваш регион  Коми ?  ", "Коми"),
	("Ваш регион\nКоми?", "Коми"), ("Ваш регион Коми", None), ("Ваш регион Коми? да", None), ("Ваш регион ?", None)],
	ids=["line", "blanks", "next-line", "no-question", "more-text", "no-name"])
def test_the_region_a_page_of_rtrs_names(text, found):
	assert rtrs.region_named(text) == found


@pytest.mark.parametrize("line, found", [("  Wien: 12345", ("Wien", "12345")), ("x  Region Graz: 54321  ", ("Region Graz", "54321")), ("x Graz: 54321", None)])
def test_the_network_id_of_a_region_of_magenta(line, found):
	m = magenta.NID.search(line)
	assert (m.groups() if m else None) == found


@pytest.mark.parametrize("page, text", [
	("a<script>x</script >b</SCRIPT>c", "\na c"), ("a<style>x<script></style>b</script>c", "\na b c"), ("a<script>b", "\na b"),
	("a<b c>d<>e < f", "\na d<>e < f"), ("a<br />b</p>c", "\na\nb\nc"), ("<<>a>b", "\n a>b"), ("<><i>a", "\n<> a")])
def test_the_text_of_a_page_of_telekabel(page, text):
	assert telekabel._text(page) == text


def test_the_symbol_rate_of_telekabel_over_several_lines():
	assert telekabel.premium("x Symbol  rate\n\t6900  и\n QAM 256")[0] == (6900, 256)


@pytest.mark.parametrize("text, found", [("Taajuudet (MHz) x", "Taajuudet (MHz)"), ("taajuus MHz", "taajuus MHz"), ("Taajuus / MHz)", "Taajuus / MHz)"),
	("kanavataajuudetMHz", "taajuudetMHz"), ("Taajuudet ( MHz", "Taajuudet ( MHz"), ("Taajuudet", None)])
def test_the_heading_of_the_frequencies_of_mpy(text, found):
	m = mpy.HEAD.search(text)
	assert (m.group() if m else None) == found


@pytest.mark.parametrize("text, name", [("NUKU HIVA 2", "Nuku Hiva"), ("NUKU HIVA   2 ", "Nuku Hiva"), ("Le Port  -Sud 12", "Le Port-Sud"), ("Mont 2 b", "Mont 2 b")])
def test_the_name_of_a_station_of_the_journal(text, name):
	assert fr_jorf.nice(text) == name


@pytest.mark.parametrize("line, cells", [("  Rabat  514 MHz / 26   ", ("Rabat", "514 MHz / 26")), ("Al Hoceima   514 MHz/26  610 MHz/38", ("Al Hoceima", "514 MHz/26  610 MHz/38")),
	("R  514 MHz", ("R", "514 MHz")), ("Rabat 514 MHz", None), ("  514 MHz / 26", None)])
def test_a_row_of_haca(line, cells):
	m = haca.ROW.fullmatch(line)
	assert ((m.group(1), m.group(2).rstrip()) if m else None) == cells


@pytest.mark.parametrize("text, channel", [("22 ТВК (DVB-T2 – 482 МГц)", (22, 482, 1)), ("22 ТВК (DVB-T2482 МГц)", (22, 482, 1)), ("22 TВК (DVB-T 482 ТВК", (22, 482, 0)),
	("22ТВК(482-490МГц) **", (22, 486, None)), ("22 ТВК ( DVB-T2  482 МГц)", (22, 482, 1)), ("22 ТВК (2 482 МГц)", (22, 482, None))])
def test_a_cell_of_uzdtv(text, channel):
	assert uzdtv.cell(text) == [channel]


@pytest.mark.parametrize("title, place", [
	("pour la commune de Saint-Leu (La Réunion) à utiliser", "Saint-Leu"), ("autorisant la commune d'Apatou à utiliser", "Apatou"),
	("autorisant le syndicat intercommunal de la vallée de Munster à utiliser", "intercommunal de la vallée de Munster"),
	("autorisant le syndicat de l'Ain (Ain) à utiliser", "l'Ain"), ("autorisant le département de Mayotte à émettre", None)])
def test_the_holder_of_a_relay(title, place):
	m = jorf.RELAY_PLACE.search(title)
	assert (m.group(1) if m else None) == place
