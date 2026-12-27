"""Traficom (FI): the TV stations of the open data API
(dvbgen/official/parsers/terrestrial_fi_traficom.py), on a trimmed copy of the source."""
import json
from collections import Counter

import pytest

from dvbgen.official import network_feed as feed
from dvbgen.official.parsers import terrestrial_fi_traficom as fi_traficom

from official_samples import by_network, data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"fi-traficom": "traficom-sample.json"}


def test_traficom_one_network_per_station():
	"""One network per station (as the open lists), named "<municipality> <station>" unless the station has the
	name of its municipality; the municipality is the area of the line."""
	stats = Counter()
	lines = fi_traficom.parse(data("traficom-sample.json"), stats)
	nets = by_network(feed.unique(lines))
	assert set(nets) == {"FI-tampere", "FI-tamperepyynikki", "FI-oulu", "FI-kuopio", "FI-kuopiokeskisiikajarvi",
		"FI-kuopionilsia", "FI-kuopiopisa"}
	assert {l.name for l in lines if l.network == "FI-kuopiopisa"} == {"Kuopio Pisa"}
	assert {l.area for l in lines if l.network == "FI-tamperepyynikki"} == {"Tampere"}
	assert all(l.values["bandwidth"] == 0 and "system" not in l.values for l in lines)
	doc = json.loads(data("traficom-sample.json"))
	assert len(feed.unique(lines)) == len({(x["StationName"].split(" ", 1)[1], x["Frequency"]) for x in doc["value"]})


def test_traficom_rows_repeated_with_the_swedish_municipality_name_are_one_station():
	"""The API lists the stations of a bilingual municipality twice, the second time with the Swedish name (Espoo/Esbo,
	same station, frequency and coordinates): the first row counts, so there is no second network "Esbo Espoo"."""
	row = lambda mun, sid: {"ID": sid, "Municipality": mun, "StationName": "Mux-A Espoo", "Frequency": 562000000,
		"Latitude": "60N1039", "Longitude": "24E4416"}
	other = {"ID": 3, "Municipality": "Enontekiö", "StationName": "Mux-A Hetta", "Frequency": 610000000,
		"Latitude": "68N2406", "Longitude": "23E3955"}
	doc = {"value": [row("Espoo", 1), other, row("Esbo", 562), dict(other, ID=558, Municipality="Enontekis")]}
	lines = fi_traficom.parse(json.dumps(doc).encode(), Counter())
	assert sorted((l.network, l.name, l.area) for l in lines) == [("FI-enontekiohetta", "Enontekiö Hetta", "Enontekiö"),
		("FI-espoo", "Espoo", "Espoo")]


def test_traficom_rows_without_a_tv_frequency_are_counted():
	stats = Counter()
	doc = {"value": [{"Municipality": "Turku", "Frequency": 98000000}, {"Municipality": "", "Frequency": 650000000},
		{"Municipality": "Turku", "Frequency": None, "ChannelNumber": 40}]}
	lines = fi_traficom.parse(json.dumps(doc).encode(), stats)
	assert [l.values["centre_frequency"] for l in lines] == [626000000] and sum(stats.values()) == 2
	with pytest.raises(ValueError):
		fi_traficom.parse(b'{"error": 1}', Counter())
