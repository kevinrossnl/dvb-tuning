"""The documentation (docs/maintainers/documentation.md): relative links that resolve (anchors included), paths in backticks that exist, a README
index in every folder of docs/ that names every page, no page in docs/ over 25 KB, no heading twice on a page, no paragraph over
100 words (80 in the user guide), and a line at the top of every test file that says what it tests."""
import json
import re
import subprocess
import unicodedata
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
MAX_PAGE = 25 * 1024
MAX_WORDS = 80  # of a paragraph or list item in docs/users
REPO = "/owner/repo/"  # where the pages are on github.com, for the links that leave the files of the branch
FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
LINK = re.compile(r"!?\[(?:[^\[\]]|\[[^\]]*\])*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HTML_LINK = re.compile(r"<(?:a|img)\s[^>]*?(?:href|src)=\"([^\"]+)\"")


def markdown_files():
	out = subprocess.run(["git", "ls-files", "*.md"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
	return [ROOT / p for p in out.split() if (ROOT / p).is_file()]


def prose(text):
	"""The lines outside fenced code blocks, with inline code taken out."""
	inside = False
	for line in text.split("\n"):
		if FENCE.match(line):
			inside = not inside
			continue
		if not inside:
			yield re.sub(r"`[^`]*`", "", line)


def slug(heading):
	"""GitHub's anchor of a heading."""
	t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading.replace("`", ""))
	t = re.sub(r"<[^>]+>", "", t).strip().lower()
	t = "".join(c for c in t if c in " -_" or unicodedata.category(c)[0] in "LN")
	return t.replace(" ", "-")


def anchors(path):
	seen, out = {}, set()
	for line in prose(path.read_text(encoding="utf-8")):
		m = HEADING.match(line)
		if m:
			s = slug(m.group(2))
			n = seen.get(s, 0)
			seen[s] = n + 1
			out.add(s if n == 0 else f"{s}-{n}")
		for name in re.findall(r"<a\s+(?:name|id)=\"([^\"]+)\"", line):
			out.add(name)
	return out


def links(path):
	for line in prose(path.read_text(encoding="utf-8")):
		yield from LINK.findall(line)
		yield from HTML_LINK.findall(line)


def on_github(rel, url):
	"""The path on github.com that a relative link on the page rel of the main branch goes to."""
	return urllib.parse.urlsplit(urllib.parse.urljoin(f"https://github.com{REPO}blob/main/{rel}", url)).path


def leaves_well(rel, url):
	"""Whether a relative link that leaves the files of the branch ends at another branch or the releases of this repository."""
	return re.match(re.escape(REPO) + r"(blob/[^/]+/.|tree/[^/]+|releases(/|$))", on_github(rel, url)) is not None \
		and not on_github(rel, url).startswith(REPO + "blob/releases/")


def headings(text):
	return [m.group(2) for m in map(HEADING.match, prose(text)) if m]


def paragraphs(text):
	"""The paragraphs and list items of a page: not code blocks, headings and tables. A link counts as its text, `code` as one
	word, an image as nothing."""
	out, words, inside = [], [], False
	for line in [*text.split("\n"), ""]:
		if FENCE.match(line):
			inside = not inside
			line = ""
		elif inside:
			continue
		start = re.match(r"\s*(?:[-*]|\d+\.)\s+", line)
		if words and (start or not line.strip() or line.lstrip().startswith(("#", "|"))):
			out.append(" ".join(words))
			words = []
		if not line.lstrip().startswith(("#", "|")):
			words += [line[start.end():] if start else line] if line.strip() else []
	return out


def word_count(paragraph):
	t = re.sub(r"!\[[^\]]*\]\([^)]*\)|<[^>]+>", " ", paragraph)
	t = re.sub(r"`[^`]*`", "code", re.sub(r"\]\([^)]*\)", "]", t))
	return len(re.findall(r"\w[^\s]*", t))


def test_every_relative_link_and_anchor_resolves():
	bad = []
	cache = {}
	for md in markdown_files():
		for url in links(md):
			if re.match(r"^[a-z][a-z0-9+.-]*:", url) or url.startswith("//"):
				continue
			target, _, anchor = url.partition("#")
			dest = (md.parent / target).resolve() if target else md
			if target and ROOT not in dest.parents and dest != ROOT:
				rel = md.relative_to(ROOT)
				if not leaves_well(rel.as_posix(), url):
					bad.append(f"{rel}: {url} (goes to {on_github(rel.as_posix(), url)} on github.com)")
				continue
			rel = md.relative_to(ROOT)
			if not dest.exists():
				bad.append(f"{rel}: {url} (no such file)")
			elif anchor and dest.suffix == ".md":
				if dest not in cache:
					cache[dest] = anchors(dest)
				if anchor not in cache[dest]:
					bad.append(f"{rel}: {url} (no such anchor)")
	assert not bad, "broken links:\n" + "\n".join(bad)


def test_every_folder_of_docs_has_a_readme_that_names_every_page():
	missing = []
	for folder in [DOCS, *sorted(p for p in DOCS.rglob("*") if p.is_dir())]:
		if folder.name == "images":
			continue
		readme = folder / "README.md"
		if not readme.exists():
			missing.append(f"{folder.relative_to(ROOT)}/README.md")
			continue
		named = {(folder / u.partition("#")[0]).resolve() for u in links(readme)}
		for page in sorted(folder.iterdir()):
			if page.name == "README.md" or page.name == "images" or not (page.suffix == ".md" or page.is_dir()):
				continue
			if page.resolve() not in named and (page / "README.md").resolve() not in named:
				missing.append(f"{readme.relative_to(ROOT)} does not name {page.name}")
	assert not missing, "\n".join(missing)


def test_no_page_in_docs_over_25_kb():
	big = [f"{p.relative_to(ROOT)}: {p.stat().st_size} bytes" for p in DOCS.rglob("*.md") if p.stat().st_size > MAX_PAGE]
	assert not big, "split these pages (docs/maintainers/documentation.md): " + ", ".join(big)


PATH = re.compile(r"`([A-Za-z.][\w.-]*/[\w./-]*)`")


def named_paths(text):
	"""The paths in backticks outside fenced code: folder/file or folder/, without a placeholder or a wildcard."""
	inside = False
	for line in text.split("\n"):
		if FENCE.match(line):
			inside = not inside
		elif not inside:
			yield from PATH.findall(line)


def test_every_path_of_this_repository_in_backticks_exists():
	"""Only a path that starts with a folder of the repository: others are paths on a box or on the results branch."""
	out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
	folders = {p.split("/")[0] for p in out.split("\0") if "/" in p}
	from dvbgen.official import registry
	coming = {f"inputs/feeds/{s.feed}" for s in registry.MAINTAINERS}  # a new source before its first delivery
	bad = []
	for md in markdown_files():
		rel = md.relative_to(ROOT)
		if rel.as_posix().startswith("tests/data/"):
			continue
		for path in named_paths(md.read_text(encoding="utf-8")):
			if path.split("/")[0] in folders and path not in coming and not (ROOT / path).exists() and not (md.parent / path).exists():
				bad.append(f"{rel}: {path}")
	assert not bad, "no such file or folder:\n" + "\n".join(bad)


def test_only_a_path_in_backticks_counts():
	assert list(named_paths("see `docs/a.md`, `inputs/` and `docs/<x>.md`\n```\n`docs/b.md`\n```\n`a.py`")) == ["docs/a.md", "inputs/"]


MAX_PARAGRAPH = 100
# Pages with longer paragraphs. A page that is not here has none: take a page out when it is rewritten, add none.
LONG = {f"docs/{p}.md" for p in ("how-it-works/atsc", "how-it-works/lists-per-country",
	"how-it-works/signal-values", "maintainers/adding-a-format", "maintainers/names", "maintainers/privacy",
	"maintainers/runbook", "maintainers/self-hosted-runner", "maintainers/when-public",
	"sources/attribution")}
REWRITTEN = ("docs/how-it-works/", "docs/maintainers/", "docs/sources/", "tests/README.md", "scripts/README.md", "curated/README.md", "inputs/")


def words_per_paragraph(text):
	"""(first words, number of words) of every paragraph; a point of a list is one. No headings, tables or code."""
	text = re.sub(r"\]\([^)]*\)", "]", re.sub(r"^\s*(```|~~~).*?^\s*\1", "\n", text, flags=re.S | re.M))
	now = []
	for line in text.split("\n") + [""]:
		line = line.strip()
		point = re.match(r"([-*+]|\d+\.)\s", line)
		if now and (not line or point or line[0] in "#|"):
			yield " ".join(now[:6]), len(now)
			now = []
		if line and line[0] not in "#|":
			now += line.split()


def test_no_paragraph_is_longer_than_100_words():
	bad = []
	for md in markdown_files():
		rel = md.relative_to(ROOT).as_posix()
		if rel.startswith(REWRITTEN) and rel not in LONG:
			bad += [f"{rel}: {n} words: {start} ..." for start, n in words_per_paragraph(md.read_text(encoding="utf-8")) if n > MAX_PARAGRAPH]
	assert not bad, "split or shorten these paragraphs (docs/maintainers/documentation.md):\n" + "\n".join(bad)


def test_a_paragraph_ends_at_a_blank_line_a_point_a_heading_and_a_table():
	text = "one two\nthree\n\n- four\n  five\n- six\n# Not this\n| nor | this |\nseven [eight](nine.md)\n```\nno code\n```\n"
	assert [n for _, n in words_per_paragraph(text)] == [3, 3, 2, 2]


def test_every_test_file_says_what_it_tests():
	"""tests/README.md has no list of the tests: each file says it itself."""
	bad = []
	for path in sorted((ROOT / "tests").rglob("test_*.py")):
		if "dvb-testfarm" not in path.parts and "data" not in path.parts:
			if not re.match(r'(?:#[^\n]*\n)*[rR]?"""(?:(?!""").){30}', path.read_text(encoding="utf-8"), re.S):
				bad.append(path.relative_to(ROOT).as_posix())
	assert not bad, "say at the top what these files test: " + ", ".join(bad)


def test_no_heading_is_twice_on_a_page():
	"""Two headings with the same words are often the same explanation twice, and a link to the second one breaks easily."""
	twice = []
	for md in markdown_files():
		found = [slug(h) for h in headings(md.read_text(encoding="utf-8"))]
		twice += [f"{md.relative_to(ROOT)}: {s}" for s in sorted({s for s in found if found.count(s) > 1})]
	assert not twice, "\n".join(twice)


def test_no_long_paragraph_in_the_user_guide():
	"""Box owners read on a phone and often not in their own language: split a long paragraph, or make it a list."""
	long = [f"{p.relative_to(ROOT)}: {n} words: {text[:60]}..." for p in sorted((DOCS / "users").glob("*.md"))
		for text in paragraphs(p.read_text(encoding="utf-8")) for n in [word_count(text)] if n > MAX_WORDS]
	assert not long, f"more than {MAX_WORDS} words:\n" + "\n".join(long)


def test_the_check_of_links_that_leave_the_branch():
	assert leaves_well("README.md", "../../blob/results/SOURCES.md")
	assert leaves_well("docs/users/install.md", "../../../../releases/latest")
	assert not leaves_well("docs/users/install.md", "../../../releases/latest")  # /owner/repo/blob/releases/latest
	assert not leaves_well("README.md", "../../../other/blob/main/x.md")


def test_the_paragraphs_of_a_page():
	page = "# A b\n\none two\nthree\n- four [five six](x.md) `seven eight`\n  nine\n1. ten\n| a | b |\n```\ncode here\n```\n![x y](z.png)\n"
	assert [word_count(p) for p in paragraphs(page)] == [3, 5, 1, 0]
	assert headings("# A\n```\n# no\n```\n## B\n") == ["A", "B"]


def test_the_rights_of_a_token_are_in_one_table():
	tables = [p.relative_to(ROOT).as_posix() for p in markdown_files() if re.search(r"^\| Permissions \|", p.read_text(encoding="utf-8"), re.M)]
	assert tables == ["docs/users/tokens.md"]


def test_the_slug_is_the_one_of_github():
	assert slug("What changed: CHANGES.md, satellites-changes.json and CHANGELOG.md") == \
		"what-changed-changesmd-satellites-changesjson-and-changelogmd"
	assert slug("The automatic scan, and why it does not use enigma2's service scan") == \
		"the-automatic-scan-and-why-it-does-not-use-enigma2s-service-scan"
	assert slug("Which token?") == "which-token"


def test_the_limits_of_the_terrestrial_list_are_those_of_the_code():
	from dvbgen import parts, published, regions
	page = (ROOT / "docs" / "maintainers" / "by-hand.md").read_text(encoding="utf-8")
	settings = json.loads((ROOT / "curated" / "terrestrial" / "regions.json").read_text(encoding="utf-8"))
	assert settings["limit"] == regions.LIMIT and f"| {regions.LIMIT} regions per country (`limit` in `regions.json`)" in page
	megabytes = published.LIST_BUDGET * parts.LIMIT / 1e6
	assert f"| {published.LIST_BUDGET:.0%} of".replace("%", " %") + f" {parts.LIMIT >> 20} MiB, which is {megabytes:.2f} MB |" in page
	assert "at most 100 regions per country" in page and "below about 1.5 MB" in page


# A page is split and shortened over time: "see below" then points at nothing. A link or a name still leads somewhere, and a test sees
# when it breaks.
LOOSE = re.compile(r"\bsee (?:above|below)\b|\((?:above|below)\)|, (?:above|below)\)|\b(?:the|those|two) (?:\w+ )?(?:steps?|rules?|commands?|table|format|values|files|fields|minimums|list|User-Agent) (?:above|below)\b(?! \d)", re.I)


def loose(text):
	"""[(line, text)] of the references to a place on the page without a link."""
	return [(n, m.group(0)) for n, line in enumerate(re.sub(r"\[([^\]]*)\]\([^)]*\)", "", text).split("\n"), 1) for m in LOOSE.finditer(line)]


def test_no_reference_to_above_or_below_without_a_link():
	found = [f"{path.relative_to(ROOT)}:{n}: {what}" for path in markdown_files()
		if (path.is_relative_to(DOCS) or path.name == "README.md") and not path.is_relative_to(ROOT / "curated") for n, what in loose(path.read_text(encoding="utf-8"))]
	assert not found, "link to the heading, or name the thing:\n" + "\n".join(found)
	assert loose("optional; see below") and loose("(then declare it, above)") and loose("Run the two commands above.") and loose("the steps\nthe steps below")
	assert not loose("[the steps below](#steps)") and not loose("lines above 694 MHz, a list above 2 MiB, the values below 0.5")
