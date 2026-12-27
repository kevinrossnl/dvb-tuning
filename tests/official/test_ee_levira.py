"""Levira (EE): the PDF of the Digilevi transmitters
(dvbgen/official/parsers/terrestrial_ee_levira.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official import network_feed as feed, registry as sources

from official_samples import by_network, data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"ee-levira": "levira-sample.txt"}


def test_levira_one_network_per_site_mux7_dvb_t2_stopped_rows_left_out():
	"""Levira (EE): the site table of saatejaamad.pdf (pdftotext -layout). One network per site, the parts of its name
	joined ("Tallinn,Teletorn" -> "Tallinn Teletorn", as the open lists); MUX7 is marked DVB-T2, the others stay auto; a
	row whose transmission is stopped for the time being and a row whose channel does not fit its frequency (made up)
	are left out and counted."""
	from dvbgen.official.parsers import terrestrial_ee_levira as ee_levira
	text = data("levira-sample.txt", "r")
	stats = Counter()
	lines = feed.unique(ee_levira.parse(text, stats))
	nets = by_network(lines)
	assert set(nets) == {"EE-tallinnteletorn", "EE-ruhnu", "EE-haapsaluuuemoisa", "EE-sorve"}
	values = lambda key: sorted((l.frequency, l.values.get("system")) for l in nets[key])
	assert values("EE-tallinnteletorn") == [(506000, None), (530000, None), (546000, None), (642000, 1), (666000, None)]
	assert values("EE-ruhnu") == [(610000, None)] and values("EE-sorve") == [(498000, 1), (610000, None)]
	assert {l.name for l in nets["EE-haapsaluuuemoisa"]} == {"Haapsalu Uuemõisa"}
	assert all(l.values["bandwidth"] == 0 and l.area is None for l in lines)
	assert stats["rows left out: transmission stopped for the time being"] == 2
	assert stats["rows left out: channel and frequency do not agree"] == 1
	assert ee_levira.stand(text) == "1.juuli 2025"
	with pytest.raises(ValueError):
		ee_levira.parse("Digilevi saatejaamad\n", Counter())
	assert not ee_levira.FEED.maintainers and not ee_levira.FEED.complete and ee_levira.FEED in sources.WORKFLOW


@pytest.mark.parametrize("old, new", [("E25         506       MUX2 ", "K25         506       MUX2 "), ("E25         506       MUX2 ", "E25                   MUX2 "),
	("E25         506       MUX2 ", "E25         5060      MUX2 ")])
def test_a_row_that_can_not_be_read_is_counted(old, new):
	from dvbgen.official.common import NOT_UNDERSTOOD
	from dvbgen.official.parsers import terrestrial_ee_levira as levira
	text = data("levira-sample.txt", "r")
	stats = Counter()
	usual = len(levira.parse(text, stats))
	assert old in text and stats[NOT_UNDERSTOOD] == 0
	assert len(levira.parse(text.replace(old, new, 1), stats)) == usual - 1 and stats[NOT_UNDERSTOOD] == 1
