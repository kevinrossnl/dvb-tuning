"""The texts of a receiver with only an aerial or a cable tuner in use: they do not speak of satellites. And German speaks to the user as "Sie"."""
import re
from pathlib import Path

import pytest

from test_screen_names import openatv7  # noqa: F401  (fixture)
from test_usability import PLUGIN, layout, values

LISTS = {"satellites": "default", "strength": "strong", "terrestrial": {"mode": "default", "proposal": ["nl"]}, "cables": {"mode": "default", "proposal": ["nl"]}}


def test_the_first_question_leaves_the_satellites_out():
	q = layout.first_question(satellites=False)
	assert "satellites" not in q
	assert q.replace("\n\n", "\n").split("\n") == [line for line in layout.first_question().split("\n") if line and "satellites.xml" not in line]
	assert "(satellites.xml)" in layout.first_question()


def test_every_translation_has_the_satellites_on_the_same_line():
	for po in sorted(Path(PLUGIN, "locale").glob("*/LC_MESSAGES/*.po")):
		entry = next(e for e in po.read_text(encoding="utf-8").split("\n\n") if "Welcome! Should this" in e)
		lines = "".join(re.findall(r'"(.*)"', entry.split("msgstr", 1)[1])).split("\\n")
		assert len(lines) == 6 and not lines[1] and [i for i, line in enumerate(lines) if "satellites.xml" in line] == [2], po


@pytest.mark.parametrize("satellites, tuners, expected", [
	([], ["terrestrial"], "terrestrial.xml: NL"),
	([], ["cable", "terrestrial"], "cables.xml: NL · terrestrial.xml: NL"),
	([], [], "Satellites: All satellites"),  # no tuner is set up yet
	([], ["atsc"], "Satellites: All satellites"),  # atsc.xml has no choice, so the line is never empty
	([(192, "Astra 19.2E")], ["terrestrial"], "Satellites: All satellites · NL")])
def test_which_lists_names_what_the_receiver_uses(satellites, tuners, expected):
	assert layout.lists_value(values(satellites=satellites, tuners=tuners, lists=LISTS)) == expected


@pytest.mark.parametrize("satellites, tuners, named", [([], {"terrestrial"}, False), ([], set(), True), ([(192, "Astra 19.2E")], {"terrestrial"}, True)])
def test_the_plugin_asks_what_fits_the_tuners(openatv7, monkeypatch, satellites, tuners, named):  # noqa: F811
	shown = []
	monkeypatch.setattr(openatv7, "configured_satellites", lambda: satellites)
	monkeypatch.setattr(openatv7.uploader, "tuner_deliveries", lambda *a: tuners)
	monkeypatch.setattr(openatv7.MessageBox, "TYPE_YESNO", 0, raising=False)
	monkeypatch.setattr(openatv7, "open_screen", lambda session, answered, screen, text, *a, **k: shown.append(text))
	openatv7.ask_first_question("tv")
	assert ["satellites.xml" in text for text in shown] == [named]


def test_german_says_sie():
	po = Path(PLUGIN, "locale", "de", "LC_MESSAGES", "ChannelListsUpdate.po").read_text(encoding="utf-8")
	texts = ["".join(re.findall(r'"(.*)"', e.split("msgstr", 1)[1])) for e in po.split("\n\n") if "msgstr" in e]
	# "Prüfe ..." and "Warte auf ..." stay: there the plugin says what it does itself
	assert [t for t in texts if re.search(r"\b(du|dein\w*|dir|dich|Wähle|Drücke|Tippe|Prüfe, ob|Prüfe die)\b", t)] == []
