"""ACMA (AU): the broadcast transmitter data
(dvbgen/official/parsers/terrestrial_au_acma.py), on a trimmed copy of the source."""
import io
import zipfile
from collections import Counter

import pytest

from dvbgen.official import network_feed as feed
from dvbgen.official.parsers import terrestrial_au_acma as au_acma

from official_samples import by_network, data


def test_acma_one_network_per_area_served_with_7_mhz_channels():
	"""ACMA (AU): the DTV sheet of BroadcastTransmitterExcel.xlsx, in the zip of the page. One
	network per "Area Served" (the state is the area), one line per frequency, 7 MHz in VHF and UHF (Australia); an
	expired licence and a frequency outside the TV bands are left out and counted."""
	stats = Counter()
	xlsx = data("acma-sample.xlsx")  # the zip as the site has it: made here (*.zip files are not kept in git)
	lines = feed.unique(au_acma.parse(_zip({"BroadcastTransmitterExcel.xlsx": xlsx}), stats))
	nets = by_network(lines)
	assert set(nets) == {"AU-actonroad", "AU-adelaide"}
	freqs = lambda key: sorted(l.values["centre_frequency"] // 1000 for l in lines if l.network == key)
	assert freqs("AU-adelaide") == [177500, 184500, 191500, 219500, 226500, 564500]
	assert freqs("AU-actonroad") == [571500, 578500, 585500, 592500, 599500]
	assert all(l.values["bandwidth"] == 1 and "system" not in l.values for l in lines)  # 1: 7 MHz in terrestrial.xml
	assert {l.area for l in lines if l.network == "AU-adelaide"} == {"SA"}
	assert stats["rows left out: licence not issued"] == 1 and stats["rows left out: no frequency in a TV band"] == 1
	# the xlsx alone (unpacked by hand) is read the same way
	assert feed.unique(au_acma.parse(xlsx, Counter())) == lines
	for bad in (b"not a zip", _zip({"other.txt": b"x"})):
		with pytest.raises(ValueError):
			au_acma.parse(bad, Counter())
	assert au_acma.FEED.maintainers and not au_acma.FEED.complete and au_acma.FEED.name == "au-acma"
	assert "ACMA" in au_acma.FEED.attribution


def _zip(files):
	b = io.BytesIO()
	with zipfile.ZipFile(b, "w") as z:
		for name, content in files.items():
			z.writestr(name, content)
	return b.getvalue()
