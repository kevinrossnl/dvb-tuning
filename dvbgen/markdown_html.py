"""The Markdown of a page in docs/ as HTML, for the website (dvbgen/site.py).

Only what the pages for users have: headings, paragraphs, lists (also with lines that go on), tables, code blocks, bold,
code and links. Anything else is shown as it is written; all text is escaped, so a page can not bring HTML of its own.
"""
import html
import re

INLINE = re.compile(r"`([^`]+)`|\*\*(.+?)\*\*|\[((?:`[^`]*`|[^\]`])+)\]\(([^)\s]+)\)")
ITEM = re.compile(r"(?:[-*]|(\d+)\.)\s+(.*)")
ADDRESS = re.compile(r"https?://.+|[\w./-]*(?:#.*)?", re.I)  # no other scheme, such as javascript:


def esc(text):
	return html.escape(text, quote=True)


def slug(heading):
	"""The anchor GitHub gives a heading, so links to a part of the page work here too."""
	return re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")


def inline(text, link):
	out, at = [], 0
	for m in INLINE.finditer(text):
		out.append(esc(text[at:m.start()]))
		code, bold, label, target = m.groups()
		if code is not None:
			out.append(f"<code>{esc(code)}</code>")
		elif bold is not None:
			out.append(f"<strong>{inline(bold, link)}</strong>")
		elif ADDRESS.fullmatch(address := link(target)):
			out.append(f'<a href="{esc(address)}">{inline(label, link)}</a>')
		else:
			out.append(esc(m.group()))  # not an address of a website: shown as it is written
		at = m.end()
	return "".join(out) + esc(text[at:])


def _cells(line):
	return [c.strip() for c in line.strip().strip("|").split("|")]


def _table(lines, link):
	head, *rows = [[inline(c, link) for c in _cells(line)] for i, line in enumerate(lines) if i != 1]
	body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>\n" for r in rows)
	return ('<div class="scroll"><table>\n<thead><tr>' + "".join(f"<th>{c}</th>" for c in head)
		+ f"</tr></thead>\n<tbody>\n{body}</tbody></table></div>")


def _list(lines, link):
	items = []
	for line in lines:
		m = ITEM.match(line)
		if m:
			items.append(m.group(2))
		else:
			items[-1] += " " + line.strip()
	first = ITEM.match(lines[0]).group(1)
	tag = "ol" if first else "ul"
	start = f' start="{int(first)}"' if first and int(first) != 1 else ""
	return f"<{tag}{start}>\n" + "".join(f"<li>{inline(i, link)}</li>\n" for i in items) + f"</{tag}>"


def convert(text, link=lambda target: target):
	"""The HTML of a page. link(target) -> the address of a link of the page."""
	lines, out, i, ids = text.splitlines(), [], 0, set()

	def block(goes_on):
		nonlocal i
		start = i
		i += 1
		while i < len(lines) and goes_on(lines[i]):
			i += 1
		return lines[start:i]

	while i < len(lines):
		line = lines[i]
		heading = re.match(r"(#{1,6})\s+(.*)", line)
		if not line.strip():
			i += 1
		elif line.startswith("```"):
			code = block(lambda x: not x.startswith("```"))[1:]
			i += 1  # the line that closes it
			out.append("<pre>" + esc("\n".join(code)) + "</pre>")
		elif heading:
			i += 1
			n, title = len(heading.group(1)), heading.group(2).strip()
			name = first = slug(title)
			again = 0
			while name in ids:  # as GitHub: the second "Same" is same-1
				again += 1
				name = f"{first}-{again}"
			ids.add(name)
			out.append(f'<h{n} id="{esc(name)}">{inline(title, link)}</h{n}>')
		elif line.startswith("|"):
			out.append(_table(block(lambda x: x.startswith("|")), link))
		elif ITEM.match(line):
			numbered = line[0].isdigit()
			out.append(_list(block(lambda x: x.strip() and not x.startswith(("#", "|", "```"))
				and (not ITEM.match(x) or x[0].isdigit() == numbered)), link))
		else:
			out.append("<p>" + inline(" ".join(x.strip() for x in block(
				lambda x: x.strip() and not x.startswith(("#", "|", "```")) and not ITEM.match(x))), link) + "</p>")
	return "\n".join(out)
