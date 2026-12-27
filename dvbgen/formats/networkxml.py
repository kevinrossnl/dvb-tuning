"""Read and write enigma2's cables.xml and terrestrial.xml in the layout of oe-alliance/OpenPLi.

Layout (the files of oe-alliance-tuxbox-common and OpenPLi/tuxbox-xml): an XML declaration, a comment, the root
<cables> or <locations>, per network one <cable> or <terrestrial> element with name, flags and countrycode (alpha-3; left
out for a network without a country), and one <transponder /> per line, tab-indented. Attributes are the ones
enigma2's eDVBDB::readCables / readTerrestrials read (dvbgen/formats/enigma2.py); "satfeed" of the oe-alliance cables.xml is
not written (enigma2 does not read it), and the ones annotate() adds. Per transponder:
  - cable: frequency (kHz), symbol_rate, fec_inner, modulation always; inversion and system only when they are not
    enigma2's default;
  - terrestrial: centre_frequency (Hz), bandwidth and constellation always (as most lines of the oe-alliance file);
    the other attributes only when they are not enigma2's default.
  - atsc (atsc.xml, root <locations> as in the files of oe-alliance and OpenPLi, <atsc> elements): frequency (Hz) and
    modulation always, inversion and system when they are not enigma2's default. enigma2 reads no countrycode there, so
    it is not written; the reader takes the country from the start of the name ("United States: ...").
Networks keep the order they are given in (dvbgen/networks.py: networks without a country first, then by country and
name); transponders by frequency.
"""
import re
from dataclasses import MISSING, fields
from xml.sax.saxutils import escape

from .. import deliveries, download
from . import enigma2
from ..model import AtscTransponder, CableTransponder, Network, TerrestrialTransponder
from .satxml import elements, file_header, strip_comments

CABLE_ALWAYS = ("frequency", "symbol_rate", "fec_inner", "modulation")
CABLE_OPTIONAL = ("inversion", "system")
TERRESTRIAL_ALWAYS = ("centre_frequency", "bandwidth", "constellation")
TERRESTRIAL_OPTIONAL = ("code_rate_hp", "code_rate_lp", "guard_interval", "transmission_mode", "hierarchy_information",
	"inversion", "system", "plp_id")
ROOT = {d.key: (d.root, d.element) for d in deliveries.NETWORKS}
MAKE = {"cable": CableTransponder, "terrestrial": TerrestrialTransponder, "atsc": AtscTransponder}
ATSC_ALWAYS = ("frequency", "modulation")
ATSC_OPTIONAL = ("inversion", "system")
FIELD_OF = {"atsc": {"frequency": "frequency_hz"}}  # attribute -> field of the model where the names differ
BANDWIDTH_ENUM = {hz: enum for enum, hz in enigma2.BANDWIDTH_HZ.items() if enum != 3}


def _attr(text):
	return escape(str(text), {'"': "&quot;"})


def _format(delivery, networks, always, optional, defaults, created=None, header=None, note=None):
	root, element = ROOT[delivery]
	field = lambda k: FIELD_OF.get(delivery, {}).get(k, k)
	line = header or file_header(created)
	out = ['<?xml version="1.0" encoding="UTF-8"?>', "<!--", f"\t{line}"]
	if note:
		out.append(f"\t{note}".replace("--", "-"))
	out += ["-->", f"<{root}>"]
	for net in networks:
		cc = f' countrycode="{_attr(net.countrycode)}"' if net.countrycode and delivery != "atsc" else ""
		out.append(f'\t<{element} name="{_attr(net.name)}" flags="{net.flags}"{cc}>')
		for tp in net.transponders:
			attrs = [f'{k}="{getattr(tp, field(k))}"' for k in always]
			attrs += [f'{k}="{getattr(tp, field(k))}"' for k in optional if getattr(tp, field(k)) != defaults[k]]
			out.append(f"\t\t<transponder {' '.join(attrs)} />")
		out.append(f"\t</{element}>")
	out.append(f"</{root}>")
	return "\n".join(out) + "\n"


def annotate(text, delivery, ids, rows=()):
	"""A list in the layout above with what a name can not say (docs/how-it-works/list-format.md); the receivers of today
	skip these attributes:
	  - id: the stable ID (ids: {name: ID}, dvbgen/region_ids.py);
	  - channelplan: the TV channel plan (terrestrial, dvbgen/official/channelplan.py), with every plan once as a block
	    <channelplan> before the first region;
	  - oldnames: the names it had, separated by "|" (rows: of the table of old and new names, dvbgen/region_map.py). The
	    parts of a split region all have its name, the list of a country has those of the regions that are gone."""
	from ..countries import alpha2
	from ..official import channelplan
	root, element = ROOT[delivery]
	listed, old = set(ids), {}
	for r in rows:
		if r["old"] not in listed and "|" not in r["old"]:
			for i in r["new"]:
				old.setdefault(i, []).append(r["old"])
	lines, plans, at = text.splitlines(), [], None
	for n, line in enumerate(lines):
		if not line.startswith(f"\t<{element} "):
			continue
		at = n if at is None else at
		_, _, a, _ = next(elements(line, element))
		extra = {"id": ids[a["name"]]}
		if delivery == "terrestrial":
			body = []
			for tp in lines[n + 1:]:
				if not tp.startswith("\t\t"):
					break
				_, _, v, _ = next(elements(tp, "transponder"))
				body.append((round(int(v["centre_frequency"]) / 1000), int(v["bandwidth"])))
			plan = channelplan.for_lines(alpha2(a.get("countrycode")), body)
			if plan is not None:
				plans.append(plan)
				extra["channelplan"] = plan.id
		names = sorted(set(old.get(extra["id"], ())), key=str.casefold)
		if names:
			extra["oldnames"] = "|".join(names)
		lines[n] = line[:-1] + "".join(f' {k}="{_attr(v)}"' for k, v in extra.items()) + ">"
	if plans:
		lines[at:at] = channelplan.xml(plans)
	return "\n".join(lines) + "\n"


def format_cables(networks, created=None, header=None, note=None):
	return _format("cable", networks, CABLE_ALWAYS, CABLE_OPTIONAL, enigma2.CABLE_DEFAULTS, created, header, note)


def format_terrestrial(networks, created=None, header=None, note=None):
	return _format("terrestrial", networks, TERRESTRIAL_ALWAYS, TERRESTRIAL_OPTIONAL, enigma2.TERRESTRIAL_DEFAULTS,
		created, header, note)


def format_atsc(networks, created=None, header=None, note=None):
	return _format("atsc", networks, ATSC_ALWAYS, ATSC_OPTIONAL, enigma2.ATSC_DEFAULTS, created, header, note)


def writer(delivery):
	"""The function that writes the file of a kind (format_cables, format_terrestrial, format_atsc)."""
	return deliveries.pick(delivery, {"cable": format_cables, "terrestrial": format_terrestrial, "atsc": format_atsc})


def parser(delivery):
	"""The function that reads the file of a kind (parse_cables, parse_terrestrial, parse_atsc)."""
	return deliveries.pick(delivery, {"cable": parse_cables, "terrestrial": parse_terrestrial, "atsc": parse_atsc})


def country_of_name(name):
	"""The country (alpha-2) an atsc.xml name starts with, "United States: ..." -> "US"; None for any other name."""
	from ..countries import alpha2
	return alpha2(name.split(":", 1)[0]) if ":" in name else None


def _networks(reading, make):
	"""Networks of an enigma2 reading; a repeated name gets the transponders enigma2 keeps, once."""
	from ..networks import network_key
	from ..countries import alpha2
	out, seen = [], set()
	for name, flags, countrycode in reading.networks:
		if name in seen:
			continue
		seen.add(name)
		key = network_key(alpha2(countrycode), name)
		out.append(Network(key, name, countrycode, flags, [make(v) for v in reading.transponders.get(name, [])]))
	return out


def parse_atsc(data):
	from ..countries import alpha3
	from ..networks import network_key
	out = _networks(enigma2.read_atsc(data), atsc_transponder)
	for net in out:
		country = country_of_name(net.name)
		if country:
			net.key, net.countrycode = network_key(country, net.name), alpha3(country)
	return out


def atsc_transponder(values):
	return AtscTransponder(frequency_hz=values["frequency"], **{k: values[k] for k in enigma2.ATSC_DEFAULTS if k != "frequency"})


def cable_transponder(values):
	return CableTransponder(**{k: values[k] for k in enigma2.CABLE_DEFAULTS})


def terrestrial_transponder(values):
	values = dict(values)
	values["bandwidth"] = BANDWIDTH_ENUM.get(values["bandwidth"], 3)
	return TerrestrialTransponder(**{k: values[k] for k in enigma2.TERRESTRIAL_DEFAULTS})


def parse_cables(data):
	"""-> list of model.Network, read as enigma2 reads the file."""
	return _networks(enigma2.read_cables(data), cable_transponder)


def parse_terrestrial(data):
	return _networks(enigma2.read_terrestrials(data), terrestrial_transponder)


def read(path, delivery):
	"""A downloaded cables.xml / terrestrial.xml (a source): no DOCTYPE or ENTITY (dvbgen/download.py), then read as
	enigma2 reads it."""
	parse = parser(delivery)
	with open(path, "rb") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		data = f.read()
	download.refuse_doctype(data)
	return parse(data)


def parse_layout(text, delivery):
	"""The generator's own reader of a file in the layout above (tag by tag, as dvbgen/formats/satxml.py; independent of
	the enigma2 port, so scripts/checks/enigma2_parse.py can compare the two). -> list of model.Network. Unknown
	attributes are ignored; a transponder without a required attribute or with a value that is no whole number raises
	ValueError."""
	from ..countries import alpha2
	from ..networks import network_key
	make = deliveries.pick(delivery, MAKE)
	element = ROOT[delivery][1]
	attribute = {field: name for name, field in FIELD_OF.get(delivery, {}).items()}
	known = {attribute.get(f.name, f.name): f.name for f in fields(make)}
	needed = [attribute.get(f.name, f.name) for f in fields(make) if f.default is MISSING]
	out, current = [], None
	for n, tag, a, _ in elements(strip_comments(text)[0], element, "transponder"):
		if a is None:
			raise ValueError(f"line {n}: a <{tag}> that can not be read")
		if tag == element:
			current = Network(network_key(alpha2(a.get("countrycode")), a.get("name", "")), a.get("name", ""),
				a.get("countrycode", ""), int(a.get("flags", 0)))
			out.append(current)
		elif current is not None:
			values = {k: v for k, v in a.items() if k in known}  # other attributes: ignored
			missing = [k for k in needed if k not in values]
			if missing:
				raise ValueError(f"line {n}: transponder without {', '.join(missing)}")
			current.transponders.append(make(**{known[k]: int(v) for k, v in values.items()}))
	return out


def delivery_of(data):
	"""The delivery system of an enigma2 XML file: satellite, cable, terrestrial or atsc (None). By its root element, and
	by its first network for <locations>, the root of terrestrial.xml and of atsc.xml (without a network: terrestrial)."""
	head = data[:4096].decode("utf-8", "replace") if isinstance(data, bytes) else data[:4096]
	head = re.sub(r"<!--.*?-->", "", head, flags=re.S)
	if re.search(r"<locations\b[^>]*>\s*<atsc\b", head):
		return "atsc"
	roots = {d.root: d.key for d in deliveries.DELIVERIES if d.key != "atsc"}
	m = re.search(r"<(%s)\b" % "|".join(roots), head)
	return roots[m.group(1)] if m else None


def header_line(text):
	from .satxml import header_line as h
	return h(text)
