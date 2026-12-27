"""ZW Media (PL cable): the frequencies of its technical requirements (dvbgen/official/parsers/cables_pl_zwmedia.py), on a small DOCX
with the sentences the parser reads and only a few of the frequencies."""
import io
import zipfile
from collections import Counter

import pytest

from dvbgen.official.parsers import cables_pl_zwmedia

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"pl-zwmedia": "zwmedia-sample.docx"}


def changed(old, new):
	"""The sample with one text replaced."""
	out = io.BytesIO()
	with zipfile.ZipFile(io.BytesIO(data("zwmedia-sample.docx"))) as z:
		xml = z.read("word/document.xml").decode("utf-8")
	assert old in xml
	with zipfile.ZipFile(out, "w") as z:
		z.writestr("word/document.xml", xml.replace(old, new))
	return out.getvalue()


def test_every_frequency_of_the_part_about_dvb_c():
	lines = cables_pl_zwmedia.parse(data("zwmedia-sample.docx"), Counter())
	assert [(l.network, l.nid, l.values) for l in lines] == [("PL-zwmedia", 1, {"frequency": f, "symbol_rate": 6900000, "modulation": 5})
		for f in (370000, 378000, 554000, 762000)]


@pytest.mark.parametrize("old, new", [("554 MHz", "554,5 MHz"), ("554 MHz", "378 MHz"), ("podać 370 MHz", "podać 362 MHz"), ("6900 ksym/s", "wysoki"),
	("QAM-256", "QAM-250"), ("sieci: 00001", "sieci: brak"), ("(DVB-T)", "(DVB-T2)"), ("(DVB-C)", "(IPTV)"), ("<w:document", "<!DOCTYPE x><w:document")],
	ids=["another notation", "a frequency twice", "a start frequency that is not listed", "no symbol rate", "no such modulation", "no network ID",
		"no end of the part", "no part about DVB-C", "a DOCTYPE"])
def test_a_changed_document_is_refused(old, new):
	with pytest.raises(ValueError):
		cables_pl_zwmedia.parse(changed(old, new), Counter())


def test_the_edition_is_taken_from_the_page():
	page = ('<a href="https://zwmedia.pl/wp-content/uploads/dokumenty/CENNIK-1.docx">Cennik</a> '
		'<a href="https://zwmedia.pl/wp-content/uploads/dokumenty/WYMOGI-TECHNICZNE-TELEWIZJI-CYFROWEJ-DVB-C-I-DVB-T-W-ZW-MEDIA-1.docx">Wymogi</a>')
	assert cables_pl_zwmedia.FEED.file_url(page) == ("https://zwmedia.pl/wp-content/uploads/dokumenty/"
		"WYMOGI-TECHNICZNE-TELEWIZJI-CYFROWEJ-DVB-C-I-DVB-T-W-ZW-MEDIA-1.docx")
