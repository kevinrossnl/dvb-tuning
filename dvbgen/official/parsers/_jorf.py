"""The daily files of the French Official Journal (JORF) in the open data of the DILA, https://echanges.dila.gouv.fr/OPENDATA/JORF/
(Licence Ouverte 2.0; no robots.txt): a tar.gz with one XML file per article. decisions() gives the decisions of the regulator
(CSA, Arcom since 2022) on digital television in the French overseas territories, with only the facts the list needs: number,
date, and per transmitter the channel. No text of the source is kept.

A decision is one of these kinds, by its title:
- "network": the channels of a multiplex of the operator ROM 1 (OM1 or ROMU), new or changed: one table per territory, or a table with the
  sites that change;
- "relay": a municipality or department that may relay a multiplex at a site of its own: one channel in the text;
- "service": a broadcaster with a frequency of its own;
- "end": a decision that ends an earlier one.
Anything of these that is not understood (an annex that is only an image, a table without a territory) has a "problem": a reader must stop
there, as the list could be wrong from that day on. Calls for tenders, numbering, radio and conventions are no decision on channels: None.
"""
import io
import json
import re
import tarfile
from xml.etree import ElementTree as ET

from ... import download
from ..common import MB, ascii_text, compact

UNPACKED = 600 * MB  # one daily file, unpacked (90 MB at most in 2026)
ARTICLE = 8 * MB
TERRITORIES = (("GP", r"Guadeloupe"), ("MQ", r"Martinique"), ("GF", r"Guyane"), ("RE", r"(?:La|la) R[ée]union"), ("YT", r"Mayotte"),
	("PM", r"Saint-Pierre-et-Miquelon"), ("BL", r"Saint-Barth[ée]lemy"), ("MF", r"(?<![-\w])Saint-Martin(?![-\w])"),
	("WF", r"Wallis[- ]et[- ]Futuna"), ("PF", r"Polyn[ée]sie fran[çc]aise"), ("NC", r"Nouvelle-Cal[ée]donie"))
NETWORK = re.compile(r"\bROM ?[1U]\b|\bOM ?1\b|outre-mer UHD")
RELAY_PLACE = re.compile(r"(?:la commune|le d[ée]partement|la collectivit[ée]|le syndicat[^ (]*) (?:de |d['’])?([^(]+?)(?: \([^)]*\))? à utiliser")
NO_CHANNELS = re.compile(r"appel aux candidatures|num[ée]rotation|recevable|agr[ée]ment|[Rr]ecommandation|d[ée]lib[ée]ration|mise en demeure|"
	r"reconduc|reconduire|service de radio|services? de radio|modulation de fr[ée]quence|date de d[ée]but")
MONTHS = {ascii_text(m): n for n, m in enumerate("janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(), 1)}
DAY = r"(\d{1,2})(?:er)? ([a-zéû]+) (\d{4})"
CHANNEL = re.compile(r"(\d{2}) ?[HV](?: ?\[\w\])*")
IMAGE_ONLY = "images à partir de l'extrait"


def iso(match):
	"""A date of the text (the three groups of DAY) as ISO date."""
	day, month, year = match
	return f"{int(year):04d}-{MONTHS[ascii_text(month)]:02d}-{int(day):02d}"


def _content(node):
	"""[text or row (a list of cell texts)] of the content of an article, in its order."""
	out, line = [], []

	def end():
		text = re.sub(r"\s+", " ", "".join(line)).strip()
		line.clear()
		if text:
			out.append(text)

	def walk(e):
		if e.tag == "tr":
			end()
			out.append([re.sub(r"\s+", " ", " ".join(c.itertext())).strip() for c in e if c.tag in ("td", "th")])
		else:
			if e.tag in ("br", "p", "div", "table", "BLOC_TEXTUEL"):
				end()
			line.append(e.text or "")
			for child in e:
				walk(child)
				line.append(child.tail or "")
			if e.tag in ("p", "div", "table", "BLOC_TEXTUEL"):
				end()

	if node is not None:
		walk(node)
	return out


def territory(text):
	"""The code of the only territory a text names, else None."""
	found = {code for code, name in TERRITORIES if re.search(name, text)}
	return found.pop() if len(found) == 1 else None


def _rows(content, codes):
	"""[row] of the tables: {"territory", "place", "site", "channel" and/or "next", "from"}. codes: the territory of a table without a
	heading. A table has per site the channel in use (part A) and, for a change that is announced, the next one with its day (part B)."""
	rows, here = [], codes
	for item in content:
		if isinstance(item, str):
			if len(item) < 60:
				here = territory(item) or here
			continue
		if len(item) < 5 or not re.search(r"[A-Za-z]{2}", item[0]) or not any(CHANNEL.fullmatch(c) for c in item[2:]):
			continue
		row = {"territory": here, "place": item[0], "site": item[1].replace("_", " ").strip()}
		new = len(item) in (6, 9)  # with part B; six cells: only part B
		now, later = (item[4] if len(item) != 6 else ""), (item[-1] if new else "")
		if CHANNEL.fullmatch(now):
			row["channel"] = int(now[:2])
		if CHANNEL.fullmatch(later):
			row["next"] = int(later[:2])
			day = re.fullmatch(r"(\d\d)/(\d\d)/(\d{4})", item[5] if len(item) == 9 else item[2])
			if day:
				row["from"] = "-".join(reversed(day.groups()))
		rows.append(row)
	return rows


def _start_days(text):
	"""{number of the annex, or "" for the only one: the ISO date it starts}."""
	return {n or "": iso(d) for n, *d in re.findall(r"annexe ?(\d*) entre en vigueur à compter du " + DAY, text)}


def _kind(title):
	if re.search(r"abrog|caducit[ée]|retrait", title):
		return "end"
	if NETWORK.search(title) and re.search(r"multiplexage|relative aux fr[ée]quences et aux sites", title):
		return "network"
	return "relay" if re.search(r"diffusion des programmes d['’][ée]diteurs", title) else "service"


def _relay(content):
	"""The rows of a relay: its site and "ROM 1, canal 45" or "canal 50 jusqu'au 17 octobre 2022, puis le canal 44"."""
	text = "\n".join(t for t in content if isinstance(t, str))
	site = re.search(r"Site de diffusion ?: ?(.+)", text)
	line = re.search(r"Fr[ée]quences? ?: ?(ROM ?\w.*)", text)
	channels = [int(c) for c in re.findall(r"\bcanal (\d{2})\b", line.group(1), re.I)] if line else []
	if not site or not channels:
		return None
	row = {"site": site.group(1).strip(" ."), "network": "ROMU" if re.match(r"ROM ?U", line.group(1)) else "OM1", "channel": channels[0]}
	until = re.search(r"canal \d\d jusqu['’]au " + DAY + r",? puis le canal \d\d", line.group(1))
	if len(channels) == 2 and until:
		row.update({"next": channels[1], "from": iso(until.groups())})
	return [row] if len(channels) == 1 or until else None


def read_decision(articles):
	"""articles: [(ID, element ARTICLE)] of one text. -> the decision, or None (see the module text)."""
	articles = sorted(articles, key=lambda a: a[0])
	about = articles[0][1].find("CONTEXTE/TEXTE")
	title = re.sub(r"\s+", " ", about.findtext("TITRE_TXT") or "").strip()
	contents = [_content(a.find("BLOC_TEXTUEL")) for _, a in articles]
	text = "\n".join(t for c in contents for t in c if isinstance(t, str))
	if NO_CHANNELS.search(title) or not re.search(r"hertzienne", title) or not (territory_in(title) or NETWORK.search(title)):
		return None
	kind = _kind(title)
	number = about.get("num") or ""
	out = {"cid": about.get("cid"), "number": number, "published": about.get("date_publi"), "kind": kind}
	changes = re.search(r"(?:modifiant|portant abrogation de|caducit[ée] de) la d[ée]cision n° ?(\d{4}-[\w-]*\d)", title)
	if changes:
		out["changes"] = changes.group(1)
	if kind == "end":
		if not changes:
			out["problem"] = "it ends a decision that its title does not number"
		return out if changes or NETWORK.search(title) else None
	if re.search(r"EN 302 ?755|DVB-T2", text):
		out["system"] = 1
	elif re.search(r"EN 300 ?744|DVB-T\b", text):
		out["system"] = 0
	term = re.search(r"dix ans,? à compter (?:du " + DAY + "|de la publication)", text)
	if term and kind != "network":
		start = iso(term.groups()) if term.group(1) else out["published"]
		out["until"] = f"{int(start[:4]) + 10}{start[4:]}"
	if kind == "relay":
		rows = _relay([t for c in contents for t in c])
		where = RELAY_PLACE.search(title)
		if not rows or not where:
			out["problem"] = "no site or channel in its annex"
			return out
		out["rows"] = [dict(r, territory=territory(title), place=where.group(1).strip()) for r in rows]
	else:
		if kind == "network":
			out["network"] = "ROMU" if re.search(r"ROMU|outre-mer UHD", title) else "OM1"
		days, rows = _start_days(text), []
		around = territory(text) or territory(title) or (last_territory(title) if kind == "service" else None)
		for content in contents:
			found = _rows(content, around)
			head = re.search(r"ANNEXE ?(\d*)", " ".join(t for t in content if isinstance(t, str)))
			day = days.get(head.group(1) if head else "") or (days.get("") if len(days) == 1 else None)
			rows += [dict(r, **({"from": day} if day and "channel" in r else {})) for r in found]
		if not rows:
			if kind == "service":
				return None
			if IMAGE_ONLY in text or re.search(r"annexe", text):
				out["problem"] = "its annex has no table that can be read"
				return out
			return None
		out["rows"] = rows
		whole = re.search(r"remplace l['’]annexe|mentionn[ée]es? (?:en|à l['’]) ?annexe", text)
		out["scope"] = "territories" if whole and not re.search(r"sites? concern[ée]s?|sont insérées", text) else "sites"
		out["new"] = "sont insérées" in text
	if any(not r["territory"] for r in out["rows"]):
		out["problem"] = "a table without a territory"
	return out


def last_territory(text):
	"""The territory a text names last: a company of the title can have the name of another one."""
	found = [(m.start(), code) for code, name in TERRITORIES for m in re.finditer(name, text)]
	return max(found)[1] if found else None


def territory_in(text):
	return any(re.search(name, text) for _, name in TERRITORIES)


def decisions(data):
	"""data: the bytes of a daily file. -> JSON bytes: the decisions in it, by number."""
	texts, size = {}, 0
	with tarfile.open(fileobj=io.BytesIO(data), mode="r|gz") as tar:
		for member in tar:
			size += member.size
			if size > UNPACKED:
				raise ValueError(f"more than {UNPACKED} bytes unpacked")
			if not member.isfile() or "/article/" not in member.name or not member.name.endswith(".xml") or member.size > ARTICLE:
				continue
			raw = tar.extractfile(member).read()
			title = re.search(rb"<TITRE_TXT[^>]*>([^<]*)", raw)
			if not title or b"hertzienne" not in title.group(1):
				continue
			download.refuse_doctype(raw)
			article = ET.fromstring(raw)
			texts.setdefault(article.find("CONTEXTE/TEXTE").get("cid"), {})[article.findtext("META/META_COMMUN/ID")] = article
	found = [d for d in (read_decision(list(t.items())) for _, t in sorted(texts.items())) if d]
	return json.dumps(found, ensure_ascii=False).encode()


def key(place, site):
	"""How the sites of two decisions are compared: without numbers ("BOURAIL 1"), articles and accents."""
	return compact(re.sub(r"\d+|^(?:LE|LA|LES|Le|La|Les) ", "", place)), compact(site)
