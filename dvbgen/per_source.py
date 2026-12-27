"""One satellites.xml per source, next to the combined one: what each open source and each feed says on its own.

Only the sources listed in SOURCES get a file (the channel lists and the feeds); receiver
scans never do: one file per receiver would make the list long once many people take part, and the scans are already
in inputs/receivers/ of the main branch.

What a file contains (docs/how-it-works/per-source-files.md, "One file per source"):
- every line of that source that the generator read, with the values as the source gives them;
- positions after the normal alignment (the same as in the combined file, so the files can be compared line by line);
- the satellite name the source uses at that position (for feeds: the name in the feed);
- lines the source lists twice with exactly the same values only once, and lines enigma2 would drop (frequency or
  symbol rate 0) left out, so every file passes the same enigma2 reading check as the combined file.
The writer is the one of the combined output (dvbgen/outputs.py), so the layout is that of the combined file.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone

from . import outputs
from .formats import satxml
from .model import FOLDERS, SATELLITE, Satellite

DIRECTORY = "sources/" + FOLDERS[SATELLITE]  # in the results branch: sources/satellites


@dataclass(frozen=True)
class SourceInfo:
	title: str
	origin: str  # where the data comes from
	licence: str  # licence of the file (Markdown allowed in origin and licence)


SOURCES = {
	"settings-openpli-community": SourceInfo("Channel list HansSettings (lamedb transponders)",
		"[HansSettings](https://gitlab.openpli.org/openpli/hanssettings), the lamedb of e2_hanssettings_9e_13e_19e_23e_28e_AND_rotating",
		"[CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/), by HansSettings: attribution required, no commercial use"),
	"lyngsat": SourceInfo("LyngSat feed", "the feed `inputs/feeds/lyngsat.json`: transponder values the maintainers take from the "
		"public website lyngsat.com", "the terms of lyngsat.com apply to its data; the transponder parameters are shared as facts"),
	"kingofsat": SourceInfo("KingOfSat feed", "the feed `inputs/feeds/kingofsat.json`: transponder values the maintainers take from the "
		"public website kingofsat.net", "the terms of kingofsat.net apply to its data; the transponder parameters are shared as facts"),
	"sat-si": SourceInfo("Operators' lists from the signal", "the feed `inputs/feeds/sat-si.json`: the transponder lists satellite "
		"operators broadcast themselves, unencrypted (per transponder its own row in the NIT, the NIT of SES, FastScan of M7 Group), "
		"read with a receiver",
		"service information broadcast in the clear (ETSI EN 300 468); the transponder parameters are shared as facts"),
}


def eligible(name, groups=None):
	"""Does this source get its own file? Known sources only, never a receiver scan (a member of a group)."""
	return name in SOURCES and not (groups or {}).get(name)


def satellites_of(result, name):
	"""The satellites of one source, from the aligned observations in a combine() result."""
	by_position = defaultdict(list)
	names = defaultdict(Counter)
	for c in result.clusters:
		for o in c.observations:
			if o.source == name and o.delivery == SATELLITE:
				by_position[c.position].append(o)
				names[c.position][o.satellite] += 1
	satellites, dropped = [], 0
	for position in sorted(by_position):
		seen, tps = set(), []
		for o in sorted(by_position[position], key=lambda o: (o.transponder.frequency, o.index)):
			tp = o.transponder
			if not tp.frequency or not tp.symbol_rate:
				dropped += 1
				continue
			key = tuple(sorted(vars(tp).items()))
			if key in seen:
				continue
			seen.add(key)
			tps.append(tp)
		if tps:
			name_here = result.positions.get(position, {}).get(name) or names[position].most_common(1)[0][0]
			satellites.append(Satellite(position, name_here, 1, tps))
	return satellites, dropped


def header(name, created=None):
	info = SOURCES[name]
	when = satxml.created_line(created or datetime.now(timezone.utc))
	# One line, plain text: the comment of satellites.xml. "--" is not allowed in an XML comment.
	licence = info.licence.replace("[", "").replace("]", "").split("(http")[0].strip()
	return f"File created on {when} from the source {name} only ({info.title}; licence: {licence})".replace("--", "-")


def write_all(result, directory, groups=None, created=None):
	"""Write <directory>/<source>.xml for every eligible source. -> [(name, satellites, transponders, dropped)]."""
	import os
	os.makedirs(directory, exist_ok=True)  # NOSONAR - path from the caller (command line or workflow), not from external data
	written = []
	for name in result.sources:
		if not eligible(name, groups):
			continue
		sats, dropped = satellites_of(result, name)
		text = outputs.output_for(SATELLITE).write(sats, header=header(name, created))
		with open(os.path.join(directory, f"{name}.xml"), "w", encoding="utf-8") as file:  # NOSONAR - name of a registered source, never a receiver
			file.write(text)
		written.append((name, len(sats), sum(len(s.transponders) for s in sats), dropped))
	return written


def markdown(written, prefix=DIRECTORY):
	"""Section of the report: the files, with origin and licence."""
	lines = ["## One file per source", "",
		"What every open list and feed says on its own, in the same layout as satellites.xml: the lines as the source "
		"gives them, positions aligned like the combined file, the satellite names of that source. Receiver scans have no "
		"file of their own.", ""]
	if not written:
		return lines + ["None.", ""]
	lines += ["| File | Satellites | Transponders | Source | Licence |", "|---|---|---|---|---|"]
	for name, sats, tps, _ in written:
		info = SOURCES[name]
		lines.append(f"| [{prefix}/{name}.xml]({prefix}/{name}.xml) | {sats} | {tps} | {info.origin} | {info.licence} |")
	return lines + [""]
