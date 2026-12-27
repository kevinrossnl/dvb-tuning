"""MEO (PT): the transmitters of the national multiplex
(dvbgen/official/parsers/terrestrial_pt_meo.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official.parsers import terrestrial_pt_meo

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"pt-meo": "meo-sample.json"}


def test_meo_one_network_for_the_country_and_the_date_of_the_data():
	stats = Counter()
	lines = terrestrial_pt_meo.parse(data("meo-sample.json"), stats)
	assert {l.network for l in lines} == {"PT-portugal"} and len(lines) == 3
	assert {l.values["centre_frequency"] for l in lines} >= {586000000, 658000000}
	assert stats["stations, newest date of the data 31-05-2022"] == 3
	assert stats["stations left out: no European channel, or the band does not fit the channel"] == 1
	with pytest.raises(ValueError):
		terrestrial_pt_meo.parse(b'{"d": []}', Counter())
