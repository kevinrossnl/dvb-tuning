"""Artifacts of a public repository can be downloaded by anyone: an artifact carries derived data only (feeds, the
position reference, the output, the report), never a downloaded file of a third party (a raw official list, the ITU
workbook, the open lists with the channel list's lamedb, a fetched page). For debugging the downloaded files of the
cable and terrestrial sources are described by their size and SHA-256 (out/fetch-index.json), not uploaded."""
import json
import re
from pathlib import Path

import yaml

from dvbgen.official import feeds as run
from dvbgen.official import registry

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"

# Every artifact of every workflow and the folders it may upload (all of them hold derived data only).
ALLOWED = {
	("cables-terrestrial-sources.yml", "cables-terrestrial-feeds"): {"out/"},
	("results.yml", "caches"): {"/tmp/caches/"},
	("results.yml", "results"): {"out/"},
	("results.yml", "publish"): {"out/", "state/", "published-code/out/", "published-code/state/"},
	("results.yml", "results-dev"): {"out/", "approval/"},
	("satellites-operators.yml", "caches"): {"/tmp/caches/"},
	("satellites-operators.yml", "proposal"): {"proposal/"},
	("site.yml", "site"): {"_site/"},
	("site.yml", "github-pages"): {"_site/"},  # the same folder for GitHub Pages, only with PAGES_ENABLED
	("tests.yml", "tests-${{ matrix.python }}-${{ matrix.part }}"): {"tests-part.json"},  # which tests a part ran
	("tests.yml", "coverage-data-${{ matrix.part }}"): {"coverage-part-${{ matrix.part }}.data"},
	("tests.yml", "coverage-html"): {"coverage-html/"},
	("tests.yml", "coverage-total"): {"coverage-total.json"},
	("tests.yml", "coverage-xml"): {"coverage.xml"},  # the coverage report for the SonarQube Cloud analysis (job sonar)  # the total of a main run, the baseline of the next runs  # the code coverage report of the unit tests  # the website, built from the results and history branches
}
# What may be written into /tmp/caches (derived lists, saved in the cache branch).
CACHES = {"positions-reference.json", "sec-fleets.json", "operators-missing.json"}
# Folders and files that hold downloaded files of third parties.
RAW_FOLDERS = ("raw", "raw-cache", "open", "sources-cache", "/tmp/tv")
RAW_NAMES = {"itu.xlsx", "lamedb", "lamedb5", "celestrak-geo.json", "open-sources.zip", "positions-sources.zip",
	"official-sources.zip", "script-pages.json"} | {s.raw for s in registry.WORKFLOW}


def uploads():
	for path in sorted(WORKFLOWS.glob("*.yml")):
		wf = yaml.safe_load(path.read_text())
		for job in wf["jobs"].values():
			for s in job.get("steps", []):
				if s.get("uses", "").startswith("actions/upload-artifact@"):
					paths = [p.strip() for p in str(s["with"]["path"]).splitlines() if p.strip()]
					yield path.name, s["with"]["name"], paths
				elif s.get("uses", "").startswith("actions/upload-pages-artifact@"):
					yield path.name, "github-pages", [s["with"]["path"]]


def raw_path(p):
	p = p.rstrip("/")
	top = p.split("/")[0] if not p.startswith("/") else p
	return (top in RAW_FOLDERS or any(p == f or p.startswith(f + "/") for f in RAW_FOLDERS)
		or Path(p).name in RAW_NAMES)


def test_no_artifact_uploads_downloaded_files():
	found = {}
	for name, artifact, paths in uploads():
		bad = [p for p in paths if raw_path(p)]
		assert not bad, f"{name}: artifact {artifact} uploads downloaded files: {bad}"
		found.setdefault((name, artifact), set()).update(paths)
	assert found == ALLOWED  # a new artifact is checked here first


def test_the_pattern_catches_raw_folders_and_files():
	for p in ("raw/", "raw", "raw/fi-traficom.json", "raw-cache/open-sources.zip", "open/", "sources-cache/",
		"/tmp/caches/itu.xlsx", "out/de-dvbt2hd.pdf", "x/lamedb"):
		assert raw_path(p), p
	for p in ("out/", "state/", "proposal/", "/tmp/caches/"):
		assert not raw_path(p), p


def test_only_derived_lists_are_written_to_the_caches_artifact():
	for name in ("results.yml", "satellites-operators.yml"):
		text = (WORKFLOWS / name).read_text()
		written = set(re.findall(r"/tmp/caches/([\w.-]+)", text))
		assert written <= CACHES, (name, written - CACHES)


def test_the_artifact_has_a_manifest_of_the_downloaded_files():
	text = (WORKFLOWS / "cables-terrestrial-sources.yml").read_text()
	assert "cp raw/index.json out/fetch-index.json" in text


def test_the_manifest_holds_size_and_sha256_not_the_files(tmp_path):
	class Fetcher:
		def get(self, url, limit):
			return b"%PDF official list " + url.encode()
	only = {"at-magenta"}
	index = run.fetch(str(tmp_path), fetcher=Fetcher(), only=only, out_print=lambda s: None)
	entry = index["sources"]["at-magenta"]
	assert entry["bytes"] > 0 and re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])
	text = json.dumps(index)
	assert "official list" not in text  # the manifest describes the file, it does not carry it


def test_the_save_job_reads_the_zip_where_the_artifact_puts_it():
	"""With one folder uploaded (out/), upload-artifact drops that level: the zip is at the top of the artifact."""
	wf = yaml.safe_load((WORKFLOWS / "cables-terrestrial-sources.yml").read_text())
	upload = [s for s in wf["jobs"]["build"]["steps"] if s.get("uses", "").startswith("actions/upload-artifact@")]
	assert [s["with"]["path"].strip() for s in upload] == ["out/"]
	save = "\n".join(s.get("run", "") for s in wf["jobs"]["save"]["steps"])
	assert '"$RUNNER_TEMP/feeds/' + run.ZIP_NAME + '"' in save and "feeds/out/" not in save
