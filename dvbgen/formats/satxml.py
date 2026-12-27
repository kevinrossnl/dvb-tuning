"""Read and write enigma2 satellites.xml in exactly the layout of the files of the enigma2 images."""
import html
import re
import sys
from xml.sax.saxutils import escape

from ..model import OPTIONAL, Satellite, Transponder, stream_out_of_range

# The rest of a tag after its name: attributes in double or single quotes, the > outside them. A quote is closed on its
# own line, so a line with a missing quote is one line that can not be read, not the rest of the file.
REST = re.compile(r"""((?=[\s/>])[^<>"']*(?:"[^"<\n]*"[^<>"']*|'[^'<\n]*'[^<>"']*)*)>""")
ATTRIBUTE = re.compile(r"""(?<![\w:.-])([\w:.-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
REQUIRED = ("frequency", "symbol_rate", "polarization", "fec_inner", "system", "modulation")


COMMENT = re.compile(r"<!--.*?-->", re.S)
NEEDED = ("frequency", "symbol_rate", "polarization")  # what a model.Transponder can not do without


def strip_comments(text):
	"""text with every XML comment removed; the line breaks inside a comment stay, so line numbers do not change.
	-> (text, line number of a comment that is never closed, or None; everything from there on is dropped)."""
	text = COMMENT.sub(lambda m: "\n" * m.group(0).count("\n"), text)
	start = text.find("<!--")
	if start < 0:
		return text, None
	return text[:start], text.count("\n", 0, start) + 1


def elements(text, *names):
	"""The opening tags <name ...> of text in their order, as an XML parser finds them (several on a line, one over
	several lines): (line number, name, {attribute: value}, closed at once); None instead of the attributes for a tag that
	can not be read."""
	n, at = 1, 0
	for m in re.compile(r"<(%s)\b" % "|".join(map(re.escape, names))).finditer(text):
		n, at = n + text.count("\n", at, m.start()), m.start()
		rest = REST.match(text, m.end())
		if rest is None:
			yield n, m.group(1), None, False
			continue
		values = {k: html.unescape(a or b) for k, a, b in ATTRIBUTE.findall(rest.group(1))}
		yield n, m.group(1), values, rest.group(1).endswith("/")


def parse(text, source="", problems=None):
	"""Return the list of satellites. Unknown attributes are ignored, and so is everything inside an XML comment.
	A line that can not be read (a <sat> without a valid position, a <transponder> without frequency, symbol_rate or
	polarization, with a value that is no whole number, a polarization outside 0..3 or a stream outside model.STREAM_LIMITS) is skipped, a <sat> with its transponders, and reported:
	"line N: ..." is added to problems, or printed to stderr with source in front when problems is None."""
	def report(n, what):
		text = f"line {n}: {what}"
		if problems is not None:
			problems.append(text)
		else:
			print(f"{source or 'satellites.xml'}: {text}", file=sys.stderr)

	text, unclosed = strip_comments(text)
	if unclosed:
		report(unclosed, "comment without its end (-->), the rest of the file is not read")
	satellites = []
	current = None
	for n, tag, a, closed in elements(text, "sat", "transponder"):
		if tag == "sat":
			try:
				current = Satellite(position=int(a["position"]), name=a.get("name", ""), flags=int(a.get("flags", 1)))
			except (KeyError, TypeError, ValueError):
				report(n, f"satellite {(a or {}).get('name', '')!r} without a valid position or flags, skipped with its transponders")
				current = None
				continue
			satellites.append(current)
			if closed:
				current = None
		elif a is None:
			report(n, "transponder that can not be read (a quote or > is missing), skipped")
		elif current is not None:
			missing = [key for key in NEEDED if key not in a]
			if missing:
				report(n, f"transponder without {', '.join(missing)}, skipped")
				continue
			try:
				values = {key: int(a[key]) for key in REQUIRED if key in a}
				values.update({key: int(a[key]) for key in OPTIONAL if key in a})
			except ValueError:
				report(n, "transponder with a value that is no whole number, skipped")
				continue
			if not 0 <= values["polarization"] <= 3:  # H, V, L, R only; another value crashed every run
				report(n, f"transponder with polarization {values['polarization']} (0..3), skipped")
				continue
			tp = Transponder(**values)
			wrong = stream_out_of_range(tp)
			if wrong:
				report(n, f"transponder with {', '.join(f'{k} {v}' for k, v in wrong)}, skipped")
				continue
			current.transponders.append(tp)
	return satellites


def read(path):
	with open(path, encoding="utf-8") as file:  # NOSONAR - path from the caller (command line or workflow), not from external data
		return parse(file.read(), source=path)


def created_line(when):
	day = when.day
	suffix = "th" if 11 <= day % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
	return when.strftime(f"%A, {day}{suffix} of %B %Y %H:%M:%S [UTC]")


def file_header(created=None):
	"""The line at the top of a list. In a run (dvbgen/run_info.py) the time and commit of that run. The commit is on the
	line of the time and must stay there: the receivers compare a new list with the installed one without this one line
	(same_list in clients/common/channel_lists_update.py and clients/shell/lists-common.sh), so on a line of its own every
	new commit would be a new list for them."""
	commit = None
	if created is None:
		from .. import run_info  # reads this package
		created, commit = run_info.moment()
	return f"File created on {created_line(created)}" + (f", commit {commit}" if commit else "")


CREATED = re.compile(r"File created on ([^\n]*?)(?:, commit [0-9a-f]{40})?[ \t\r]*\n")  # NOSONAR - one short line


def created_text(text):
	"""The time in the line of file_header(), as the file writes it and without the commit; "" without that line."""
	m = CREATED.search(text or "")
	return m.group(1).strip() if m else ""


def format(satellites, created=None, header=None):
	"""Write satellites.xml text. created: datetime (UTC) for the header, default file_header(). header: keep this header line as is."""
	line = header or file_header(created)
	out = ['<?xml version="1.0" encoding="UTF-8"?>', "<!--", f"\t{line}", "-->", "<satellites>"]
	for sat in satellites:
		out.append(f'\t<sat name="{escape(sat.name, {chr(34): "&quot;"})}" flags="{sat.flags}" position="{sat.position}">')
		for tp in sat.transponders:
			attrs = " ".join(f'{key}="{getattr(tp, key)}"' for key in REQUIRED)
			extra = "".join(f' {key}="{getattr(tp, key)}"' for key in OPTIONAL if getattr(tp, key) is not None)
			out.append(f"\t\t<transponder {attrs}{extra} />")
		out.append("\t</sat>")
	out.append("</satellites>")
	return "\n".join(out) + "\n"


def header_line(text):
	"""The comment line of an existing file ('File created on ...'), so a rewrite can keep it."""
	m = re.search(r"<!--\s*\n\s*(.*?)\s*\n\s*-->", text)  # NOSONAR - polynomial at worst; one line or a short header
	return m.group(1) if m else None
