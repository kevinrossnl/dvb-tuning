"""Differential and property tests of the parsers.

The project has several readers of the same formats, each with its own rules: the pull request check
(scripts/checks/receiver_pr.py check_lamedb), the generator's source reader (dvbgen/sources/lamedb.py) and the port of
enigma2's reader (dvbgen/formats/lamedb5.py) for lamedb5; the generator's line reader (dvbgen/formats/satxml.py, networkxml.py
parse_layout) and the port of enigma2's XML reader (dvbgen/formats/enigma2.py) for satellites.xml, cables.xml and
terrestrial.xml; and the feed and dtv-scan-tables readers. Example tests miss the inputs where they disagree, so these
tests make many valid and almost valid inputs with a seeded random generator (only the standard library; the same
inputs on every run) and check properties that must hold for every one of them:

1. a lamedb5 the check accepts is read by the generator exactly as enigma2 reads it: one transponder per t: line the
   check counted, among them the one enigma2 keeps per channel, and the same services;
2. lamedb5.dumps -> lamedb5.read -> lamedb5.compare finds no difference;
3. satxml.format -> enigma2.read (and -> satxml.parse) gives back what was written; the same for cables.xml and
   terrestrial.xml;
4. no input makes a reader raise anything but ValueError (a damaged file is refused or reported, never a crash).

A failing case is printed with its seed, so it can be repeated.
"""
import json
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "checks"))
import receiver_pr as check_receiver_pr  # noqa: E402

from dvbgen.formats import enigma2, lamedb5, networkxml, satxml  # noqa: E402
from dvbgen import feed, services  # noqa: E402
from dvbgen.model import (CableTransponder, Network, Satellite, TerrestrialTransponder, Transponder,  # noqa: E402
	band_position, normalize_pls)
from dvbgen.sources import dtv_scan_tables, lamedb  # noqa: E402

CASES = 400  # per property; the whole file runs in a few seconds
DATA = ROOT / "tests" / "data"
NAME_CHARS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .-+&'()/!äöüßéñøЖДя中文😀"
LINE_BREAKS = [" ", " ", "\x85", "\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\r"]  # str.splitlines() splits on all


def text_of(rnd, low, high, chars=NAME_CHARS):
	return "".join(rnd.choice(chars) for _ in range(rnd.randint(low, high))).strip() or "x"


# --- 1. lamedb5: check, generator and enigma2 agree ---------------------------------------------------------------

def satellite_line(rnd, used):
	"""(t: line, its channel key, its position as the check sees it)."""
	band = rnd.choice(["Ku", "Ku", "Ku", "C", "Ka"])
	freq = {"Ku": rnd.randint(10700, 12750), "C": rnd.randint(3400, 4200), "Ka": rnd.randint(17300, 21200)}[band] * 1000
	real = rnd.choice([192, 130, 282, 235, 48, 0, -50, -300, -1799, 1800])
	stored = band_position(real, freq)
	if stored < 0 and rnd.random() < 0.5:
		stored += 3600  # enigma2 writes west as 3600 - x
	system = rnd.randint(0, 1)
	fields = (f"{freq}:{rnd.randint(1000, 45000) * 1000}:{rnd.randint(0, 3)}:{rnd.randint(0, 9)}:{stored}:2:0:{system}:"
		f"{rnd.randint(1, 2) if system else 1}:0:2")
	extra = ""
	if system and rnd.random() < 0.3:
		extra += f",MIS/PLS:{rnd.randint(-1, 255)}:{rnd.randint(0, 262143)}:{rnd.randint(0, 1)}"
	if system and rnd.random() < 0.15:
		extra += f",T2MI:{rnd.randint(0, 255)}:{rnd.randint(0, 8191)}"
	position, tp = lamedb.transponder(fields)
	while True:
		tsid, onid = rnd.randint(1, 0xFFFF), rnd.randint(1, 0xFFFF)
		if (tsid, onid) not in used:
			used.add((tsid, onid))
			break
	ns = rnd.choice(sorted(check_receiver_pr.sat_namespaces(position, tp, tsid, onid)))
	return f"t:{ns:08x}:{tsid:04x}:{onid:04x},s:{fields}{extra}", (ns, tsid, onid)


def receiver_scan(rnd):
	"""Lines of a lamedb5 as the plugin sends it (valid), before the near-valid changes of mutate()."""
	used, lines, service_lines, lcn_lines = set(), ["eDVB services /5/", check_receiver_pr.COMMENT], [], []
	for _ in range(rnd.randint(1, 6)):
		line, (ns, tsid, onid) = satellite_line(rnd, used)
		lines.append(line)
		sids = rnd.sample(range(1, 0x10000), rnd.randint(0, 3))
		for sid in sids:
			name = text_of(rnd, 1, 30, NAME_CHARS.replace('"', ""))
			provider = text_of(rnd, 1, 12, NAME_CHARS.replace(",", "")) if rnd.random() < 0.6 else ""
			service_lines.append(f's:{sid:04x}:{ns:08x}:{tsid:04x}:{onid:04x}:{rnd.choice([1, 2, 25, 31])}:0:0,"{name}"'
				+ (f",p:{provider}" if provider else ""))
			if rnd.random() < 0.3:
				lcn_lines.append(f"l:{sid:04x}:{ns:08x}:{tsid:04x}:{onid:04x}:{rnd.randint(1, 999)}")
	return lines + service_lines + lcn_lines


def mutate(rnd, lines):
	"""Almost valid changes a contributor (or a mistake) can make; some are refused by the check, some are not."""
	lines = list(lines)
	kind = rnd.choice(["none", "join", "crlf", "long_name", "trailing", "blank", "duplicate", "fewer", "space", "two"])
	body = range(2, len(lines))
	if kind == "join" and len(lines) > 3:
		i = rnd.choice(range(2, len(lines) - 1))
		lines[i:i + 2] = [lines[i] + rnd.choice(LINE_BREAKS) + lines[i + 1]]
	elif kind == "crlf":
		lines = [line + "\r" for line in lines]
	elif kind == "long_name":
		chars = rnd.choice(["😀", "Ж", "a"])
		services_ = [i for i in body if lines[i].startswith("s:")]
		if services_:
			i = rnd.choice(services_)
			lines[i] = lines[i].split(",", 1)[0] + ',"' + chars * 255 + '"'
	elif kind == "trailing":
		i = rnd.choice(body)
		lines[i] += rnd.choice([" ", "\t", "  "])
	elif kind == "blank":
		lines.insert(rnd.choice(body), rnd.choice(["", " ", check_receiver_pr.COMMENT]))
	elif kind == "duplicate":
		ts = [i for i in body if lines[i].startswith("t:")]
		i = rnd.choice(ts)
		lines.insert(i + 1, lines[i])
	elif kind == "fewer":
		ts = [i for i in body if lines[i].startswith("t:")]
		i = rnd.choice(ts)
		head, fe = lines[i].split(",s:", 1)
		fields = fe.split(",", 1)[0].split(":")
		lines[i] = head + ",s:" + ":".join(fields[:rnd.choice([7, 8, 10])])
	elif kind == "space":
		i = rnd.choice(body)
		lines[i] = " " + lines[i]
	elif kind == "two":
		return mutate(rnd, mutate(rnd, lines))
	return lines


def enigma2_view(text):
	"""What a receiver keeps of the file: {channel: values} of the satellite transponders and the set of named
	services on them (name and provider as the generator stores them, services.clean)."""
	reading = lamedb5.read(text)
	channels = {k: v for k, (letter, v) in reading.channels.items() if letter == "s"}
	named = {(sid, ns, tsid, onid, stype, services.clean(d["name"]), services.clean(d["provider"], True))
		for (sid, ns, tsid, onid, stype), d in reading.services.items()
		if d["name"] and (ns, tsid, onid) in channels}
	return channels, named


def expected_transponder(values):
	"""The transponder the generator should vote for, from what enigma2 keeps."""
	tp = Transponder(frequency=values["frequency"], polarization=values["polarization"] & 3, symbol_rate=values["symbol_rate"],
		fec_inner=values["fec_inner"], system=values["system"], modulation=values["modulation"])
	if values["system"] == 1:  # enigma2 tunes MIS and T2MI only for DVB-S2
		if values["is_id"] not in (-1, 255):
			tp.is_id, tp.pls_mode, tp.pls_code = values["is_id"], values["pls_mode"], values["pls_code"]
			normalize_pls(tp)
		if values["t2mi_plp_id"] >= 0 and values["t2mi_plp_id"] != 4096:
			tp.t2mi_plp_id = values["t2mi_plp_id"]
			tp.t2mi_pid = values["t2mi_pid"] if values["t2mi_pid"] != 4096 else None
	return tp


def generator_view(text):
	found = lamedb.parse(text, "account/box", "account/box")
	channels = {}
	for o in found:
		channels.setdefault((o.namespace, o.tsid, o.onid), []).append(o)
	named = {(s.sid, ns, tsid, onid, s.service_type, services.clean(s.name), services.clean(s.provider, True))
		for (ns, tsid, onid), group in channels.items() for o in group for s in o.services}
	return found, channels, named


def comparable(tp):
	"""DVB-S: modulation, MIS and T2MI are not tuned, so they do not count."""
	if tp.system == 1:
		return tp
	return Transponder(tp.frequency, tp.polarization, tp.symbol_rate, tp.fec_inner, tp.system)


def disagreement(text, transponders):
	"""Why the generator does not read an accepted file as enigma2 does, or None. transponders: the number of t: lines
	the check counted. Two t: lines with one channel ID are kept by the generator (the plugin sends a carrier found with
	and without T2MI as two lines, both are observations); enigma2 keeps the later one, which must be one of them."""
	channels, named = enigma2_view(text)
	found, got, got_named = generator_view(text)
	if len(found) != transponders or set(got) != set(channels):
		return f"transponders: generator {len(found)} {sorted(got)}, check {transponders}, enigma2 {sorted(channels)}"
	for key, values in channels.items():
		want = comparable(expected_transponder(values))
		if not any(o.position % 3600 == values["orbital_position"] and comparable(o.transponder) == want for o in got[key]):
			return f"{key}: generator {[(o.position, o.transponder) for o in got[key]]}, enigma2 {values['orbital_position']} {want}"
	if got_named != named:
		return f"services: generator {sorted(got_named - named)[:3]} more, {sorted(named - got_named)[:3]} fewer"
	return None


def test_a_scan_the_check_accepts_is_read_by_the_generator_as_enigma2_reads_it():
	accepted = mutated_accepted = 0
	failures = []
	for seed in range(CASES):
		rnd = random.Random(seed)
		original = receiver_scan(rnd)
		lines = mutate(rnd, original)
		text = "\n".join(lines) + "\n"
		problems, found = [], {}
		check_receiver_pr.check_lamedb(text.encode("utf-8"), problems, found=found)
		if problems:
			continue
		accepted += 1
		mutated_accepted += lines != original
		why = disagreement(text, found.get("transponders"))
		if why is None and found.get("services") != len(enigma2_view(text)[1]):
			why = f"the check counts {found.get('services')} services, enigma2 keeps {len(enigma2_view(text)[1])}"
		if why:
			failures.append(f"seed {seed}: {why}\n{text!r}"[:1500])
	assert not failures, f"{len(failures)} accepted files read differently, e.g.\n" + "\n".join(failures[:3])
	assert accepted > CASES // 2 and mutated_accepted > CASES // 10  # the generator makes enough accepted files


def test_the_check_refuses_what_enigma2_would_cut_or_split():
	"""Lines the generator above made are refused: two t: lines joined by a line break that only
	str.splitlines() knows, and a line longer than enigma2's fgets buffer (1023 bytes)."""
	rnd = random.Random(1)
	lines = receiver_scan(rnd)
	t = [line for line in lines if line.startswith("t:")]
	for sep in LINE_BREAKS[:-1]:
		problems = []
		check_receiver_pr.check_lamedb(("eDVB services /5/\n" + t[0] + sep + satellite_line(rnd, set())[0] + "\n").encode(), problems)
		assert problems, repr(sep)
	head = t[0]
	ns, tsid, onid = head[2:10], head[11:15], head[16:20]
	problems = []
	check_receiver_pr.check_lamedb(("eDVB services /5/\n" + head + f'\ns:0001:{ns}:{tsid}:{onid}:1:0:0,"' + "😀" * 255 + '"\n').encode(), problems)
	assert any("1023" in p for p in problems), problems


# --- 2. lamedb5 writer and reader ---------------------------------------------------------------------------------

def services_json(rnd):
	transponders, used = [], set()
	for _ in range(rnd.randint(1, 5)):
		line, (ns, tsid, onid) = satellite_line(rnd, used)
		position, tp = lamedb.transponder(line.split(",s:", 1)[1].split(",", 1)[0])
		item = {"namespace": f"{ns:08x}", "tsid": tsid, "onid": onid, "position": position, "frequency": tp.frequency,
			"polarization": "HVLR"[tp.polarization], "symbol_rate": tp.symbol_rate,
			"fec": {v: k for k, v in services.FEC.items()}.get(tp.fec_inner, "auto"), "system": ["DVB-S", "DVB-S2"][tp.system],
			"modulation": {v: k for k, v in services.MODULATIONS.items()}.get(tp.modulation, "auto"), "services": []}
		if tp.system == 1 and rnd.random() < 0.4:
			item.update(is_id=rnd.randint(0, 255), pls_mode=rnd.randint(0, 1), pls_code=rnd.randint(0, 262143))
		if tp.system == 1 and rnd.random() < 0.2:
			item.update(t2mi_plp_id=rnd.randint(0, 255), t2mi_pid=rnd.randint(0, 8191))
		for sid in sorted(rnd.sample(range(1, 0x10000), rnd.randint(0, 4))):
			raw = "".join(rnd.choice(NAME_CHARS + '",\t\n \x86\x00') for _ in range(rnd.randint(1, 140)))
			item["services"].append({"sid": sid, "name": services.clean(raw) or "x", "type": rnd.choice([1, 2, 25]),
				"provider": services.clean(raw[::-1], True)})
		transponders.append(item)
	return {"format": "dvb-tuning-services", "version": 1, "delivery": "satellite", "group": "x", "generated": "2026-12-14",
		"summary": {}, "transponders": transponders}


def test_lamedb5_written_by_the_generator_is_read_back_by_enigma2_unchanged():
	for seed in range(CASES):
		data = services_json(random.Random(seed))
		text = lamedb5.dumps(data)
		assert lamedb5.compare(lamedb5.read(text), data) == [], f"seed {seed}"


# --- 3. satellites.xml, cables.xml and terrestrial.xml: writer, generator reader and enigma2 ----------------------

def random_satellites(rnd):
	out, positions = [], rnd.sample(range(-1800, 1801), rnd.randint(1, 6))
	for position in positions:
		sat = Satellite(position=position, name=text_of(rnd, 1, 30, NAME_CHARS + '"<>&'), flags=rnd.randint(0, 15))
		for _ in range(rnd.randint(0, 6)):
			system = rnd.randint(0, 1)
			tp = Transponder(frequency=rnd.randint(3000000, 21200000), polarization=rnd.randint(0, 3),
				symbol_rate=rnd.randint(1000000, 45000000), fec_inner=rnd.randint(0, 10), system=system,
				modulation=rnd.randint(0, 5))
			if rnd.random() < 0.3:
				tp.is_id = rnd.randint(0, 255)
				tp.pls_mode, tp.pls_code = rnd.choice([(None, None), (1, rnd.randint(1, 262143)), (2, rnd.randint(0, 262143))])
			if rnd.random() < 0.2:
				tp.t2mi_plp_id, tp.t2mi_pid = rnd.randint(0, 255), rnd.choice([None, rnd.randint(0, 8191)])
			sat.transponders.append(tp)
		out.append(sat)
	return out


def test_satellites_xml_reads_back_as_written_by_both_readers():
	for seed in range(CASES):
		satellites = random_satellites(random.Random(seed))
		text = satxml.format(satellites, header="File created by a test")
		assert enigma2.compare(enigma2.read(text), satellites) == [], f"seed {seed}"
		problems = []
		assert satxml.parse(text, problems=problems) == satellites and problems == [], f"seed {seed}"


def random_networks(rnd, delivery):
	out = []
	for n in range(rnd.randint(1, 4)):
		net = Network(key=f"x-{n}", name=text_of(rnd, 1, 30, NAME_CHARS + '"<>&') + f" {n}", countrycode=rnd.choice(["", "DEU", "NLD"]),
			flags=rnd.randint(0, 15))
		for _ in range(rnd.randint(0, 5)):
			if delivery == "cable":
				net.transponders.append(CableTransponder(frequency=rnd.randint(47000, 999999), symbol_rate=rnd.randint(900000, 7200000),
					modulation=rnd.randint(0, 5), fec_inner=rnd.randint(0, 9), inversion=rnd.randint(0, 2), system=rnd.randint(0, 1)))
			else:
				net.transponders.append(TerrestrialTransponder(centre_frequency=rnd.randint(47000, 999999) * 1000,
					bandwidth=rnd.choice([0, 1, 2, 3, 4, 5, 6]), constellation=rnd.randint(0, 4), code_rate_hp=rnd.randint(0, 7),
					code_rate_lp=rnd.randint(0, 7), guard_interval=rnd.randint(0, 7), transmission_mode=rnd.randint(0, 6),
					hierarchy_information=rnd.randint(0, 4), inversion=rnd.randint(0, 2), system=rnd.choice([-1, 0, 1]),
					plp_id=rnd.randint(0, 255)))
		out.append(net)
	return out


@pytest.mark.parametrize("delivery", ["cable", "terrestrial"])
def test_cables_and_terrestrial_xml_read_back_as_written_by_both_readers(delivery):
	write = networkxml.format_cables if delivery == "cable" else networkxml.format_terrestrial
	read = networkxml.parse_cables if delivery == "cable" else networkxml.parse_terrestrial
	for seed in range(CASES // 2):
		networks = random_networks(random.Random(seed), delivery)
		text = write(networks, header="File created by a test")
		reading = enigma2.READERS[delivery](text)
		assert enigma2.compare_networks(reading, networks) == [], f"seed {seed}"
		assert [(n.name, n.flags, n.countrycode, n.transponders) for n in read(text.encode())] == \
			[(n.name, n.flags, n.countrycode, n.transponders) for n in networks], f"seed {seed}"
		assert [(n.name, n.transponders) for n in networkxml.parse_layout(text, delivery)] == \
			[(n.name, n.transponders) for n in networks], f"seed {seed}"


# --- 4. no reader crashes on damaged input ------------------------------------------------------------------------

TOKENS = ['"', "<", ">", "/>", "<!--", "-->", ":", ",", "=", "&", "&amp;", "\n", "\r", " ", "\x00", "-1", "0x1f",
	"99999999999999999999", " ", "\t", "<sat", "<transponder ", 'position="', 'frequency="', "t:", "s:", "l:", "[", "]",
	"{", "}", "null", "[]", "{}", "true", "😀", "\udcff"]


def damage(rnd, text):
	for _ in range(rnd.randint(1, 6)):
		if not text:
			text = rnd.choice(TOKENS)
			continue
		i = rnd.randrange(len(text))
		j = min(len(text), i + rnd.randint(1, 40))
		action = rnd.randrange(5)
		if action == 0:
			text = text[:i] + text[j:]
		elif action == 1:
			text = text[:i] + rnd.choice(TOKENS) + text[i:]
		elif action == 2:
			text = text[:i] + text[i:j] * 2 + text[j:]
		elif action == 3:
			text = text[:i] + "".join(rnd.choice("0123456789-") if c.isdigit() else c for c in text[i:j]) + text[j:]
		else:
			text = text[:i] + text[i:j][::-1] + text[j:]
	return text


def _sample_xml(delivery):
	rnd = random.Random(7)
	if delivery == "satellite":
		return satxml.format(random_satellites(rnd), header="test")
	return (networkxml.format_cables if delivery == "cable" else networkxml.format_terrestrial)(random_networks(rnd, delivery), header="test")


def _sample_feed():
	satellites = random_satellites(random.Random(3))
	from dvbgen.model import Observation
	found = [Observation(source="f", position=s.position, satellite=s.name, transponder=t) for s in satellites for t in s.transponders]
	return feed.dumps(found, "f", "2026-12-14")


SAMPLES = {
	"satellites.xml": lambda: _sample_xml("satellite"),
	"cables.xml": lambda: _sample_xml("cable"),
	"terrestrial.xml": lambda: _sample_xml("terrestrial"),
	"lamedb5": lambda: "\n".join(receiver_scan(random.Random(5))) + "\n",
	"lamedb5-sample": lambda: (DATA / "lamedb5-services-sample").read_text(encoding="utf-8")[:6000],
	"feed": _sample_feed,
	"dtv-c": lambda: "[CHANNEL]\n\tDELIVERY_SYSTEM = DVBC/ANNEX_A\n\tFREQUENCY = 474000000\n\tSYMBOL_RATE = 6900000\n"
		"\tINNER_FEC = NONE\n\tMODULATION = QAM/256\n\tINVERSION = AUTO\n",
	"dtv-t": lambda: "[CHANNEL]\n\tDELIVERY_SYSTEM = DVBT2\n\tFREQUENCY = 474000000\n\tBANDWIDTH_HZ = 8000000\n"
		"\tCODE_RATE_HP = AUTO\n\tCODE_RATE_LP = AUTO\n\tMODULATION = QAM/AUTO\n\tTRANSMISSION_MODE = AUTO\n"
		"\tGUARD_INTERVAL = AUTO\n\tHIERARCHY = NONE\n\tSTREAM_ID = 0\n",
}

READERS = {
	"satxml.parse": ("satellites.xml", lambda t: satxml.parse(t, problems=[])),
	"enigma2.read": ("satellites.xml", enigma2.read),
	"enigma2.read_cables": ("cables.xml", enigma2.read_cables),
	"enigma2.read_terrestrials": ("terrestrial.xml", enigma2.read_terrestrials),
	"networkxml.parse_cables": ("cables.xml", lambda t: networkxml.parse_cables(t.encode("utf-8", "surrogatepass"))),
	"networkxml.parse_layout cable": ("cables.xml", lambda t: networkxml.parse_layout(t, "cable")),
	"networkxml.parse_layout terrestrial": ("terrestrial.xml", lambda t: networkxml.parse_layout(t, "terrestrial")),
	"lamedb.parse": ("lamedb5", lambda t: lamedb.parse(t, "a/b", "a/b", {"cable": ("NL-x", "x"), "terrestrial": ("NL-y", "y")})),
	"lamedb.parse sample": ("lamedb5-sample", lambda t: lamedb.parse(t, "a/b", "a/b")),
	"lamedb.check_format": ("lamedb5", lamedb.check_format),
	"lamedb5.read": ("lamedb5", lamedb5.read),
	"lamedb5.read sample": ("lamedb5-sample", lamedb5.read),
	"check_lamedb": ("lamedb5", lambda t: check_receiver_pr.check_lamedb(t.encode("utf-8", "surrogatepass"), [], {"satellite", "cable", "terrestrial"})),
	"check_lamedb sample": ("lamedb5-sample", lambda t: check_receiver_pr.check_lamedb(t.encode("utf-8", "surrogatepass"), [])),
	"feed.loads": ("feed", feed.loads),
	"dtv_scan_tables.parse_network_file cable": ("dtv-c", lambda t: dtv_scan_tables.parse_network_file(t, "de-Kabel", "dtv", "cable")),
	"dtv_scan_tables.parse_network_file terrestrial": ("dtv-t", lambda t: dtv_scan_tables.parse_network_file(t, "de-Berlin", "dtv", "terrestrial")),
}


def _json_values(rnd, text):
	"""A feed with one value replaced by another JSON type (list, object, null, text, a float)."""
	data = json.loads(text)
	items = data["observations"]
	if items:
		record = rnd.choice(items)
		key = rnd.choice(sorted(record))
		record[key] = rnd.choice([[], {}, None, "x", 1.5, -1, True, ["H"]])
	return json.dumps(data)


@pytest.mark.parametrize("name", sorted(READERS))
def test_no_reader_raises_anything_but_value_error(name):
	sample_name, read = READERS[name]
	sample = SAMPLES[sample_name]()
	read(sample)  # the undamaged sample is read without an error
	failures = []
	for seed in range(CASES):
		rnd = random.Random(seed)
		text = _json_values(rnd, sample) if sample_name == "feed" and seed % 2 else damage(rnd, sample)
		try:
			read(text)
		except ValueError:
			pass
		except Exception as e:  # noqa: BLE001 - this is what the test looks for
			failures.append(f"seed {seed}: {type(e).__name__}: {e}")
	assert not failures, f"{name}: {len(failures)} inputs raise something else than ValueError, e.g. " + "; ".join(failures[:3])
