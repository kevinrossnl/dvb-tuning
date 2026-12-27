"""2RN (IE): the PDF of the Saorview network
(dvbgen/official/parsers/terrestrial_ie_2rn.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official import network_feed as feed, registry as sources

from official_samples import by_network, data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"ie-2rn": "2rn-sample.txt"}


def test_2rn_main_stations_by_site_and_relays_by_county_and_site():
	"""2RN (IE): the main and relay stations of the PDF (pdftotext -layout), two channels each (MUX 1, MUX 2). A main
	station is named by its site (as the open lists: "Three Rock"), a relay by county and site ("Cork Bantry"); the
	county is the area; system auto; the channel table of the document gives no lines."""
	from dvbgen.official.parsers import terrestrial_ie_2rn as ie_2rn
	text = data("2rn-sample.txt", "r")
	lines = feed.unique(ie_2rn.parse(text, Counter()))
	nets = by_network(lines)
	assert set(nets) == {"IE-kippure", "IE-spurhill", "IE-threerock", "IE-corkbantry", "IE-kerrycnocanoir",
		"IE-mayodooncarton", "IE-corkmtgabriel"}
	channels = lambda key: sorted((l.frequency - 306000) // 8000 for l in nets[key])
	assert channels("IE-threerock") == [30, 33] and channels("IE-corkmtgabriel") == [31, 37]
	assert {l.name for l in nets["IE-threerock"]} == {"Three Rock"} and {l.area for l in nets["IE-corkbantry"]} == {"Cork"}
	assert all(l.values["bandwidth"] == 0 and "system" not in l.values for l in lines) and len(lines) == 14
	assert ie_2rn.stand(text) == "September 2019"
	with pytest.raises(ValueError):
		ie_2rn.parse("Digital Television Transmission Network\n", Counter())
	assert not ie_2rn.FEED.maintainers and ie_2rn.FEED.complete and ie_2rn.FEED in sources.WORKFLOW
	# Dungarvan, a relay of the list, is a main station of the open lists: named by its site, as they do
	relay = "Dungarvan          Waterford    32      34        H       10\n"
	assert {l.network for l in ie_2rn.parse(text + "Relay Stations\n" + relay, Counter())} >= {"IE-dungarvan"}
	assert ie_2rn.FEED.attribution == "Source: 2RN"


@pytest.mark.parametrize("row, count", [
	("Bantry             Cork         33      36     V+H         2", 1), ("Bantry             Cork         33      n/a     V         2", 1),
	("Bantry             Co. Cork         33      36     V&H         2", 1), ("                               MUX 1   MUX 2    Aerial", 0),
	("      21             474              31             554             41             634", 0)])
def test_a_station_that_can_not_be_read_is_counted(row, count):
	from dvbgen.official.common import NOT_UNDERSTOOD
	from dvbgen.official.parsers import terrestrial_ie_2rn as ie_2rn
	text = data("2rn-sample.txt", "r")
	stats = Counter()
	usual = len(ie_2rn.parse(text, stats))
	assert stats[NOT_UNDERSTOOD] == 0
	assert len(ie_2rn.parse(text + "\n" + row + "\n", stats)) == usual and stats[NOT_UNDERSTOOD] == count
