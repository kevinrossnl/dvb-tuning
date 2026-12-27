"""dvbgen/attribution.py: docs/sources/attribution.md (every source with URL, licence or terms and attribution) and SOURCES.md of
the results branch (the same with the date each source was last read)."""
import json
import os
import subprocess
import sys
from pathlib import Path

from dvbgen import attribution, feed, networks, per_source as persource
from dvbgen.official import registry
from dvbgen.official import network_feed

ROOT = Path(__file__).resolve().parents[2]


def test_docs_sources_is_current():
	r = subprocess.run([sys.executable, "-m", "dvbgen", "attribution", "docs", "--check"], cwd=ROOT,
		capture_output=True, text=True)
	assert r.returncode == 0, r.stderr  # python3 -m dvbgen attribution docs writes it again


def test_every_source_is_listed_with_url_terms_and_attribution():
	text = (ROOT / "docs" / "sources" / "attribution.md").read_text()
	pages = attribution.docs_pages()
	for s in registry.SOURCES:
		found = [(page, line) for page, body in pages.items() for line in body.splitlines() if f"`{s.feed}`" in line]
		assert len(found) == 1, s.feed  # on one page, once
		page, row = found[0]
		assert page == f"attribution-{s.delivery}.md"
		assert s.page in row and s.terms.replace("|", "\\|") in row and s.attribution in row
	for name in ("settings-openpli-community", "lyngsat", "kingofsat", "sat-si"):
		assert persource.SOURCES[name].licence in text
	assert "CC BY-NC 4.0" in text and "gitlab.openpli.org/openpli/hanssettings" in text
	assert "(GPL-2.0-or-later)](https://www.gnu.org/licenses/old-licenses/gpl-2.0.html), which fits the GPL-2.0 of dtv-scan-tables" in text
	assert "oe-alliance-tuxbox-common" not in text and "tuxbox-xml" not in text  # not read any more


def test_docs_check_sees_an_old_page_of_the_official_sources(tmp_path):
	run = [sys.executable, "-m", "dvbgen", "attribution", "docs", str(tmp_path / "attribution.md")]
	assert subprocess.run(run, cwd=ROOT, capture_output=True).returncode == 0
	assert {p.name for p in tmp_path.iterdir()} == set(attribution.docs_pages())
	assert subprocess.run(run + ["--check"], cwd=ROOT, capture_output=True).returncode == 0
	(tmp_path / "attribution-cable.md").write_text("old")
	r = subprocess.run(run + ["--check"], cwd=ROOT, capture_output=True, text=True)
	assert r.returncode == 1 and "attribution-cable.md is not current" in r.stderr


def test_dtv_scan_tables_licence_is_the_one_of_the_generator():
	assert attribution.DTV_SCAN_TABLES_LICENCE == networks.SOURCES["dtv-scan-tables"][1]


def test_public_texts_name_no_private_repository():
	for path in ("docs/sources/attribution.md", *(f"docs/sources/{p}" for p in attribution.OFFICIAL_PAGES), "DATA-LICENSE"):
		text = (ROOT / path).read_text().lower().split("creative commons legal code")[0]
		assert "private" not in text.replace("privately", "").replace("private reporting", ""), path


def test_results_file_has_the_dates_of_the_run(tmp_path):
	open_dir, feeds, out = tmp_path / "open", tmp_path / "feeds", tmp_path / "out"
	(open_dir / "settings").mkdir(parents=True)
	(open_dir / "positions").mkdir()
	(open_dir / "official").mkdir()
	(feeds / "terrestrial").mkdir(parents=True)
	out.mkdir()
	(open_dir / "index.json").write_text(json.dumps({"created": "2026-12-17T04:00:00+00:00"}))
	(open_dir / "dtv-scan-tables").mkdir()
	(open_dir / "settings" / "openpli-community.json").write_text(json.dumps({"maker": "openpli-community", "fetched": "2026-12-16T10:00:00+00:00",
		"date": "2026-12-15T09:00:00Z"}))
	(open_dir / "positions" / "index.json").write_text(json.dumps({"itu": {"fetched": "2026-12-01T00:00:00+00:00"},
		"celestrak": {"error": "not downloaded"}}))
	(open_dir / "official" / "index.json").write_text(json.dumps({"sources": {"FI": {"date": "2026-12-14T03:00:00+00:00"}, "ES": {}}}))
	feed.write(str(feeds / "lyngsat.json"), [], "lyngsat", "2026-12-14", source_fetched="2026-12-14T18:14:11Z")
	network_feed.write(str(feeds / "terrestrial" / "gb-ofcom.json"), [], "gb-ofcom", "terrestrial", "2026-12-17",
		source_fetched="2026-12-17T17:32:53Z")
	network_feed.write(str(feeds / "terrestrial" / "es-mtdfp.json"), [], "es-mtdfp", "terrestrial", "2026-12-16",
		source_fetched="2026-12-15T23:45:00Z")
	r = subprocess.run([sys.executable, "-m", "dvbgen", "attribution", "results", str(out), "--open", str(open_dir),
		"--feeds", str(feeds), "--run", "2026-12-17"], cwd=ROOT, capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	text = (out / "SOURCES.md").read_text()
	rows = {line.split(" | ")[0][2:]: line for line in text.splitlines() if line.startswith("| ")}
	none = f" | {attribution.NO_FILE} |"
	assert rows["tvheadend, dtv-scan-tables"].endswith("| 2026-12-17" + none)
	assert rows["HansSettings (channel list)"].endswith("| 2026-12-16 (last change 2026-12-15)" + none)
	assert rows["LyngSat feed"].endswith("| 2026-12-14" + none)
	assert rows["KingOfSat feed"].endswith("| not read in this run" + none)
	ofcom = next(v for k, v in rows.items() if k.startswith("Ofcom, television"))
	assert ofcom.endswith("| 2026-12-17" + none) and "Contains Ofcom data (c) Ofcom" in ofcom
	assert rows["Traficom (FI)"].endswith("| 2026-12-14 |")
	assert rows["MTDFP (ES)"].endswith("| 2026-12-15 |")  # the check read the feed of the workflow
	assert next(v for k, v in rows.items() if k.startswith("ITU")).endswith("| 2026-12-01 |")
	assert next(v for k, v in rows.items() if k.startswith("CelesTrak")).endswith("| not read in this run |")
	assert "Every source of this run (2026-12-17)" in text
	assert attribution.DOCS.replace(os.sep, "/").endswith("docs/sources/attribution.md")


def test_output_licence_is_gpl_2_or_later(tmp_path):
	"""The output is GPL-2.0-or-later, not "GPL-2.0" alone: in the docs, DATA-LICENSE, the README of the repository,
	and the LICENSE of the results branch (its front page: test_compare.py)."""
	assert attribution.OUTPUT_SPDX == "GPL-2.0-or-later"
	for path in ("docs/sources/attribution.md", "DATA-LICENSE", "README.md", "docs/data/services.md",
			"docs/how-it-works/per-source-files.md"):
		assert "or later" in (ROOT / path).read_text() or "or-later" in (ROOT / path).read_text(), path
	assert "or any later version" in (ROOT / "DATA-LICENSE").read_text()
	out = tmp_path / "out"
	out.mkdir()
	r = subprocess.run([sys.executable, "-m", "dvbgen", "attribution", "results", str(out),
		"--open", str(tmp_path / "none"), "--feeds", str(tmp_path / "none"), "--run", "2026-12-17", "--licence", str(ROOT / "LICENSE")], cwd=ROOT,
		capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	text = (out / "LICENSE").read_text()
	assert text.startswith("SPDX-License-Identifier: GPL-2.0-or-later\n")
	assert "either version 2 of the License, or (at your option) any later version" in text.split("GNU GENERAL")[0]
	assert text.endswith((ROOT / "LICENSE").read_text())


def test_sources_md_names_the_file_of_every_source_in_sources(tmp_path):
	"""SOURCES.md of the results branch has a column "File": every file of sources/ is named there once, a source
	without a file says so."""
	out = tmp_path / "out"
	for f in ("terrestrial/dtv-scan-tables.xml", "cables/dtv-scan-tables.xml", "satellites/lyngsat.xml", "cables/at-magenta.xml"):
		(out / "sources" / f).parent.mkdir(parents=True, exist_ok=True)
		(out / "sources" / f).write_text("<x/>")
	r = subprocess.run([sys.executable, "-m", "dvbgen", "attribution", "results", str(out), "--open", str(tmp_path / "none"),
		"--feeds", str(tmp_path / "none"), "--run", "2026-12-18"], cwd=ROOT, capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	text = (out / "SOURCES.md").read_text()
	rows = {line.split(" | ")[0][2:]: line for line in text.splitlines() if line.startswith("| ")}
	assert rows["tvheadend, dtv-scan-tables"].endswith("| `sources/cables/dtv-scan-tables.xml`, `sources/terrestrial/dtv-scan-tables.xml` |")
	assert rows["LyngSat feed"].endswith("| `sources/satellites/lyngsat.xml` |")
	assert next(v for k, v in rows.items() if k.startswith("Magenta")).endswith("| `sources/cables/at-magenta.xml` |")
	assert next(v for k, v in rows.items() if k.startswith("VOO")).endswith(f"| {attribution.NO_FILE} |")
	assert not next(v for k, v in rows.items() if k.startswith("ITU")).endswith(f"| {attribution.NO_FILE} |")  # checks: no column
	from dvbgen import published
	assert published.check_sources(str(out)) == []
	(out / "sources" / "terrestrial" / "unknown.xml").write_text("<x/>")
	assert [f.text for f in published.check_sources(str(out))] == ["sources/terrestrial/unknown.xml: not named in SOURCES.md"]
