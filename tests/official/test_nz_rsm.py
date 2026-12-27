"""RSM (NZ): the channel usage table
(dvbgen/official/parsers/terrestrial_nz_rsm.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official import network_feed as feed, registry as sources

from official_samples import by_network, data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"nz-rsm": "rsm-sample.txt"}


def test_rsm_channels_per_site_with_the_bands_of_the_table():
	"""RSM (NZ), Digital Television Channel Usage Table (pdftotext -layout of the PDF): one row per site with its
	polarisation and the licence managers under the channels DTV25-DTV39; the channel of a cell is the column it stands
	under, its frequency the middle of the band of the table (DTV25 = 502-510 MHz: 506 MHz), 8 MHz. A channel allocated
	to the Crown is not licensed to a broadcaster and is left out. The sites are networks named after the regions of
	the open lists where the site is known (the Auckland infill sites are one network), otherwise after the site."""
	from dvbgen.official.parsers import terrestrial_nz_rsm as nz_rsm
	text = data("rsm-sample.txt", "r")
	assert nz_rsm.version(text) == "November 2024"
	assert nz_rsm.bands(text)[25] == 506000 and nz_rsm.bands(text)[39] == 618000
	stats = Counter()
	lines = feed.unique(nz_rsm.parse(text, stats))
	nets = by_network(lines)
	assert set(nets) == {"NZ-northland", "NZ-aucklandwaiatarua", "NZ-aucklandinfill", "NZ-waikato", "NZ-hamilton",
		"NZ-capewanbrow"}
	mhz = lambda key: sorted(l.values["centre_frequency"] // 1000000 for l in lines if l.network == key)
	assert mhz("NZ-northland") == [530, 562, 578, 594, 610]  # Parahaki: 28, 32, 34, 36, 38 (30 is the Crown's)
	assert mhz("NZ-aucklandwaiatarua") == [522, 538, 570, 586, 602, 618]
	assert mhz("NZ-aucklandinfill") == [514, 530, 562, 578, 594, 610]  # Skytower, Waiheke, Remuera and Pinehill
	assert mhz("NZ-hamilton") == [538, 570, 586, 602, 618]
	assert mhz("NZ-capewanbrow") == [578]  # a local licence ("45 South") under DTV34
	assert all(l.values["bandwidth"] == 0 and "system" not in l.values for l in lines)  # 0: 8 MHz in terrestrial.xml
	assert stats["channels left out: allocated to the Crown"] == 8
	assert {l.name for l in lines if l.network == "NZ-aucklandinfill"} == {"Auckland Infill"}
	with pytest.raises(ValueError):
		nz_rsm.parse("Digital Television Channel Usage Table\nnothing here\n", Counter())
	# a table whose bands are not the 8 MHz channels of the numbers (a changed layout) is refused
	with pytest.raises(ValueError):
		nz_rsm.parse(text.replace("502-510", "500-508"), Counter())
	assert not nz_rsm.FEED.maintainers and nz_rsm.FEED.complete and nz_rsm.FEED.name == "nz-rsm"
	assert nz_rsm.FEED.kind == "pdf" and "Crown copyright" in nz_rsm.FEED.terms and "RSM" in nz_rsm.FEED.attribution
	assert nz_rsm.FEED in sources.WORKFLOW


def test_a_channel_of_the_crown_leaves_the_regions_of_the_table():
	"""The open lists have the channels of the Crown (546 or 554 MHz) in every region; no broadcaster has a licence for them."""
	from dvbgen import networks
	from dvbgen.combine import Config
	from dvbgen.model import Observation, TerrestrialTransponder
	from dvbgen.official import complete
	from dvbgen.official.parsers import terrestrial_nz_rsm as nz_rsm
	lines = feed.unique(nz_rsm.parse(data("rsm-sample.txt", "r"), Counter()))
	found = [Observation(source="dtv-scan-tables", position=0, satellite=name, delivery="terrestrial", network=key,
		transponder=TerrestrialTransponder(centre_frequency=m * 1000000)) for key, name, mhz in (("NZ-northland", "Northland", (530, 546)),
		("NZ-hamilton", "Hamilton", (514, 538, 554)), ("NZ-elsewhere", "Elsewhere", (546,))) for m in mhz]
	result = networks.combine(found, "terrestrial", Config())
	complete.apply(result, [{"source": "nz-rsm", "country": "NZ", "date": "2026-12-26", "lines": lines, "regions": {l.network for l in lines}}])
	assert {n.key: [t.centre_frequency // 1000000 for t in n.transponders] for n in result.networks} == {
		"NZ-northland": [530], "NZ-hamilton": [538], "NZ-elsewhere": [546]}


@pytest.mark.parametrize("old, new", [("Skytower              V ", "Skytower              VH"), (" Skytower  ", "Skytower   "), ("Skytower              V ", "Skytower                ")])
def test_a_site_that_can_not_be_read_is_counted(old, new):
	from dvbgen.official.common import NOT_UNDERSTOOD
	from dvbgen.official.parsers import terrestrial_nz_rsm as rsm
	text = data("rsm-sample.txt", "r")
	stats = Counter()
	usual = len(rsm.sites(text, stats))
	assert old in text and stats[NOT_UNDERSTOOD] == 0
	assert len(rsm.sites(text.replace(old, new, 1), stats)) == usual - 1 and stats[NOT_UNDERSTOOD] == 1
