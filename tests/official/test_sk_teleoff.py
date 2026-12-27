"""teleoff.gov.sk (SK): the list of DVB-T transmitters
(dvbgen/official/parsers/terrestrial_sk_teleoff.py), on a trimmed copy of the source."""
import io
import zipfile
from collections import Counter

import pytest

from dvbgen.official import registry as sources
from dvbgen.official.parsers import terrestrial_sk_teleoff

from official_samples import DATA, by_network, data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"sk-teleoff": "teleoff-sample.xlsx"}


def test_teleoff_one_network_per_transmitter_with_ids_and_dvb_t2_where_the_list_says_so():
	stats = Counter()
	lines = terrestrial_sk_teleoff.parse(data("teleoff-sample.xlsx"), stats)
	nets = by_network(lines)
	assert set(nets) == {"SK-kosice", "SK-novemestonadvahom", "SK-bardejov", "SK-bratislava", "SK-senica", "SK-trnava", "SK-skalica"}
	kosice = {l.values["centre_frequency"]: l for l in nets["SK-kosice"]}
	assert set(kosice) == {490000000, 482000000} and nets["SK-kosice"][0].name == "Košice"
	assert kosice[490000000].tsid == 0x0101 and kosice[490000000].nid == 0x3100
	assert kosice[490000000].values == {"centre_frequency": 490000000, "bandwidth": 0, "system": 1}  # 256-QAM, 32k
	assert "system" not in nets["SK-senica"][0].values and "system" not in nets["SK-trnava"][0].values  # 16-QAM 8k: auto
	assert not stats


@pytest.mark.parametrize("modulation, mode, system", [("256-QAM", "32k", 1), ("64-QAM", "16k", 1), ("16-QAM", "8k", None),
	("16-QAM\n(64-QAM)", "8k", None), ("64-QAM", "2k", None), ("", "", None)])
def test_teleoff_system_only_from_a_parameter_of_dvb_t2(modulation, mode, system):
	assert terrestrial_sk_teleoff.system_of(modulation, mode) == system


def test_teleoff_refuses_what_is_no_transmitter_list():
	with pytest.raises(ValueError):
		terrestrial_sk_teleoff.parse(b"PK not a zip", Counter())
	buf = io.BytesIO()
	with zipfile.ZipFile(DATA + "/teleoff-sample.xlsx") as z, zipfile.ZipFile(buf, "w") as w:
		for n in z.namelist():
			w.writestr(n, z.read(n).replace("Kanál".encode(), b"Channel") if n.startswith("xl/worksheets") else z.read(n))
	with pytest.raises(ValueError):
		terrestrial_sk_teleoff.parse(buf.getvalue(), Counter())


def test_teleoff_the_file_is_found_on_its_page():
	s = sources.BY_NAME["sk-teleoff"]
	html = "<a href='/files/urad/x/zoznam-dvb-t-vysielacov/dtv-vsetky-mux-y-31122026.xlsx' onclick='x'>Zoznam</a>"
	assert s.file_url(html) == "https://www.teleoff.gov.sk/files/urad/x/zoznam-dvb-t-vysielacov/dtv-vsetky-mux-y-31122026.xlsx"
