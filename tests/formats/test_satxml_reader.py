"""dvbgen/formats/satxml.py reads only active lines and survives a damaged line: a <sat> or <transponder> inside an XML
comment is not read, a line it can not read is reported with its line number and skipped, the rest of the file is
read as usual."""
import time

from dvbgen.formats import satxml
from dvbgen.sources import satxml_source

HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n<!--\n\tFile created on today\n-->\n<satellites>\n'
SAT = '\t<sat name="19.2E Astra 1KR/1L/1M/1N" flags="1" position="192">\n'
TP = '\t\t<transponder frequency="{f}" symbol_rate="22000000" polarization="0" fec_inner="5" system="0" modulation="1" />\n'
END = "\t</sat>\n</satellites>\n"


def frequencies(satellites):
	return [(s.position, [t.frequency for t in s.transponders]) for s in satellites]


def test_a_transponder_in_a_comment_is_not_read():
	text = HEAD + SAT + TP.format(f=10714000) + "<!--" + TP.format(f=10729000) + "-->\n" + TP.format(f=10744000) + END
	assert frequencies(satxml.parse(text, problems=[])) == [(192, [10714000, 10744000])]


def test_a_comment_over_several_lines_hides_a_whole_satellite():
	other = '\t<sat name="28.2E Astra 2E/2F/2G" flags="1" position="282">\n' + TP.format(f=10714000) + "\t</sat>\n"
	text = HEAD + "<!-- old entry\n" + other + "-->\n" + SAT + TP.format(f=10729000) + END
	assert frequencies(satxml.parse(text, problems=[])) == [(192, [10729000])]


def test_a_comment_on_the_same_line_as_a_transponder_keeps_the_transponder():
	text = HEAD + SAT + TP.format(f=10714000).rstrip("\n") + " <!-- checked -->\n" + END
	assert frequencies(satxml.parse(text, problems=[])) == [(192, [10714000])]


def test_a_satellite_without_position_is_reported_and_skipped_with_its_transponders():
	bad = '\t<sat name="broken" flags="1">\n' + TP.format(f=11000000) + "\t</sat>\n"
	text = HEAD + bad + SAT + TP.format(f=10714000) + END
	problems = []
	assert frequencies(satxml.parse(text, problems=problems)) == [(192, [10714000])]
	assert len(problems) == 1 and problems[0].startswith("line 6:") and "position" in problems[0]


def test_a_transponder_without_frequency_is_reported_and_skipped():
	broken = TP.format(f=10729000).replace(' frequency="10729000"', "")
	text = HEAD + SAT + TP.format(f=10714000) + broken + TP.format(f=10744000) + END
	problems = []
	assert frequencies(satxml.parse(text, problems=problems)) == [(192, [10714000, 10744000])]
	assert len(problems) == 1 and problems[0].startswith("line 8:") and "frequency" in problems[0]


def test_a_value_that_is_no_whole_number_is_reported_and_skipped():
	text = HEAD + SAT + TP.format(f="10729.5") + TP.format(f=10744000) + END
	problems = []
	assert frequencies(satxml.parse(text, problems=problems)) == [(192, [10744000])]
	assert len(problems) == 1 and problems[0].startswith("line 7:")


def test_an_unclosed_comment_hides_the_rest_and_is_reported():
	text = HEAD + SAT + TP.format(f=10714000) + "<!--\n" + TP.format(f=10729000) + END
	problems = []
	assert frequencies(satxml.parse(text, problems=problems)) == [(192, [10714000])]
	assert len(problems) == 1 and "comment" in problems[0]


def test_a_line_is_read_as_enigma2_reads_it():
	"""Two transponders on one line, one over two lines, single quotes, a tag that is closed later, a > in a name."""
	from dvbgen.formats import enigma2
	one = TP.format(f=10714000).strip() + TP.format(f=10729000).strip() + "\n"
	text = (HEAD + SAT.replace("Astra", "L&apos;Astra &#233; &amp;amp; >") + one + TP.format(f=10744000).replace(" symbol", "\n symbol")
		+ TP.format(f=10758000).replace('"', "'") + TP.format(f=10773000).replace(" />", "></transponder>") + END)
	problems = []
	sats = satxml.parse(text, problems=problems)
	assert problems == [] and [t.frequency for t in sats[0].transponders] == [10714000, 10729000, 10744000, 10758000, 10773000]
	assert sats[0].name.startswith("19.2E L'Astra é &amp; >")
	assert enigma2.compare(enigma2.read(text), sats) == []
	assert satxml.parse(satxml.format(sats)) == sats


def test_a_missing_quote_costs_one_line_and_is_reported():
	text = HEAD + SAT + TP.format(f=10714000) + TP.format(f=10729000).replace('="22000000"', '="22000000') + TP.format(f=10744000) + END
	problems = []
	assert frequencies(satxml.parse(text, problems=problems)) == [(192, [10714000, 10744000])]
	assert len(problems) == 1 and problems[0].startswith("line 8:")


def test_the_transponders_after_an_empty_satellite_are_not_its_own():
	text = HEAD + SAT.replace(">\n", "/>\n") + TP.format(f=10714000) + END
	assert frequencies(satxml.parse(text, problems=[])) == [(192, [])]


def test_the_source_reports_problems_with_the_file_name(tmp_path, capsys):
	path = tmp_path / "other.xml"
	path.write_text(HEAD + SAT + TP.format(f=10714000) + TP.format(f="x") + END)
	found = satxml_source.observations(str(path), "other")
	assert [o.transponder.frequency for o in found] == [10714000]
	err = capsys.readouterr().err
	assert f"{path}: line 8:" in err


def test_the_layout_of_a_real_file_reads_the_same():
	from pathlib import Path
	text = (Path(__file__).resolve().parent.parent / "data" / "oe-alliance-satellites.xml").read_text(encoding="utf-8")
	problems = []
	satellites = satxml.parse(text, problems=problems)
	assert problems == [] and satxml.format(satellites, header=satxml.header_line(text)) == text


def test_a_polarization_out_of_range_is_reported_and_skipped():
	"""Polarization 7 or -1 in the oe-alliance or OpenPLi file crashed every run (IndexError in label())."""
	text = (HEAD + SAT + TP.format(f=10714000) + TP.format(f=10729000).replace('polarization="0"', 'polarization="7"')
		+ TP.format(f=10744000).replace('polarization="0"', 'polarization="-1"') + END)
	problems = []
	sats = satxml.parse(text, problems=problems)
	assert frequencies(sats) == [(192, [10714000])]
	assert len(problems) == 2 and "polarization 7" in problems[0] and "polarization -1" in problems[1], problems
	assert [t.label() for t in sats[0].transponders] == ["10714 H"]


def test_a_long_word_in_a_tag_takes_no_time():
	"""A word without a value was read again from each of its letters."""
	text = HEAD + SAT + "\t\t<transponder " + "a" * 20000 + ' frequency="10714000" />\n' + TP.format(f=10729000) + END
	start = time.perf_counter()
	assert frequencies(satxml.parse(text, problems=[])) == [(192, [10729000])]
	assert time.perf_counter() - start < 0.5


def test_the_attributes_of_a_tag_in_every_spelling():
	text = """<sat name = "a &amp; b"flags='1' word x:y.z-1="" position= "192" 'q' />"""
	assert [e[2] for e in satxml.elements(text, "sat")] == [{"name": "a & b", "flags": "1", "x:y.z-1": "", "position": "192"}]
