"""Channel lists (settings) as open sources: scripts/satellites/fetch_settings.py, the lamedb of a channel list, and
scripts/results/compare.sh with settings-<maker> sources (weights, left out, not fetched, not in the receiver group)."""
import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path

from dvbgen import __main__ as cli
from dvbgen.formats import satxml
from dvbgen.sources import lamedb
from dvbgen import feed
from dvbgen.sources import satxml_source

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "tests" / "data"

# A channel list lamedb (v4): transponders, then services and the end; only the transponders are read.
CHANNEL_LIST = """eDVB services /4/
transponders
00c00000:0441:0001
	s 11493750:22000000:0:4:192:2:0:1:2:0:2
/
00c00000:0445:0001
	s 12603500:22000000:1:4:192:2:0
/
00eb0000:0c8a:0003
	s 11914500:27500000:0:3:235:2:0
/
end
services
2b66:00c00000:0441:0001:1:0
Das Erste HD
p:ARD,c:000065,c:010066,f:01
2b67:00c00000:0441:0001:1:0
ZDF HD
p:ZDF
end
Have a lot of bugs!
"""


def load_fetch():
	spec = importlib.util.spec_from_file_location("fetch_settings", ROOT / "scripts" / "satellites" / "fetch_settings.py")
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def test_channel_list_lamedb_reads_only_the_transponders(tmp_path):
	f = tmp_path / "openpli-community.lamedb"
	f.write_text(CHANNEL_LIST)
	o = lamedb.observations(str(f), "settings-openpli-community")
	assert sorted((x.position, x.transponder.frequency) for x in o) == [(192, 11493750), (192, 12603500), (235, 11914500)]
	assert {x.source for x in o} == {"settings-openpli-community"}


def test_fetch_writes_the_lamedb_and_its_date(tmp_path):
	fs = load_fetch()

	def getter(url, limit=fs.MAX_BYTES):
		if "commits" in url:
			if "gitlab" in url:
				return json.dumps([{"short_id": "f5c0103e", "committed_date": "2026-12-04T18:46:55.000+00:00"}]).encode()
			return json.dumps([{"sha": "21d4b1d0123", "commit": {"committer": {"date": "2026-12-03T20:24:41Z"}}}]).encode()
		return CHANNEL_LIST.encode()

	assert fs.main([str(tmp_path)], getter) == 0
	for maker in fs.SETTINGS:
		assert (tmp_path / "settings" / (maker + ".lamedb")).read_text() == CHANNEL_LIST
		meta = json.loads((tmp_path / "settings" / (maker + ".json")).read_text())
		assert meta["maker"] == maker and meta["date"] and meta["commit"] and "error" not in meta
	assert json.loads((tmp_path / "settings" / "openpli-community.json").read_text())["commit"] == "f5c0103e"


def test_fetch_failure_is_noted_not_an_error(tmp_path):
	fs = load_fetch()

	def getter(url, limit=fs.MAX_BYTES):
		if "commits" in url:
			return b"[]"
		return b"<html>not a lamedb</html>"

	assert fs.main([str(tmp_path)], getter) == 0
	for maker in ("openpli-community",):
		meta = json.loads((tmp_path / "settings" / (maker + ".json")).read_text())
		assert meta["error"]
		assert not (tmp_path / "settings" / (maker + ".lamedb")).exists()


def workdir(tmp_path, makers=("openpli-community", "othermaker"), failed=()):
	work = tmp_path / "work"
	work.mkdir(parents=True)
	shutil.copytree(ROOT / "scripts", work / "scripts", ignore=shutil.ignore_patterns("__pycache__"))  # compare.sh and its helpers
	shutil.copytree(ROOT / "dvbgen", work / "dvbgen")
	plugin = work / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate"
	plugin.mkdir(parents=True)
	shutil.copy(ROOT / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate" / "countries.py", plugin)  # dvbgen/countries.py reads it
	o = work / "open"
	o.mkdir(parents=True)
	(o / "settings").mkdir()
	for m in makers:
		(o / "settings" / (m + ".lamedb")).write_text(CHANNEL_LIST)
		(o / "settings" / (m + ".json")).write_text(json.dumps({"maker": m, "url": "u", "commit": "abc1234", "date": "2026-12-04T18:46:55Z"}))
	for m in failed:
		(o / "settings" / (m + ".json")).write_text(json.dumps({"maker": m, "url": "u", "error": "HTTP Error 404"}))
	(work / "inputs" / "feeds").mkdir(parents=True)
	feed.write(str(work / "inputs" / "feeds" / "lyngsat.json"), satxml_source.observations(str(DATA / "oe-alliance-satellites.xml"), "lyngsat"), "lyngsat", "2026-12-12")
	return work


def run(work, **env):
	r = subprocess.run(["sh", "scripts/results/compare.sh", "open", "out"], cwd=work, capture_output=True, text=True,
		env=dict(os.environ, **env))
	assert r.returncode == 0, r.stderr
	return "\n".join((work / "out" / "reports" / f"{page}.md").read_text() for page in ("satellites", "run"))


def test_compare_uses_the_default_list_and_leaves_other_lists_out(tmp_path):
	report = run(workdir(tmp_path))
	assert "| settings-openpli-community |" in report and "| settings-othermaker |" not in report
	assert "- channel list settings-openpli-community: 2026-12-04, commit abc1234 (weight 1.5)" in report
	assert "- channel list settings-othermaker: not used (weight 0)" in report


def test_compare_weights_come_from_the_variables(tmp_path):
	report = run(workdir(tmp_path), SETTINGS_WEIGHT_OPENPLI_COMMUNITY="0", SETTINGS_WEIGHT_OTHERMAKER="1.5")
	assert "| settings-othermaker |" in report and "| settings-openpli-community |" not in report
	assert "- channel list settings-othermaker: 2026-12-04, commit abc1234 (weight 1.5)" in report


def test_compare_notes_a_list_that_was_not_fetched(tmp_path):
	report = run(workdir(tmp_path, makers=("openpli-community",), failed=("othermaker",)))
	assert "- channel list settings-othermaker: not fetched (HTTP Error 404)" in report
	assert "| settings-openpli-community |" in report


def test_compare_without_any_channel_list(tmp_path):
	work = workdir(tmp_path, makers=())
	shutil.rmtree(work / "open" / "settings")
	report = run(work)
	assert "settings-" not in report


def test_channel_lists_are_not_in_the_receiver_group(tmp_path):
	"""Two channel lists against one list: as separate sources they outvote it (1.5 + 1.5 against 1.5); as one
	group (like receivers) they would only tie."""
	sats = [s for s in satxml.read(str(DATA / "oe-alliance-satellites.xml")) if s.position == 192]
	tp = next(t for t in sats[0].transponders if t.is_id is None and t.t2mi_plp_id is None)
	other_sr = tp.symbol_rate + 5000000
	line = f"\ts {tp.frequency}:{other_sr}:{tp.polarization}:{tp.fec_inner}:192:2:0:{tp.system}:{tp.modulation}:0:2\n"
	lists = []
	for m in ("a", "b"):
		f = tmp_path / f"{m}.lamedb"
		f.write_text("eDVB services /4/\ntransponders\n00c00000:0001:0001\n" + line + "/\nend\n")
		lists.append(f"lamedb:settings-{m}={f}:1.5")
	out = tmp_path / "out.xml"
	args = ["combine", "--source", f"list-a={DATA / 'oe-alliance-satellites.xml'}:1.5", "--min-sources", "1",
		"--out", str(out), "--report", str(tmp_path / "r.md")]
	for s in lists:
		args += ["--source", s]
	assert cli.main(args) == 0
	got = [t for s in satxml.read(str(out)) if s.position == 192 for t in s.transponders
		if abs(t.frequency - tp.frequency) <= 2000 and t.polarization == tp.polarization and t.is_id is None and t.t2mi_plp_id is None]
	assert got and got[0].symbol_rate == other_sr


def test_the_channel_list_has_a_neutral_source_name():
	"""The key of a channel list names the list's place, not a person: it is the file name of the per-source file
	(sources/satellites/settings-<maker>.xml), the source in the provenance and the weight variable."""
	fs = load_fetch()
	assert set(fs.SETTINGS) == {"openpli-community"}
	compare = (ROOT / "scripts" / "results" / "compare.sh").read_text()
	assert 'openpli-community) echo "${SETTINGS_WEIGHT_OPENPLI_COMMUNITY:-1.5}"' in compare
