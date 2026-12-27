"""Atom 1.0 feeds (RFC 4287) of the changes, for the website (dvbgen/site.py).

An entry is one change of one run: a satellite position, or the providers or regions of one country, that changed in
that run. Its id is a urn:uuid made from the delivery system, the time of the run and the key (uuid5), so it stays the
same in every build and on every host; its updated date is the time of the run. A feed's updated date is that of its
newest entry (or the time given for an empty feed), so a build without new changes gives the same bytes.
"""
import uuid
from xml.sax.saxutils import escape, quoteattr

NS = "http://www.w3.org/2005/Atom"
# Fixed namespace of the ids (uuid5 of the URL namespace and the project's name): never change it, readers use the ids
# to know which entries they have seen.
ID_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "https://github.com/kevinrossnl/dvb-tuning/changes")
MAX_ENTRIES = 100  # per feed, the newest; the full series are in the data files of the site


def make_id(*parts):
	"""Stable id of an entry or a feed."""
	return "urn:uuid:" + str(uuid.uuid5(ID_NAMESPACE, "/".join(str(p) for p in parts)))


def rfc3339(when):
	"""A datetime in UTC -> 2026-12-18T04:30:00Z."""
	return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def feed(feed_id, title, self_url, alternate_url, entries, empty_updated, subtitle=""):
	"""The text of one feed. entries: dicts with id, title, updated (datetime, UTC), link (absolute URL) and lines (list
	of text lines); the newest MAX_ENTRIES are written, newest first."""
	entries = sorted(entries, key=lambda e: (e["updated"], e["id"]), reverse=True)[:MAX_ENTRIES]
	updated = entries[0]["updated"] if entries else empty_updated
	out = ['<?xml version="1.0" encoding="utf-8"?>', f'<feed xmlns="{NS}">',
		f"\t<id>{escape(feed_id)}</id>", f"\t<title>{escape(title)}</title>"]
	if subtitle:
		out.append(f"\t<subtitle>{escape(subtitle)}</subtitle>")
	out += [f"\t<updated>{rfc3339(updated)}</updated>",
		f'\t<link rel="self" type="application/atom+xml" href={quoteattr(self_url)}/>',
		f'\t<link rel="alternate" type="text/html" href={quoteattr(alternate_url)}/>',
		"\t<author><name>dvb-tuning</name></author>"]
	for e in entries:
		body = "<ul>" + "".join(f"<li>{escape(line)}</li>" for line in e["lines"]) + "</ul>" if e["lines"] else ""
		out += ["\t<entry>", f"\t\t<id>{escape(e['id'])}</id>", f"\t\t<title>{escape(e['title'])}</title>",
			f"\t\t<updated>{rfc3339(e['updated'])}</updated>",
			f'\t\t<link rel="alternate" type="text/html" href={quoteattr(e["link"])}/>',
			f"\t\t<summary>{escape(e['title'])}</summary>"]
		if body:
			out.append(f'\t\t<content type="html">{escape(body)}</content>')
		out.append("\t</entry>")
	out.append("</feed>")
	return "\n".join(out) + "\n"
