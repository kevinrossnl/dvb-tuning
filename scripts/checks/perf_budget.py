#!/usr/bin/env python3
"""Performance budgets of the receiver CLI and a regression measure between commits (docs/maintainers/performance.md).

	python3 scripts/checks/perf_budget.py measure            the measurements as JSON (a fresh process each time)
	python3 scripts/checks/perf_budget.py check              budgets and the regression against the baseline (exit 1)
	python3 scripts/checks/perf_budget.py baseline --write   store the counts of this Python version as the baseline
	python3 scripts/checks/perf_budget.py results PATH       files and bytes per folder of the results branch against their
	                                                         basis: a warning, never a failure (exit 0). PATH: a folder
	                                                         in the layout of the branch, or the JSON of the GitHub API
	                                                         (git/trees/results?recursive=1); with --write: the new basis

The basis is fixed, so two commits are measured on the same input: satellites.xml = tests/data/oe-alliance-satellites.xml
(a snapshot in the repository), cables.xml and terrestrial.xml = synthetic files made here with a fixed seed in the
shape of the results of 2026-12-19 (207 providers with 10355 transponders, 3380 regions with 14402 transponders).
Per list the check of clients/common/channel_lists_update.py that every receiver runs before it installs a download
(validate_satellites, validate_network: XML parsing and every value) is measured:

- time_s: the best of 3 runs (wall clock): only against a wide budget, a CI runner is noisy;
- tracemalloc_peak_kb: the peak of Python's allocations during one check (ElementTree and expat allocate through
  Python, so this is the memory the check needs on a box, without the interpreter itself);
- opcodes: the number of Python bytecode instructions of one check (sys.settrace with opcode events): the same input
  and Python version give the same count on any machine, however busy, so a change of +20% between two commits is a
  real change of the code, not noise. (tracemalloc_peak_kb moves by a few hundred bytes with the hash seed, far
  below the 20%.)

The regression compares opcodes and tracemalloc_peak_kb with tests/data/perf-baseline.json, per Python minor version
(the counts differ between versions; a version without a baseline is reported and not compared). A deliberate change
(a new check that costs more) updates the baseline in the same commit with `baseline --write` for every version in it.

The sizes of the results branch (section "results" of perf-budgets.json) are also measured by every results run
(scripts/results/monitor.py), which reports a folder past its threshold.
"""
import argparse
import json
import random
import re
import subprocess
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUDGETS = ROOT / "scripts" / "checks" / "perf-budgets.json"
BASELINE = ROOT / "tests" / "data" / "perf-baseline.json"
SATELLITES = ROOT / "tests" / "data" / "oe-alliance-satellites.xml"
LISTS = ("satellites", "cables", "terrestrial")
SHAPE = {"cables": (207, 10355), "terrestrial": (3380, 14402)}  # networks, transponders of the results, 2026-12-19
SEED = 20261219


def synthetic(kind, seed=SEED):
	"""A cables.xml or terrestrial.xml in the shape of the results (SHAPE), the same bytes every time."""
	rnd = random.Random(seed)
	networks, transponders = SHAPE[kind]
	per = [transponders // networks + (1 if i < transponders % networks else 0) for i in range(networks)]
	root, element = {"cables": ("cables", "cable"), "terrestrial": ("locations", "terrestrial")}[kind]
	out = ['<?xml version="1.0" encoding="UTF-8"?>', "<!--", "\tFile created on Saturday, 19th of December 2026 00:00:00 [UTC]",
		"-->", f"<{root}>"]
	for n in range(networks):
		name = f"{'Provider' if kind == 'cables' else 'Region'} {n:04d} {'xyz'[n % 3] * (8 + n % 17)}"
		out.append(f'\t<{element} name="{name}" flags="{rnd.choice((0, 1, 5, 9))}">')
		for t in range(per[n]):
			if kind == "cables":
				out.append(f'\t\t<transponder frequency="{113000 + 8000 * ((n + t) % 100)}" symbol_rate="{rnd.choice((6900000, 6875000, 6111000))}"'
					f' fec_inner="0" modulation="{rnd.randint(1, 5)}" />')
			else:
				out.append(f'\t\t<transponder centre_frequency="{474000000 + 8000000 * ((n + t) % 48)}" bandwidth="{rnd.randint(0, 1)}"'
					f' constellation="{rnd.randint(0, 3)}" hierarchy_information="0" system="{rnd.randint(0, 1)}" />')
		out.append(f"\t</{element}>")
	out.append(f"</{root}>")
	return ("\n".join(out) + "\n").encode("utf-8")


def basis():
	return {"satellites": SATELLITES.read_bytes(), "cables": synthetic("cables"), "terrestrial": synthetic("terrestrial")}


def count_opcodes(fn):
	"""Python bytecode instructions executed by fn() (functions called by it included, C code not)."""
	n = [0]

	def tracer(frame, event, arg):
		frame.f_trace_opcodes = True
		if event == "opcode":
			n[0] += 1
		return tracer
	sys.settrace(tracer)
	try:
		fn()
	finally:
		sys.settrace(None)
	return n[0]


def measure_in_this_process():
	sys.path.insert(0, str(ROOT / "clients" / "common"))
	import channel_lists_update as c
	out = {"python": "%d.%d" % sys.version_info[:2], "lists": {}}
	count_opcodes(lambda: None)  # Python 3.12 counts nothing in the first traced call; prime it
	for kind, data in basis().items():
		check = (lambda d=data: c.validate_satellites(d)) if kind == "satellites" else (lambda d=data, k=kind: c.validate_network(d, k))
		info = check()  # warm-up: regular expressions compiled, modules loaded
		times = []
		for _ in range(3):
			t0 = time.perf_counter()
			check()
			times.append(time.perf_counter() - t0)
		tracemalloc.start()
		check()
		peak = tracemalloc.get_traced_memory()[1]
		tracemalloc.stop()
		out["lists"][kind] = {"bytes": len(data), "transponders": info["transponders"], "time_s": round(min(times), 4),
			"tracemalloc_peak_kb": peak // 1024, "opcodes": count_opcodes(check)}
	return out


def measure():
	"""The measurements in a fresh interpreter (no compiled regular expressions or caches of other tests)."""
	r = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), "measure"], capture_output=True, text=True,
		timeout=600)
	if r.returncode != 0:
		raise RuntimeError("perf_budget.py measure failed: " + r.stderr[-2000:])
	return json.loads(r.stdout)


def load(path):
	return json.loads(Path(path).read_text(encoding="utf-8"))


def budget_problems(m, budgets):
	out = []
	for kind, values in m["lists"].items():
		b = budgets["cli"][kind]
		if values["time_s"] > b["time_s"]:
			out.append(f"{kind}: the check took {values['time_s']} s, budget {b['time_s']} s")
		if values["tracemalloc_peak_kb"] > b["tracemalloc_peak_kb"]:
			out.append(f"{kind}: the check needed {values['tracemalloc_peak_kb']} KB at its peak, budget {b['tracemalloc_peak_kb']} KB")
	return out


def regression(m, baseline, limit):
	"""-> (problems, notes): a count more than limit above the baseline of this Python version is a problem; one more
	than limit below it a note (the baseline can be lowered)."""
	problems, notes = [], []
	base = baseline.get("python", {}).get(m["python"])
	if base is None:
		notes.append(f"no baseline for Python {m['python']}: not compared (perf_budget.py baseline --write with that version)")
		return problems, notes
	for kind, values in m["lists"].items():
		for key in ("opcodes", "tracemalloc_peak_kb"):
			old, new = base[kind][key], values[key]
			change = (new - old) / old if old else 0
			text = f"{kind} {key}: {old} -> {new} ({change:+.1%}) on Python {m['python']}"
			if change > limit:
				problems.append(text + f", more than +{limit:.0%}")
			elif change < -limit:
				notes.append(text + ": faster or smaller, the baseline can be lowered")
	return problems, notes


def results_folder(path):
	"""The folder a file of the results branch counts for: formats/<format>, the first folder of the other files, or
	"top level" (also formats/README.md and the like)."""
	parts = path.split("/")
	if len(parts) == 1 or (parts[0] == "formats" and len(parts) == 2):
		return "top level"
	return "/".join(parts[:2]) if parts[0] == "formats" else parts[0]


def results_sizes(files):
	"""{folder: {"files", "bytes"}} of the (path, size) pairs of the results branch, sorted by folder."""
	out = {}
	for path, size in files:
		entry = out.setdefault(results_folder(path), {"files": 0, "bytes": 0})
		entry["files"] += 1
		entry["bytes"] += size
	return dict(sorted(out.items()))


def tree_files(tree):
	"""The (path, size) pairs of an answer of the GitHub API (git/trees/<branch>?recursive=1)."""
	if tree.get("truncated"):
		raise ValueError("the list of files is cut off by the API")
	return [(x["path"], x["size"]) for x in tree["tree"] if x["type"] == "blob"]


def results_files(path):
	path = Path(path)
	if path.is_dir():
		return [(f.relative_to(path).as_posix(), f.stat().st_size) for f in sorted(path.rglob("*")) if f.is_file()]
	return tree_files(load(path))


def results_problems(sizes, budget):
	"""-> (problems, notes) of results_sizes() against the section "results" of perf-budgets.json. A problem: (folder,
	"files" or "bytes", value, threshold), the threshold being the basis times "limit"; a note: a folder without basis."""
	problems, notes = [], []
	for folder, values in sizes.items():
		base = budget["folders"].get(folder)
		if base is None:
			notes.append(f"{folder}: {values['files']} files, {values['bytes']} bytes, no basis yet "
				"(perf_budget.py results PATH --write)")
			continue
		for key in ("files", "bytes"):
			threshold = int(base[key] * budget["limit"])
			if values[key] > threshold:
				problems.append((folder, key, values[key], threshold))
	return problems, notes


def results_command(path, write):
	sizes, budgets = results_sizes(results_files(path)), load(BUDGETS)
	if write:
		budgets["results"].update(folders=sizes, measured=time.strftime("%Y-%m-%d", time.gmtime()))
		text = json.dumps(budgets, indent=1) + "\n"
		# one line per folder or list, as the file is written by hand
		text = re.sub(r"\{\n\s+(\"[a-z_]+\": [\d.]+),\n\s+(\"[a-z_]+\": [\d.]+)\n\s+\}", r"{\1, \2}", text)
		BUDGETS.write_text(text, encoding="utf-8")
	for folder, v in sizes.items():
		print(f"{folder}: {v['files']} files, {v['bytes']} bytes")
	print(f"total: {sum(v['files'] for v in sizes.values())} files, {sum(v['bytes'] for v in sizes.values())} bytes")
	problems, notes = results_problems(sizes, budgets["results"])
	for line in notes:
		print("note: " + line)
	for folder, key, value, threshold in problems:
		print(f"::warning::results branch, {folder}: {value} {key}, more than {threshold}")
	return 0


def main(argv=None):
	p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
	p.add_argument("command", choices=("measure", "check", "baseline", "results"))
	p.add_argument("path", nargs="?", help="with results: the folder or the JSON of the API")
	p.add_argument("--write", action="store_true", help="with baseline and results: write it")
	a = p.parse_args(argv)
	if (a.command == "results") != (a.path is not None):
		p.error("results needs a path, the other commands take none")
	if a.command == "results":
		return results_command(a.path, a.write)
	if a.command == "measure":
		print(json.dumps(measure_in_this_process(), sort_keys=True))
		return 0
	m = measure()
	if a.command == "baseline":
		data = load(BASELINE) if BASELINE.exists() else {"about": "", "python": {}}
		data["python"][m["python"]] = {k: {"opcodes": v["opcodes"], "tracemalloc_peak_kb": v["tracemalloc_peak_kb"]}
			for k, v in m["lists"].items()}
		text = json.dumps(data, indent=1, sort_keys=True) + "\n"
		if a.write:
			BASELINE.write_text(text, encoding="utf-8")
		print(text, end="")
		return 0
	budgets = load(BUDGETS)
	problems = budget_problems(m, budgets)
	reg, notes = regression(m, load(BASELINE), budgets["regression_limit"])
	print(json.dumps(m, indent=1, sort_keys=True))
	for line in notes:
		print("note: " + line)
	for line in problems + reg:
		print("error: " + line)
	return 1 if problems or reg else 0


if __name__ == "__main__":
	sys.exit(main())
