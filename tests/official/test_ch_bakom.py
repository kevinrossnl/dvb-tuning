"""BAKOM (CH): the list of the transmitters of digital television (dvbgen/official/parsers/terrestrial_ch_bakom.py). The rows are made up in the form of
the PDF: a long name of a site stands above and below its row."""
import json
from pathlib import Path

import pytest

from dvbgen import bandlimits
from dvbgen.official import channelplan, guard, registry
from dvbgen.official.common import Stats
from dvbgen.official.parsers import terrestrial_ch_bakom as bakom

ROOT = Path(__file__).resolve().parents[2]
KASTEN, BARILLETTE, GORGE = "2754815   1239015", "2499102   1142962", "2503398   1111191"
TITLE = "DVB-T Betriebsdaten der Schweiz\n(digitales Fernsehen)\n\nMai 2027\n"
HEAD = "Standort          Kan- Programm-    Kanal   Pol.   ERP     AGL   Longitude   Latitude    Coord X   Coord Y   Service area    Service\n"


def row(channel, site, pol="V", erp="30.0"):
	return (f"LONG NAME                  GROUP                                                                      Town, Village\n"
		f"                     F     X01      {channel}      {pol}       {erp}    32 6.500000      46.500000    {site}                   ABC\nOF A SITE\n")


ROWS = [row(34, KASTEN), row(34, BARILLETTE), row(34, GORGE), row(31, GORGE), row(31, GORGE, "H")]


def text(rows=ROWS, title=TITLE, head=HEAD):
	return title + head + "".join(rows)


def test_one_region_per_site_with_every_channel_once():
	"""The multiplex with two polarizations is one line. The document does not say DVB-T or DVB-T2 per multiplex."""
	lines = bakom.parse(text(), Stats())
	got = {}
	for line in lines:
		got.setdefault(line.name, []).append(line.frequency // 1000)
	assert got == {"Altstätten (Hoher Kasten)": [578], "Gingins (La Barillette)": [578], "Genève (Monnetier-Mornex)": [554, 578]}
	assert all(line.values == {"centre_frequency": line.frequency * 1000, "bandwidth": 0} for line in lines)
	assert channelplan.problems(lines, "CH") == []


@pytest.mark.parametrize("bad", [text(title="T-DAB Betriebsdaten der Schweiz\n"), text(rows=[]), text(head=""), text([*ROWS, row(34, "2600000   1200000")]),
	text([*ROWS, row(61, KASTEN)]), text([*ROWS, row("K9", KASTEN)]), text([*ROWS, row(34, KASTEN, "X")]), "", "<html>403</html>"],
	ids=["the list of the radio", "no rows", "no heading", "a site without a name here", "a channel of mobile networks", "no channel", "another polarization", "empty", "a page"])
def test_another_document_is_refused(bad):
	with pytest.raises(ValueError):
		bakom.parse(bad, Stats())


def test_the_channels_in_use_are_those_of_the_list():
	in_use = bandlimits.read(str(ROOT / bandlimits.PATH)).in_use["CH"]
	assert list(in_use.mhz) == [554, 578]


def test_the_source():
	feed = bakom.FEED
	assert feed in registry.MAINTAINERS and feed.feed == "terrestrial/ch-bakom.json" and not feed.complete
	assert guard.read_baseline(guard.BASELINE)[feed.feed] == {"transponders": 4, "networks": 3}
	ids = {r["key"]: r["id"] for r in json.loads((ROOT / "curated" / "terrestrial" / "region-ids.json").read_text(encoding="utf-8"))["regions"]}
	assert {ids[line.network].rsplit(":", 1)[0] for line in bakom.parse(text(), Stats())} == {"ch:bakom"}
