"""KarrerNet (AT cable): the list the maintainers read (dvbgen/official/parsers/cables_at_karrernet.py). The text here is made up, in the
layout of the document of January 2025."""
import pytest

from dvbgen.official import guard
from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_at_karrernet as karrernet

DOCUMENT = """Digitalkabelfernsehkanäle
Symbolrate 6900                                         Version Jänner 2025

      Sender                      Verschlüsselung    Kanal    Transponder

 1    Programme One HD            NDS                 S 26      TP 95 - H
 2    Programme 346 HD            NDS               346 MHz
 3    Programme Three HD          NDS               QAM 256

  4 Programme Four                                    S28          div
  5 Programme S 27                                  362 MHz
                                                    QAM 64

  6 Programme Six HD                   S 41      div.
  7 Programme Seven                  466 MHz
  8 Programme Eight HD               QAM 256
 99 Programme Nine              NDS     C 21    TP 47 - H
100 Programme Ten 2             NDS   474 MHz
101 Programme Eleven HD         NDS   QAM 256

     res                                                                  C31       TP 125 / 13°
                                                                          554
                                                                        QAM 256

102 ntv something                                                         C 33
103 Programme Last                                                      570 MHz
                                                                        QAM 256
"""


def test_every_channel_with_its_own_modulation():
	stats = Stats()
	lines = karrernet.parse(DOCUMENT, stats)
	assert [(x.network, x.name, x.values) for x in lines] == [("AT-karrernet", "KarrerNet", {"frequency": f * 1000, "symbol_rate": 6900000, "modulation": m})
		for f, m in ((346, 5), (362, 3), (466, 5), (474, 5), (570, 5))]
	assert stats.day == "2025-01"
	assert [b["programmes"] for b in karrernet.blocks(DOCUMENT)] == [3, 2, 3, 3, 0, 2]


def test_a_reserved_channel_is_not_for_the_lists():
	stats = Stats()
	karrernet.parse(DOCUMENT, stats)
	assert [(x.frequency, x.status, x.more) for x in stats.rest] == [(554000, "inactive", {"extra": {"channel": "C31"}})]


@pytest.mark.parametrize("old, new", [("Symbolrate 6900", ""), ("Symbolrate 6900", "Symbolrate 6900 Symbolrate 6875"), ("346 MHz", "354 MHz"), ("466 MHz", ""),
	("QAM 64", "QAM 512"), ("QAM 64", ""), ("     res ", "         "), ("S28", "S26"), ("S 41 ", "     ")],
	ids=["no rate", "two rates", "another frequency", "no frequency", "no such modulation", "no modulation", "no programmes", "a channel twice", "no channel"])
def test_another_document_is_refused(old, new):
	assert old in DOCUMENT
	with pytest.raises(ValueError):
		karrernet.parse(DOCUMENT.replace(old, new, 1), Stats())


def test_the_feed_is_of_the_maintainers_and_has_a_lower_limit():
	assert karrernet.FEED.maintainers and karrernet.FEED.feed == "cables/at-karrernet.json" and not karrernet.FEED.complete
	assert guard.read_baseline(guard.BASELINE)[karrernet.FEED.feed] == {"transponders": 27, "networks": 1}
	with pytest.raises(ValueError):
		karrernet.parse("nothing of the list\n", Stats())
