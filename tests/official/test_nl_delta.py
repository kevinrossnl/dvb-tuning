"""DELTA (NL cable): the start frequency of each of its networks (dvbgen/official/parsers/cables_nl_delta.py), and the old names of Caiway, Cogas and
REKAM that lead to them. The rules for all start frequencies: test_at_kufnet.py."""
import json
from collections import Counter
from pathlib import Path

from dvbgen import region_ids
from dvbgen.official.parsers import _startvalues, cables_nl_delta

ROOT = Path(__file__).resolve().parents[2]
CURATED = ROOT / "curated" / "cables"
TEXT = (ROOT / _startvalues.FILE).read_text(encoding="utf-8")
# network ID and frequency: (symbol rate, end of the network key); Hendrik-Ido-Ambacht and Walcheren have the same network ID
NETWORKS = {(2257, 554): (6900, "aalsmeerkudelstaartuithoorn"), (2527, 325): (6875, "albrandswaard"), (7524, 316): (6900, "ossravensteinheumenmalden"),
	(7271, 369): (6875, "borculogeesterengelselaarhaarlo"), (2273, 554): (6900, "capelleaandenijssel"), (9378, 554): (6900, "denhaagwateringseveldmiddendelfland"),
	(3667, 554): (6900, "doorn"), (2244, 456): (6900, "harderwijkhierden"), (2000, 325): (6875, "hendrikidoambacht"), (4458, 444): (6900, "hilvarenbeek"),
	(7224, 554): (6900, "ijsselstein"), (2222, 338): (6875, "krimpenaandenijssel"), (5636, 554): (6900, "loenen"), (6227, 554): (6900, "maassluis"),
	(4683, 538): (6900, "middengouda"), (6536, 554): (6900, "oudenbosch"), (7244, 554): (6900, "schiedam"), (2642, 369): (6875, "twente"),
	(1000, 402): (6875, "schouwenduivelandtholennoordenzuidb"), (2000, 402): (6875, "walcheren"), (3000, 402): (6875, "zeeuwsvlaanderen")}


def test_a_network_per_place_with_its_own_values():
	lines = cables_nl_delta.parse(TEXT, Counter())
	assert {(x.nid, x.frequency // 1000): (x.values["symbol_rate"] // 1000, x.network.removeprefix("NL-delta")) for x in lines} == NETWORKS
	assert len(lines) == 21 and {x.values["modulation"] for x in lines} == {3}


def test_an_old_name_leads_to_the_network_with_its_id():
	ids = region_ids.check(json.loads((CURATED / "region-ids.json").read_text(encoding="utf-8")))
	rows = {r["old"]: ids[r["key"]] for r in json.loads((CURATED / "region-map.json").read_text(encoding="utf-8"))["countries"]["NL"] if r.get("key")}
	for old, now in (("Caiway 2000 Hendrik-Ido Ambacht en Albrandswaard", "hendrikidoambacht"), ("Caiway 2222 Krimpen a/d Ijssel", "krimpenaandenijssel"),
			("Caiway 4458 Hilvarenbeek", "hilvarenbeek"), ("Caiway 4683 Midden-Holland/Gouda", "middengouda"), ("Caiway 5636 Loenen", "loenen"),
			("Caiway 6227/6228 Maassluis", "maassluis"), ("Caiway 7224 IJsselstein", "ijsselstein"),
			("Caiway 7524 St. Kabeltelevisie Brabant Gelderland", "ossravensteinheumenmalden"), ("Cogas", "twente")):
		assert rows[old] == ids["NL-delta" + now]
