"""The changes files the receivers read stay small however much changed (metadata/<type>-changes.json, at most
dvbgen/changes.py RECEIVER_MAX_BYTES, far below the 256 KB the receivers read); every line is in
<type>-changes-full.json. The receiver tool and the plugin read the small form."""
import json
import sys
from pathlib import Path

from dvbgen import changes, history, network_changes as netchanges, published
from dvbgen.model import CABLE, TERRESTRIAL

ROOT = Path(__file__).resolve().parents[2]
LIMIT = 200 * 1024  # the bound of this test; the receivers stop at 256 KB
LONG = "x" * 300  # longer than anything a receiver shows of a line


def satellites_worst(n=3000, lines=60):
	sats = [{"position": i, "name": f"{i / 10:.1f}E Satellite with a long name " + "n" * 80, "status": "changed",
		"new": lines, "removed": 0, "changed": 0, "lines": [f"New: {10700 + j} H (DVB-S2, 27500) {LONG}" for j in range(lines)],
		"sources": [f"source{k}" for k in range(12)]} for i in range(n)]
	return {"format": 1, "generated": "2026-12-19 06:00 UTC", "old_created": "a", "new_created": "b",
		"summary": f"{n} satellites changed", "first_version": False,
		"counts": {"satellites": n, "new_transponders": n * lines, "removed_transponders": 0, "changed_transponders": 0,
			"new_satellites": 0, "removed_satellites": 0, "renamed_satellites": 0}, "satellites": sats, "kept": 0,
		"remove_after_days": 3}


def networks_worst(delivery, n=6000, lines=40):
	nets = [{"key": f"CZ-region{i}", "name": f"Region {i} " + "r" * 120, "status": "new", "new": lines, "removed": 0,
		"changed": 0, "lines": [f"New: {474 + j} MHz {LONG}" for j in range(lines)]} for i in range(n)]
	return {"format": 1, "delivery": delivery, "file": netchanges.FILES[delivery], "generated": "2026-12-19 06:00 UTC",
		"summary": f"{n} regions changed", "first_version": False,
		"counts": {"networks": n, "new_networks": n, "removed_networks": 0, "new_transponders": n * lines,
			"removed_transponders": 0, "changed_transponders": 0}, "networks": nets}


def write_worst(out):
	out.mkdir(exist_ok=True)
	files = {"satellites-changes.json": satellites_worst(), "cables-changes.json": networks_worst(CABLE),
		"terrestrial-changes.json": networks_worst(TERRESTRIAL)}
	for name, data in files.items():
		(out / name).write_text(json.dumps(data))
	return files


def test_every_changes_file_for_the_receivers_stays_below_200_kb_and_the_full_file_has_every_line(tmp_path):
	out = tmp_path / "out"
	files = write_worst(out)
	assert all(len(json.dumps(d)) > 1024 * 1024 for d in files.values())  # the worst case is really large
	changes.keep_last_run(str(out), None)
	for name, full in files.items():
		small = json.loads((out / name).read_text())
		assert (out / name).stat().st_size < LIMIT
		assert (out / name).stat().st_size <= changes.RECEIVER_MAX_BYTES
		key = "satellites" if name.startswith("satellites") else "networks"
		assert small["counts"] == full["counts"] and small["summary"] == full["summary"]  # the counts always stay
		assert small["checked"] == small["generated"] == full["generated"]
		assert 0 < len(small[key]) <= changes.RECEIVER_MAX_ITEMS
		assert small["not_listed"] == len(full[key]) - len(small[key])
		assert small["full_file"] == "metadata/" + name.replace(".json", "-full.json")
		assert all(len(i["lines"]) <= changes.MAX_LINES and all(len(l) <= changes.RECEIVER_MAX_TEXT for l in i["lines"])
			for i in small[key])
		first = small[key][0]
		assert first["more_lines"] == len(full[key][0]["lines"]) - len(first["lines"])
		whole = json.loads((out / name.replace(".json", "-full.json")).read_text())
		assert whole[key] == full[key] and "not_listed" not in whole and "full_file" not in whole
	# the check of the results folder refuses a receivers' file that is too large
	big = out / "metadata"
	big.mkdir()
	(big / "terrestrial-changes.json").write_text(json.dumps(files["terrestrial-changes.json"]))
	found = published.check_receiver_changes(str(out))
	assert len(found) == 1 and "terrestrial-changes.json" in found[0].text


def test_a_small_change_is_listed_whole():
	full = networks_worst(CABLE, n=3, lines=5)
	for net in full["networks"]:
		net["name"], net["lines"] = net["name"][:20], [l[:30] for l in net["lines"]]
	small = changes.for_receivers(full, "cables-changes.json")
	assert small["networks"] == full["networks"] and small["not_listed"] == 0
	assert small["full_file"] == "metadata/cables-changes-full.json"


def test_a_run_without_changes_keeps_the_full_file_of_before_and_a_branch_without_one(tmp_path):
	out, previous = tmp_path / "out", tmp_path / "open"
	out.mkdir()
	previous.mkdir()
	before = networks_worst(TERRESTRIAL, n=2500, lines=3)
	before["checked"] = before["generated"]
	# the branch before this change: only the large terrestrial-changes.json (as on 19-12-2026, 472 KB)
	(previous / "previous-terrestrial-changes.json").write_text(json.dumps(before))
	none = dict(networks_worst(TERRESTRIAL, n=0), generated="2026-12-19 12:00 UTC", summary="No changes.")
	none["counts"] = {k: 0 for k in none["counts"]}
	(out / "terrestrial-changes.json").write_text(json.dumps(none))
	assert changes.keep_last_run(str(out), str(previous)) == {"terrestrial-changes.json": False}
	small = json.loads((out / "terrestrial-changes.json").read_text())
	whole = json.loads((out / "terrestrial-changes-full.json").read_text())
	assert (out / "terrestrial-changes.json").stat().st_size < LIMIT
	assert small["generated"] == before["generated"] and small["checked"] == "2026-12-19 12:00 UTC"
	assert len(whole["networks"]) == 2500 and small["not_listed"] == 2500 - len(small["networks"])
	# the next run reads the full file of before, not the extract
	(previous / "previous-terrestrial-changes-full.json").write_text(json.dumps(whole))
	(previous / "previous-terrestrial-changes.json").write_text(json.dumps(small))
	(out / "terrestrial-changes.json").write_text(json.dumps(dict(none, generated="2026-12-19 18:00 UTC")))
	changes.keep_last_run(str(out), str(previous))
	assert len(json.loads((out / "terrestrial-changes-full.json").read_text())["networks"]) == 2500


def _client():
	for p in (ROOT / "clients" / "common", ROOT / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate"):
		if str(p) not in sys.path:
			sys.path.insert(0, str(p))
	import channel_lists_update as tool
	import changes as plugin_changes
	return tool, plugin_changes


def test_the_receiver_tool_and_the_plugin_read_the_small_form(tmp_path):
	tool, plugin_changes = _client()
	out = tmp_path / "out"
	files = write_worst(out)
	changes.keep_last_run(str(out), None)
	for name in files:
		assert (out / name).stat().st_size < min(tool.CHANGES_MAX_BYTES, plugin_changes.MAX_BYTES)
	# terrestrial (and cable): the receiver tool keeps counts, the listed networks and how many are not listed
	data = tool.this_run(json.loads((out / "terrestrial-changes.json").read_text()))
	c = tool.repository_changes(data)
	assert c["transponders_added"] == 6000 * 40 and len(c["networks"]) == len(data["networks"])
	assert c["not_listed"] == 6000 - len(data["networks"])
	lines = plugin_changes.network_details({"terrestrial": {"installed_sha": "x", "changes": c}})
	assert lines[0] == "terrestrial.xml: 240000 transponders added, 0 removed"
	assert lines[-1] == "  and %d more" % c["not_listed"]
	# satellites: the plugin's changes.json
	parsed = plugin_changes.parse((out / "satellites-changes.json").read_bytes())
	assert parsed["counts"]["new_transponders"] == 3000 * 60 and parsed["not_listed"] == 3000 - len(parsed["satellites"])
	assert plugin_changes.has_changes(parsed)
	assert plugin_changes.details(parsed)[-1] == "and %d more" % parsed["not_listed"]
	# a kept change (checked later than generated): the file just installed changed nothing, nothing more either
	kept = tool.this_run(dict(json.loads((out / "terrestrial-changes.json").read_text()), checked="2026-12-20 06:00 UTC"))
	assert kept["networks"] == [] and kept["not_listed"] == 0 and tool.repository_changes(kept)["not_listed"] == 0
	assert plugin_changes.network_details({"terrestrial": {"installed_sha": "x", "changes": tool.repository_changes(kept)}}) == []
	# a file of before without "not_listed": nothing more is said
	old = {"generated": "2026-12-13", "counts": {"networks": 1, "new_transponders": 1}, "networks": [{"name": "A", "lines": ["New: 474 MHz"]}]}
	assert tool.repository_changes(old)["not_listed"] == 0
	assert plugin_changes.parse(json.dumps({"summary": "x", "satellites": []}))["not_listed"] == 0


def test_changes_md_lists_at_most_100_networks_and_satellites():
	entries = [{"key": f"CZ-r{i}", "name": f"R{i}", "status": "new", "new": ["474 MHz"], "removed": [], "changed": [],
		"transponders": 1} for i in range(150)]
	md = netchanges.markdown(entries, TERRESTRIAL)
	assert md.count("\n### ") == netchanges.MAX_NETWORKS_MD
	assert "And 50 regions more with 50 changed transponders: every line with its reason is in `metadata/terrestrial-changes-full.json`" in md
	sats = [{"position": i, "name": f"S{i}", "status": "changed", "new": ["10700 H"], "removed": [], "changed": [],
		"sources": {}} for i in range(120)]
	md = changes.markdown(sats)
	assert md.count("\n### ") == changes.MAX_SATELLITES_MD
	assert "And 20 satellites more with 20 changed transponders" in md


def test_the_history_reads_the_full_files():
	assert "metadata/terrestrial-changes-full.json" in history.PATHS
