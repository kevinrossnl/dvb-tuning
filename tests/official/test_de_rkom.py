"""R-KOM (DE cable), three areas: every frequency of the list (dvbgen/official/parsers/cables_de_rkom.py).
The text is made up in the layout of the document, with other programmes."""
import pytest

from dvbgen.official import guard
from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_de_rkom as rkom


def values(lines):
	return {x.values["frequency"] // 1000: (x.values["symbol_rate"], x.values.get("modulation")) for x in lines}


def plan(place, free=(474,)):
	"""One plan: D113 and D130 in short rows, S21 to S29 and E21 to E40 in rows of some lines, a page break between them."""
	text = f"Kanalbelegungsplan\nKabelTV\n\nKanal-/Frequenznutzung {place}\nKanal     [MHz]   Nutzung    Sender / Bouquet    Modulation   Symbolrate [kSymbols/s]\n"
	text += "              digital         frei\n\n\nD113   113,00\n              unverschlüsselt\n\nD130   130,00     digital         Sender          QAM 256     6.900\n"
	for n, (name, mhz) in enumerate([(f"S{c}", 306 + 8 * (c - 21)) for c in range(21, 30)] + [(f"E{c}", 474 + 8 * (c - 21)) for c in range(21, 41)]):
		values = "" if mhz in free else "       QAM 256   6.900"
		first, middle = (values, "") if n % 2 else ("", values)  # the values are not always in the line of the frequency
		text += f"              digital         {'frei' if mhz in free else 'Bouquet A' + first}\n                              {'' if mhz in free else 'Sender B HD'}\n"
		text += f"{name}   {mhz},{' ' if n == 5 else ''}00                    {'' if mhz in free else 'Kanal 7 HD'}{middle}\n              NDS\n" + ("\fKanalbelegungsplan\nKabelTV\n" if n == 9 else "")
	return text


IN_USE = [130, *range(306, 371, 8), *range(482, 627, 8)]


def test_a_line_per_channel_in_use():
	lines = rkom.lines_of(plan("Regensburg"), "R-KOM Regensburg")
	assert values(lines) == {mhz: (6900000, 5) for mhz in IN_USE}
	# an empty channel that still has its modulation is not in use
	assert values(rkom.lines_of(plan("Regensburg").replace("S21   306,00                    Kanal 7 HD", "S21   306,00  ").replace("Bouquet A\n                              Sender B HD\nS21", "frei\n\nS21"), "x")) == {
		mhz: (6900000, 5) for mhz in IN_USE if mhz != 306}


@pytest.mark.parametrize("old, new", [("S23   322,00", "S23   330,00"), ("E30   546,00", "E30         "), ("S21   306,00                    Kanal 7 HD       QAM 256   6.900", "S21   306,00"),
	("QAM 256   6.900", "QAM 256"), ("QAM 256   6.900", "QAM 255   6.900"), ("QAM 256   6.900", "QAM 256   9.900"), ("              digital         frei", "D105 105,00\n              digital         frei"),
	("E22   482,00", "E21   474,00")], ids=["another channel", "no frequency", "in use without a modulation", "no symbol rate", "no modulation", "another symbol rate", "a channel above the first row", "twice"])
def test_another_document_is_refused(old, new):
	text = plan("Regensburg")
	assert old in text
	with pytest.raises(ValueError):
		rkom.lines_of(text.replace(old, new, 1), "x")


def test_all_three_plans_or_nothing(tmp_path, monkeypatch):
	monkeypatch.setattr(rkom.fetch, "pdf_text", lambda data: data.decode())
	files = {}
	for n, place in enumerate(("Regensburg", "Straubing", "Deggendorf/Plattling")):
		files[f"{n}.pdf"] = tmp_path / f"{n}.pdf"
		files[f"{n}.pdf"].write_text(plan(place), encoding="utf-8")
	lines = rkom.parse(files, Stats())
	assert [(k, sum(x.network == k for x in lines)) for k in dict.fromkeys(x.network for x in lines)] == [("DE-rkomregensburg", 29), ("DE-rkomstraubing", 29), ("DE-rkomdeggendorf", 29)]
	with pytest.raises(ValueError, match="no plan of regensburg"):
		rkom.parse({k: p for k, p in files.items() if k != "0.pdf"}, Stats())
	files["1.pdf"].write_text(plan("Regensburg"), encoding="utf-8")
	with pytest.raises(ValueError, match="a second one"):
		rkom.parse(files, Stats())
	assert rkom.FEED.maintainers and guard.read_baseline(guard.BASELINE)[rkom.FEED.feed] == {"transponders": 120, "networks": 3}
