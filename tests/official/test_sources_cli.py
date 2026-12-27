"""scripts/cables-terrestrial/sources.py in process: export, summary, unpack, baseline and compare on the
trimmed copies of the official sources (the fetch itself is tested in test_cables_terrestrial_sources.py)."""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from official_samples import raw_dir  # noqa: E402

spec = importlib.util.spec_from_file_location("ct_sources", ROOT / "scripts" / "cables-terrestrial" / "sources.py")
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)


def test_export_summary_unpack_baseline_and_compare(tmp_path, monkeypatch, capsys):
	raw = raw_dir(tmp_path / "a", monkeypatch)
	out = tmp_path / "out"
	assert cli.main(["export", raw, str(out), "--baseline", str(tmp_path / "no-baseline.json")]) == 0
	assert (out / "cables-terrestrial-feeds.zip").exists() and (out / "index.json").exists()
	capsys.readouterr()
	assert cli.main(["summary", str(out / "index.json")]) == 0
	table = capsys.readouterr().out
	assert table.startswith("| Feed | State | Networks | Lines | Note |") and "terrestrial/se-teracom.json" in table
	unpacked = tmp_path / "unpacked"
	assert cli.main(["unpack", str(out / "cables-terrestrial-feeds.zip"), str(unpacked)]) == 0
	assert "cable/terrestrial feeds" in capsys.readouterr().out and list(unpacked.rglob("*.json"))
	assert cli.main(["unpack", "-", str(tmp_path / "none")]) == 0 and capsys.readouterr().out.startswith("0 ")
	baseline = tmp_path / "baseline.json"
	assert cli.main(["baseline", str(unpacked), "--out", str(baseline)]) == 0
	assert json.loads(baseline.read_text())
	cables = tmp_path / "cables.xml"
	cables.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<cables>\n\t<cable name="Telenet" flags="9" countrycode="BEL">\n'
		'\t\t<transponder frequency="306000" symbol_rate="6875000" fec_inner="0" modulation="5" />\n\t</cable>\n</cables>\n')
	assert cli.main(["compare", str(unpacked), "--cables", str(cables), "--label", "test lists"]) == 0
	assert "test lists" in capsys.readouterr().out


def test_wrong_usage(capsys):
	assert cli.main([]) == 2 and cli.main(["other"]) == 2
