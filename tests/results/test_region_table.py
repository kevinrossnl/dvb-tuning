"""The table of the old region names goes from run to run (scripts/results/region_ids.py map, dvbgen/region_map.py): a run
that can not make it, or has no list of the images, loses no name."""
import importlib.util
import json
from pathlib import Path

import pytest

from dvbgen import networks, region_ids, region_map
from dvbgen.model import CABLE, CableTransponder, Network

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("region_ids_script", ROOT / "scripts" / "results" / "region_ids.py")
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def provider(key, name):
	return Network(key, name, "CHE", 9, [CableTransponder(306000, 6900000)])


@pytest.fixture
def make(tmp_path):
	def run(name, *nets, before=None, image=True, ids=None):
		folder = tmp_path / name
		folder.mkdir()
		(folder / "cables.xml").write_text(networks.write(CABLE, list(nets)))
		if image:
			(folder / "image.xml").write_text(networks.write(CABLE, [provider("CH-one", "ONE")]))
		region_ids.write(str(folder / "cables-regions.json"), list(nets), {n.key: region_ids_of(n) for n in nets}, what="cables.xml")
		previous = [] if before is None else ["--previous-regions", str(tmp_path / before / "cables-regions.json"),
			"--previous-map", str(tmp_path / before / "map.json")]
		code = script.main(["map", *(str(folder / f) for f in ("cables.xml", "cables-regions.json", "map.json")),
			"--old", f"oe-alliance={folder / 'image.xml'}", *previous,
			*([] if ids is None else ["--ids", str(ids)])])
		out = folder / "map.json"
		return code, {r["old"]: r for rows in region_map.check(json.loads(out.read_text()))["countries"].values() for r in rows} \
			if out.exists() else None
	return run


def region_ids_of(net):
	return "ch:cable:" + net.key[3:]


def test_a_run_without_the_table_keeps_the_former_names(make, monkeypatch, capsys):
	make("one", provider("CH-one", "One"))
	_, rows = make("two", provider("CH-one", "One and only"), before="one")
	assert rows["One"]["sources"] == ["own"]
	with monkeypatch.context() as m:
		m.setattr(region_map, "build_cables", lambda *a: 1 / 0)
		assert make("three", provider("CH-one", "One and only"), before="two") == (1, rows)
	assert "the table of the run before stays" in capsys.readouterr().err
	assert make("four", provider("CH-one", "One and only"), before="three") == (0, rows)


def test_without_a_good_table_of_before_a_failure_gives_none(make, monkeypatch):
	make("one", provider("CH-one", "One"))
	monkeypatch.setattr(region_map, "build_cables", lambda *a: 1 / 0)
	assert make("two", provider("CH-one", "One")) == (1, None)
	assert make("three", provider("CH-one", "One"), before="two") == (1, None)


def test_the_rows_of_a_list_that_was_not_downloaded_stay(make):
	_, first = make("one", provider("CH-one", "One"), provider("CH-two", "Two"))
	assert first["ONE"]["sources"] == ["oe-alliance"]
	code, rows = make("two", provider("CH-one", "One"), provider("CH-two", "Zwei"), before="one", image=False)
	assert code == 0 and rows["ONE"] == first["ONE"] and rows["Two"]["sources"] == ["own"]
	# a region that is gone is no target
	assert "ONE" not in make("three", provider("CH-two", "Zwei"), before="two", image=False)[1]


def test_the_name_of_a_provider_that_is_back_leads_to_it_again(make):
	"""A provider left the list and its name went to the scan list of the country. When a source gives the provider again, also under a
	new name, the old name goes to it and not to the scan list."""
	scan = provider("CH-allchannelsscanlist", networks.scan_list_name("CH"))
	assert make("one", scan)[1]["ONE"]["kind"] == "dropped"
	back = provider("CH-one", "One (start frequency)")
	row = make("two", scan, back, before="one", image=False)[1]["ONE"]
	assert (row["kind"], row["new"], row["likely"], row["names"]) == ("1:1", ["ch:cable:one"], "ch:cable:one", [back.name])


def test_the_name_of_a_provider_that_is_back_under_a_new_key_leads_to_it(make, tmp_path):
	scan = provider("CH-allchannelsscanlist", networks.scan_list_name("CH"))
	make("one", scan)
	ids = tmp_path / "ids.json"
	ids.write_text(region_ids.dumps({"about": "", "format": 1, "regions": [
		{"id": "ch:cable:new", "key": "CH-new", "former_keys": ["CH-one"]}]}), encoding="utf-8")
	row = make("two", scan, provider("CH-new", "New"), before="one", image=False, ids=ids)[1]["ONE"]
	assert (row["kind"], row["new"], row["names"]) == ("1:1", ["ch:cable:new"], ["New"])
