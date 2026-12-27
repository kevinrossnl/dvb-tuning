"""Markdown for the generated pages of curated/ (curated_md.py, channel_plans_md.py): text from the data without markup of its
own, links, tables, dates. Every page is made with these, so an escape is right on all of them or on none."""
import html
import re

DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
NB_HYPHEN = "\u2011"  # GitHub does not break "2026-12-13" in a narrow table column
URL = re.compile(r"https?://[^\s<>\"|]+")
MARKUP = re.compile(r"([\\`*_\[\]|~#])")
NONE = "–"


def esc(text):
	"""Text from the data: one line, no HTML, no Markdown."""
	return MARKUP.sub(r"\\\1", html.escape(re.sub(r"\s+", " ", str(text)).strip(), quote=False))


def host(url):
	return re.sub(r"^https?://", "", url).split("/", 1)[0]


def link(text, url):
	"""A link; an address that is no https or http address is not one."""
	if not re.match(r"https?://", url):
		return esc(text)
	for bad, good in ((" ", "%20"), ("(", "%28"), (")", "%29"), ("<", "%3C"), (">", "%3E"), ("|", "%7C"), ("\\", "%5C"), ('"', "%22")):
		url = url.replace(bad, good)
	return f"[{esc(text)}]({url})"


def prose(text):
	"""A sentence from the data: escaped, an address in it as a link with the name of the site, dates unbroken."""
	text, out, last = str(text), [], 0
	for m in URL.finditer(text):
		url = m.group(0).rstrip(".,;:)")
		out += [esc_part(text[last:m.start()]), link(host(url), url)]
		last = m.start() + len(url)
	return "".join(out + [esc_part(text[last:])]).strip()


def esc_part(text):
	"""esc() that keeps the space at both ends."""
	return dates(MARKUP.sub(r"\\\1", html.escape(re.sub(r"\s+", " ", text), quote=False)))


def dates(text):
	return DATE.sub(lambda m: NB_HYPHEN.join(m.groups()), str(text))


def anchor(heading):
	"""The id GitHub gives a heading (its text, not escaped)."""
	return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def table(columns, rows, right=()):
	"""The lines of a table. columns: their names; right: the numbers of the columns with figures. A column that is empty in
	every row is left out. The cells are Markdown already."""
	keep = [n for n in range(len(columns)) if any(str(r[n]) for r in rows)]
	out = ["| " + " | ".join(columns[n] for n in keep) + " |", "|" + "|".join("---:" if n in right else "---" for n in keep) + "|"]
	return out + ["| " + " | ".join(str(r[n]) for n in keep) + " |" for r in rows]


def jump(headings):
	"""One line with a link to every heading."""
	return " · ".join(f"[{esc(h)}](#{anchor(h)})" for h in headings)


def notes(items):
	"""[(name, text)] as a list under a table, the text as prose()."""
	return [f"- **{esc(name)}**: {prose(text)}" for name, text in items]


def generated(sources, script, edit="edit the JSON, never this page"):
	"""The first line under the title: what the page is made from and how it changes."""
	names = " and ".join(f"[{s}]({s})" for s in sources)
	return f"Generated from {names} by `{script}`: {edit}."


def page(lines):
	"""The text of a page: no blank lines at the end or twice in a row."""
	return re.sub(r"\n{3,}", "\n\n", "\n".join(lines).rstrip()) + "\n"
