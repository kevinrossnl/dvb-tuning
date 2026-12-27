"""NBTC (TH): the stations of digital television from the open data interface
(dvbgen/official/parsers/terrestrial_th_nbtc.py). The sample is made up after the public manual of the interface (only the channels of
station 1.00 are from it): nobody has read a real answer with this parser yet. The key in these tests is a made-up text."""
import json
from collections import Counter

import pytest

from dvbgen.official import feeds as run, fetch as fetching, registry
from dvbgen.official.common import NOT_UNDERSTOOD, Stats
from dvbgen.official.parsers import terrestrial_th_nbtc as nbtc

from official_samples import FakeResponse, data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"th-nbtc": "nbtc-sample.json"}
KEY = "made-up-text-for-the-tests"
HOST = "https://bcstandard.nbtc.go.th"


def mhz(lines, name):
	return sorted({l.values["centre_frequency"] // 1000000 for l in lines if l.name == name})


def test_a_region_per_main_station_with_the_channels_of_its_relays():
	stats = Stats()
	lines = nbtc.parse(data("nbtc-sample.json"), stats)
	assert {(l.network, l.name) for l in lines} == {("TH-bangkok", "Bangkok"), ("TH-madeuphill", "Made Up Hill"), ("TH-station3", "Station 3")}
	assert mhz(lines, "Bangkok") == [514, 562, 594, 626, 634, 658]
	assert mhz(lines, "Made Up Hill") == [522, 530, 546, 570] and mhz(lines, "Station 3") == [474, 690]
	assert all(l.values["bandwidth"] == 0 and l.values["system"] == 1 for l in lines)
	assert stats[NOT_UNDERSTOOD] == 0
	assert [(l.name, l.values["centre_frequency"], l.status) for l in stats.rest] == [("Made Up Hill", 722000000, "implausible")]


@pytest.mark.parametrize("old, new", [('"station_mux1": "27"', '"station_mux1": "x"'), ('"station_mux1": "27"', '"station_mux1": "127"'), ('"2.00"', '"two"')])
def test_a_value_that_can_not_be_read_is_counted(old, new):
	stats, text = Stats(), data("nbtc-sample.json", "r")
	assert old in text and nbtc.parse(text.replace(old, new), stats) and stats[NOT_UNDERSTOOD] == 1


@pytest.mark.parametrize("answer, message", [
	({"responseMessage": {"status": "Failed", "description": "Invalid Token"}}, "key is not accepted"),
	({"responseMessage": {"status": "Failed", "description": "Token Not Found"}}, "key is not accepted"),
	({"responseMessage": {"status": "Failed", "description": KEY}}, "no stations"), ({}, "no stations"), ([], "no stations"),
	({"responseMessage": {"status": "Success"}, "stationDetail": {}}, "no stations"),
	({"responseMessage": {"status": "Success"}, "stationDetail": {"1": {"station_number": "one"}}}, "no channels")])
def test_an_answer_without_stations_is_refused_and_not_repeated(answer, message):
	with pytest.raises(ValueError, match=message) as e:
		nbtc.parse(json.dumps(answer), Counter())
	assert KEY not in str(e.value)


def test_the_channel_plan_of_thailand():
	from dvbgen.official import channelplan
	plan = channelplan.plan_of("TH")
	assert [plan.frequency(c) for c in (21, 26, 48)] == [474000, 514000, 690000] and plan.bandwidth(514000) == channelplan.BANDWIDTH_8MHZ
	assert plan.frequency(49) is None and plan.frequency(5) is None


# ---------------------------------------------------------------- the key

def fetch(tmp_path, monkeypatch, key, answers, name="raw"):
	"""One run with only this source. answers: {URL: bytes}. -> (its entry of the index, [(method, URL, body)], what was printed, the folder)."""
	monkeypatch.setattr(registry, "WORKFLOW", (nbtc.FEED,))
	monkeypatch.delenv("NBTC_API_TOKEN", raising=False)
	if key is not None:
		monkeypatch.setenv("NBTC_API_TOKEN", key)
	asked, said = [], []

	def open_url(request, timeout):
		asked.append((request.get_method(), request.full_url, request.data, dict(request.header_items())))
		answer = answers[request.full_url]
		if isinstance(answer, Exception):
			raise answer
		return FakeResponse(answer)
	index = run.fetch(str(tmp_path / name), fetcher=fetching.Fetcher(open_url=open_url, sleep=lambda s: None), out_print=said.append)
	return index["sources"]["th-nbtc"], asked, "\n".join(said), tmp_path / name


@pytest.mark.parametrize("key", [None, "", "  "])
def test_without_the_key_it_waits_and_nothing_fails(tmp_path, monkeypatch, key):
	entry, asked, said, raw = fetch(tmp_path, monkeypatch, key, {})
	assert asked == [] and "waits for its key" in entry["skipped"] and "NBTC_API_TOKEN" in entry["skipped"]
	assert "waits for its key" in said and "::" not in said
	assert json.loads((raw / run.REQUESTS).read_text())["sources"] == {}  # its week is not used up: asked in the first run with the key
	states = run.export(str(raw), str(tmp_path / "out"), out=lambda s: None)
	assert states == {"terrestrial/th-nbtc.json": "none"}
	assert not (tmp_path / "out" / "refused.txt").exists() and not (tmp_path / "out" / "alerts.txt").exists()


def test_the_key_is_only_in_the_body_of_the_request(tmp_path, monkeypatch):
	entry, asked, said, raw = fetch(tmp_path, monkeypatch, KEY, {f"{HOST}/robots.txt": b"User-agent: *\nDisallow: /private/\n", nbtc.URL: data("nbtc-sample.json")})
	assert [(method, url) for method, url, _, _ in asked] == [("GET", f"{HOST}/robots.txt"), ("POST", nbtc.URL)]
	assert json.loads(asked[1][2]) == {"token": KEY, "station_number": "All"} and asked[0][2] is None
	assert KEY not in "".join(url + str(headers) for _, url, _, headers in asked) and asked[1][3]["Content-type"] == "application/json"
	assert "error" not in entry and entry["bytes"] == len(data("nbtc-sample.json"))
	assert KEY not in said + "".join(p.read_text(encoding="utf-8") for p in raw.iterdir())
	assert run.export(str(raw), str(tmp_path / "out"), out=lambda s: None) == {"terrestrial/th-nbtc.json": "new"}


@pytest.mark.parametrize("answers, message", [
	({f"{HOST}/robots.txt": b"User-agent: *\nDisallow: /dtv_station/\n"}, "robots.txt disallows"),
	({f"{HOST}/robots.txt": OSError("no answer")}, "robots.txt could not be read"),
	({f"{HOST}/robots.txt": b"", nbtc.URL: b'{"token": "' + KEY.encode() + b'"}'}, "repeats the key")])
def test_a_refusal_or_an_answer_with_the_key_is_not_kept(tmp_path, monkeypatch, answers, message):
	entry, _, said, raw = fetch(tmp_path, monkeypatch, KEY, answers)
	assert message in entry["error"] and "::warning::th-nbtc: not fetched" in said and not (raw / nbtc.FEED.raw).exists()
	assert KEY not in said + "".join(p.read_text(encoding="utf-8") for p in raw.iterdir())


def test_only_the_step_that_asks_the_sources_has_the_key():
	import yaml
	from pathlib import Path
	found = []
	for path in sorted((Path(__file__).resolve().parents[2] / ".github" / "workflows").glob("*.yml")):
		doc = yaml.safe_load(path.read_text(encoding="utf-8"))
		for job in doc["jobs"].values():
			for step in job.get("steps", ()):
				if "NBTC_API_TOKEN" in yaml.safe_dump(step):
					found.append((path.name, step))
			assert "NBTC_API_TOKEN" not in yaml.safe_dump({k: v for k, v in job.items() if k != "steps"})
	(name, step), = found
	assert name == "cables-terrestrial-sources.yml" and "sources.py fetch raw" in step["run"]
	assert step["env"]["NBTC_API_TOKEN"] == "${{ secrets.NBTC_API_TOKEN }}" and "NBTC_API_TOKEN" not in step["run"]
