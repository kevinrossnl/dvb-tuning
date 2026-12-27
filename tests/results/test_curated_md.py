"""The readable pages of curated/ (scripts/docs/curated_md.py): up to date, nothing left out, nothing of the data taken as markup."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "docs" / "curated_md.py"
sys.path[:0] = [str(SCRIPT.parent)]

import channel_plans_md as cp  # noqa: E402
import curated_md  # noqa: E402
import markdown_text as md  # noqa: E402

GITHUB_SHOWS = 400 * 1024  # bytes: a longer Markdown file is cut off on GitHub (500 KiB)


@pytest.fixture(scope="module")
def pages():
	return {p.relative_to(ROOT).as_posix(): text for p, text in curated_md.pages().items()}


def test_every_page_is_up_to_date():
	r = subprocess.run([sys.executable, str(SCRIPT), "--check"], capture_output=True, text=True)
	assert r.returncode == 0, r.stderr


def test_every_page_says_what_it_is_made_from_and_is_shown_whole(pages):
	for name, text in pages.items():
		lines = text.splitlines()
		assert lines[0].startswith("# ") and lines[2].startswith("Generated from") and "`scripts/" in lines[2], name
		assert len(text.encode()) < GITHUB_SHOWS, name


def test_every_channel_plan_has_a_page_and_a_row_in_the_overview(pages):
	overview = pages["curated/terrestrial/channel-plans.md"]
	for path in (ROOT / "curated" / "terrestrial").glob("*-channel-plan.json"):
		assert f"curated/terrestrial/{path.stem}.md" in pages and f"]({path.stem}.md)" in overview


def test_a_table_has_the_same_number_of_cells_in_every_row(pages):
	for name, text in pages.items():
		width = None
		for n, line in enumerate(text.splitlines(), 1):
			cells = len(re.findall(r"(?<!\\)\|", line)) if line.startswith("|") else None
			assert width is None or cells is None or cells == width, f"{name}:{n}"
			width = cells


def _plan(tmp_path, cc, **data):
	path = tmp_path / f"{cc.lower()}-channel-plan.json"
	path.write_text(json.dumps({"about": "Somewhere: the channels.", "format": 1, "country": cc, "system": None, "checked": "2026-12-23",
		"sources": {"channels": "https://example.com/plan_(new).pdf"}, **data}), encoding="utf-8")
	return cp.Plan(path)


def test_a_new_country_needs_no_code(tmp_path):
	"""The common structure without a parser of its own (NL has a channel plan and no file like this)."""
	plan = _plan(tmp_path, "NL", planned_note="not built yet", scan_list=[21, 48], areas=[
		{"name": "Aa | <b>*x*</b>", "area": "North", "channels": [21, 30], "multiplexes": {"1": 21}, "planned": [40], "note": "see https://example.org/a_b."},
		{"name": "Bee", "channels": [], "planned": [41]}])
	text = cp.render(plan)
	assert "| Aa \\| &lt;b&gt;\\*x\\*&lt;/b&gt; | 21 (474) | 30 (546) | 40 (626) |" in text
	assert "## North" in text and "## Other areas" in text and "| Bee | 41 (634) |" in text
	assert "[channels](https://example.com/plan_%28new%29.pdf)" in text and "see [example.org](https://example.org/a_b)." in text
	assert "scan channels 21 to 48 (474 to 690 MHz)" in text and "(not built yet)" in text
	assert "40 (626)" not in text.split("## Every channel of this source")[1]  # only planned
	one = cp.render(_plan(tmp_path, "NL", name="All", channels=[21]))
	assert "| 21 | 474 |" in one and "one list for the whole country" in one
	assert "](nl-channel-plan.md)" in cp.render_overview([plan])


@pytest.mark.parametrize("change", [{"power": 5}, {"areas": [{"name": "A", "channels": [21], "power": 5}]},
	{"areas": [{"name": "A", "channels": [21], "sites": [{"name": "s", "B": 21, "power": 5}]}]},
	{"areas": [{"name": "A", "channels": [21, 22], "sites": [{"name": "s", "B": 21}]}]},
	{"areas": [{"name": "A", "channels": [21], "sites": [{"name": "s", "B": 23}]}]}])
def test_what_the_page_can_not_show_is_an_error(tmp_path, change):
	"""An unknown field, a channel that would not be on the page, and a channel the parser does not have."""
	data = {"areas": [{"name": "A", "channels": [21]}], **change}
	with pytest.raises(ValueError, match="nl-channel-plan.json: .*(unknown|not on the page|not in the lines)"):
		cp.render(_plan(tmp_path, "NL", **data))


def test_a_country_without_a_raster_is_an_error(tmp_path):
	with pytest.raises(ValueError):
		_plan(tmp_path, "TD", name="All", channels=[21])


def test_the_page_knows_the_fields_of_the_schema():
	schema = json.loads((ROOT / "schemas" / "channel-plan.schema.json").read_text(encoding="utf-8"))["$defs"]
	assert set(schema["common"]["properties"]) == cp.FIELDS and set(schema["area"]["properties"]) == cp.AREA_FIELDS
	assert set(schema["site"]["properties"]) == cp.SITE_FIELDS
	access = json.loads((ROOT / "schemas" / "operators.schema.json").read_text(encoding="utf-8"))
	pages = access["properties"]["countries"]["additionalProperties"]["items"]["properties"]["pages"]["items"]["properties"]
	assert list(curated_md.ACCESS) == pages["access"]["enum"]


def test_the_frequency_is_that_of_the_country(pages):
	assert "| 24 | 533 |" in pages["curated/terrestrial/tw-channel-plan.md"]  # 6 MHz channels
	assert "14 (473)" in pages["curated/terrestrial/co-channel-plan.md"] and "5 (178)" in pages["curated/terrestrial/na-channel-plan.md"]
	assert "35 (586.166)" in pages["curated/terrestrial/fr-channel-plan.md"]
	italy = pages["curated/terrestrial/it-channel-plan.md"]
	assert "29 (538), only in Asti" in italy and "28 (530), planned" in italy


def test_the_old_names_in_words(pages):
	text = pages["curated/terrestrial/region-map.md"]
	assert "split: take the one you live in" in text and "(the most likely one)" in text and "gone: take the list of the whole country" in text
	for folder in ("cables", "terrestrial"):
		text = pages[f"curated/{folder}/region-map.md"]
		for rows in curated_md.read(folder, "region-map.json")["countries"].values():
			for r in rows:
				assert f"| {md.esc(r['old'])} | " in text and f"`{r['likely']}`" in text


def test_every_provider_and_page_is_on_the_page(pages):
	for folder in ("cables", "terrestrial"):
		text, data = pages[f"curated/{folder}/operators.md"], curated_md.read(folder, "operators.json")
		for entries in data["countries"].values():
			for e in entries:
				assert f"- **{md.esc(e['name'])}**: " in text and f"`{e['key']}`" in text
				assert all(md.link(md.host(p["url"]), p["url"]) in text for p in e["pages"])
		assert all(f"| `{key}` | " in text for key in data.get("not_listed", {}))


def test_the_page_of_a_plan_that_is_gone_is_stale(tmp_path, monkeypatch):
	shutil.copytree(ROOT / "curated" / "terrestrial", tmp_path / "terrestrial")
	(tmp_path / "terrestrial" / "zz-channel-plan.md").write_text("old")
	monkeypatch.setattr(curated_md, "CURATED", tmp_path)
	made = {p: "" for p in (tmp_path / "terrestrial").glob("*-channel-plan.md") if p.name != "zz-channel-plan.md"}
	assert [p.name for p in curated_md.left_over(made)] == ["zz-channel-plan.md"]


def test_text_of_the_data_is_no_markup():
	assert md.esc("a|b <i>*c*</i> [d](e) `f` _g_\nh") == "a\\|b &lt;i&gt;\\*c\\*&lt;/i&gt; \\[d\\](e) \\`f\\` \\_g\\_ h"
	assert md.link("x]", "javascript:alert(1)") == "x\\]" and md.link("x", "https://e.org/a b|c") == "[x](https://e.org/a%20b%7Cc)"
	assert md.prose("on 2026-12-23, see https://e.org/x_y).") == "on 2026\u201112\u201123, see [e.org](https://e.org/x_y))."
	assert md.anchor("Valle d'Aosta") == "valle-daosta" and md.table(["a", "b"], [["1", ""]]) == ["| a |", "|---|", "| 1 |"]
