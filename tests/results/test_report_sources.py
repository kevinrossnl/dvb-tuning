"""The report names the sources of every satellite (dvbgen/report.py)."""
from dvbgen import report
from dvbgen.combine import Config, combine
from dvbgen.model import Observation, Transponder
from test_satellite_pages import pages_of


def obs(source, freq, position=192):
	return Observation(source, position, "19.2E Astra | 1", Transponder(freq, 0, 27500000, 3, 1, 2))


def test_sources_per_satellite(tmp_path):
	found = [obs("list-b", 11229000), obs("lyngsat", 11229000), obs("list-b", 11244000), obs("lyngsat", 11244000),
		obs("anna/box", 11244000), obs("bob/box", 11244000), obs("kingofsat", 12000000), obs("dtv", 12000000)]
	config = Config(min_sources=2, weights={"lyngsat": 1.5, "kingofsat": 1, "dtv": 0.5}, groups={"anna/box": "receivers", "bob/box": "receivers"})
	result = combine(found, config)
	page = pages_of(result, tmp_path)["19.2e"]
	assert page["overview"] == [["19.2E Ku (192)", "19.2E Astra | 1", "3", "not known", "0", "list-b 2, lyngsat 2, dtv 1, kingofsat 1, receiver scans 1"]]
	assert "anna" not in report.markdown(result).split("## Per source")[1].split("\n## ")[0]
