"""docs/glossary.md: alphabetical, every link works, the pages for readers link to it, and the words it replaced do not come
back in the documentation (docs/maintainers/documentation.md, "One word per thing")."""
import re
from pathlib import Path

import pytest

from test_docs import FENCE, anchors, links, markdown_files

ROOT = Path(__file__).resolve().parents[2]
GLOSSARY = ROOT / "docs" / "glossary.md"
# pages that explain the rejected words, and texts that quote others or record tests of before
EXPLAINS = ("docs/glossary.md", "docs/maintainers/documentation.md")
LEFT_OUT = re.compile(r"^(inputs/|tests/|docs/maintainers/testing)")
REJECTED = {
	r"\bsatellite positions?\b": (),
	r"\bpolarisations?\b": (),
	r"\bT2-MI\b": (),
	r"\bopen sources?\b": (),
	r"\bcable operators?\b": (),
	r"\bmultiplex operators?\b": ("curated/terrestrial/operators.md",),  # generated: the values of "role"
	r"\bthorough scans?\b": (),
	r"\btransponder checks?\b": ("docs/plugin/automatic-scan.md",),  # says what the code calls it
	r"\bmux(?:es)?\b": ("clients/tvheadend/README.md", "clients/README.md", "docs/data/formats/dvbv5.md",
		"docs/users/contribute-tvheadend.md"),  # TVHeadend's own word
}


def terms():
	return re.findall(r"^### (.+)$", GLOSSARY.read_text(encoding="utf-8"), re.M)


def rejected(rel, text):
	"""The rejected words in the prose of a page: not in code blocks, `code` or the address of a link."""
	inside, lines = False, []
	for line in text.split("\n"):
		if FENCE.match(line):
			inside = not inside
		elif not inside:
			lines.append(re.sub(r"`[^`]*`|\]\([^)]*\)|https?://\S+", " ", line))
	prose = re.sub(r"\s+", " ", " ".join(lines))
	return [m.group(0) for word, allowed in REJECTED.items() if rel not in allowed
		for m in re.finditer(word, prose, 0 if "mux" in word else re.I)]


def test_the_terms_are_in_alphabetical_order_and_named_once():
	found = terms()
	assert len(found) > 50
	assert found == sorted(found, key=str.lower) and len({t.lower() for t in found}) == len(found)


def test_every_term_is_short_and_has_a_link_that_works():
	parts = re.split(r"^### ", GLOSSARY.read_text(encoding="utf-8"), flags=re.M)[1:]
	bad = []
	for part in parts:
		term, text = part.split("\n", 1)
		urls = re.findall(r"\]\(([^)\s]+)\)", text)
		if not urls or len(re.sub(r"\]\([^)]*\)", "]", text)) > 420:
			bad.append(f"{term}: no link, or too long")
		for url in urls:
			target, _, anchor = url.partition("#")
			dest = (GLOSSARY.parent / target).resolve() if target else GLOSSARY
			if not dest.is_file() or (anchor and anchor not in anchors(dest)):
				bad.append(f"{term}: {url}")
	assert not bad, "\n".join(bad)


@pytest.mark.parametrize("page", ["README.md", "docs/README.md", "docs/users/README.md"])
def test_the_readers_find_the_glossary(page):
	assert GLOSSARY in [((ROOT / page).parent / u.partition("#")[0]).resolve() for u in links(ROOT / page)]


def test_no_page_uses_a_word_the_glossary_replaced():
	wrong = []
	for path in markdown_files():
		rel = path.relative_to(ROOT).as_posix()
		if rel not in EXPLAINS and not LEFT_OUT.match(rel):
			wrong += [f"{rel}: {w}" for w in rejected(rel, path.read_text(encoding="utf-8"))]
	assert not wrong, "docs/maintainers/documentation.md, \"One word per thing\":\n" + "\n".join(wrong)


def test_the_check_finds_a_word_also_over_a_line_break_and_not_in_code():
	assert rejected("docs/x.md", "per satellite\nposition") == ["satellite position"]
	assert rejected("docs/x.md", "the pre-defined muxes") == ["muxes"]
	assert not rejected("docs/x.md", "`multiplex operator`, [a](open-sources.md), MUX 1, `polarisation`")
