#!/usr/bin/env python3
"""One dated release of the lists per week, so an image can build with a fixed version (docs/maintainers/releases.md,
"Weekly releases of the lists"). Off until the repository variable RESULTS_VERSIONS is true.

	results/weekly_release.py OUT_DIR --repo OWNER/NAME [--today YYYY-MM-DD] [--dry-run]

Runs after every publication and looks itself whether there is something to do: the first run of a week (Monday to
Sunday, UTC) makes the release lists-YYYY-MM-DD, normally the daily run of Monday. The releases on GitHub are its only
memory, so when Monday was missed or failed the next run of that week makes it, and never a second one in a week. No
release when every list has the same lines as in the last one: only the time in its header is no change.

It holds the lists for enigma2 with their SHA256SUMS, the changes per list and the archive of every other format. Its text
says how many lines changed since the last one, and the commit and run it was made from.

Never the "latest" release: that is the one of the plugin, the opkg feed of the boxes and the install commands of the
documentation (releases/latest/download). So it is made with --latest=false, nothing is released before the plugin has a
release, and afterwards the latest one is looked up again. gh does everything (GH_TOKEN). Exit code 1: no release while there should be one.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen import changes, deliveries, layout, network_changes, run_info  # noqa: E402
from dvbgen.formats import registry  # noqa: E402
from dvbgen.outputs import output_for  # noqa: E402

PREFIX = "lists-"


class Failed(Exception):
	"""gh did not do what was asked."""


def gh(*args):
	r = subprocess.run(["gh", *args], capture_output=True, text=True)  # NOSONAR - the repository comes from the workflow, tags and commit from its own releases and run; no shell
	if r.returncode:
		raise Failed(f"gh {' '.join(args[:2])}: {(r.stderr or r.stdout).strip()[:300]}")
	return r.stdout


def day_of(tag):
	"""The date of a tag of these releases, None for any other tag."""
	if not str(tag).startswith(PREFIX):
		return None
	try:
		return date.fromisoformat(tag[len(PREFIX):])
	except ValueError:
		return None


def due(last, today):
	"""Whether this week (Monday to Sunday) has no release yet. last: the day of the newest one, or None."""
	return last is None or last.isocalendar()[:2] < today.isocalendar()[:2]


def releases(repo):
	"""-> (the tag of the latest release or None, the tag of the newest release of the lists or None)."""
	found = [r for r in json.loads(gh("release", "list", "--repo", repo, "--limit", "1000", "--json", "tagName,isDraft,isLatest") or "[]")
		if not r.get("isDraft")]
	latest = next((r["tagName"] for r in found if r.get("isLatest")), None)
	return latest, max((r["tagName"] for r in found if day_of(r["tagName"])), key=day_of, default=None)


def compared(out, before):
	"""{file name: (new, removed, changed) lines} since the lists in the folder before; None for a list it does not have."""
	result = {}
	for d in deliveries.DELIVERIES:
		path, old = layout.find(out, d.filename), os.path.join(before or "", d.filename)
		if not os.path.isfile(path):
			continue
		if not before or not os.path.isfile(old):
			result[d.filename] = None
			continue
		read = output_for(d.key).read
		compare = (lambda a, b: network_changes.compare(a, b, d.key)) if d.networks else changes.compare  # noqa: B023 - called at once
		entries = compare(read(old), read(path))
		result[d.filename] = (len(entries), *(sum(len(e[k]) for e in entries) for k in ("new", "removed", "changed")))
	return result


def assets(out):
	"""The files of the release: the lists and their SHA256SUMS, the changes per list, the archive of every format."""
	enigma2 = os.path.join(out, *layout.ENIGMA2.split("/"))
	lists = [d for d in deliveries.DELIVERIES if os.path.isfile(os.path.join(enigma2, d.filename))]
	paths = [os.path.join(enigma2, d.filename) for d in lists] + [os.path.join(enigma2, "SHA256SUMS")]
	paths += [layout.find(out, f"{d.folder}-changes.json") for d in lists]
	paths += [os.path.join(out, *f.folder.split("/"), f.archive) for f in registry.EXPORTS]
	return [p for p in paths if os.path.isfile(p)]


def notes(repo, info, since, found):
	"""The text of the release."""
	url = f"https://github.com/{repo}"
	made = f"Made {info['generated']}"
	if info.get("commit"):
		made += f" from [{info['commit'][:8]}]({url}/commit/{info['commit']})"
	if info.get("run"):
		made += f" in run [{info['run']}]({url}/actions/runs/{info['run']})"
	lines = [f"A fixed version of the lists. {made}.", "", "| List | " + (f"Changed since {since}" if since else "Lines") + " |", "|---|---|"]
	for d in deliveries.DELIVERIES:
		if d.filename not in found:
			continue
		counts = found[d.filename]
		if counts is None:
			about = (info.get("lists") or {}).get(d.folder) or {}
			text = f"new here: {changes.plural(about.get('entries', 0), d.unit)}, {changes.plural(about.get('lines', 0), 'line')}"
		elif not any(counts):
			text = "nothing"
		else:
			text = f"{changes.plural(counts[1], 'line')} new, {counts[2]} removed, {counts[3]} changed, on {changes.plural(counts[0], d.unit)}"
		lines.append(f"| {d.filename} | {text} |")
	return "\n".join([*lines, "", f"Every change, run by run: [CHANGELOG.md]({url}/blob/history/CHANGELOG.md). Check a download with "
		"`sha256sum -c --ignore-missing SHA256SUMS`. The newest lists are always on the "
		f"[results]({url}/tree/results) branch.", ""])


def release(out, repo, today, dry_run=False):
	"""Make the release of this week when there is one to make. -> what was done, as text."""
	latest, last = releases(repo)
	if not due(day_of(last) if last else None, today):
		return f"this week has its release: {last}"
	if latest is None or day_of(latest):
		raise Failed("the plugin has no release that is the latest one: a release of the lists could take its place")
	with tempfile.TemporaryDirectory() as tmp:
		if last:
			gh("release", "download", last, "--repo", repo, "--dir", tmp, "--pattern", "*.xml")
		found = compared(out, tmp if last else None)
		if last and not any(v is None or any(v) for v in found.values()):
			return f"the lists have the lines of {last}: no release"
		info, tag, text = run_info.read(out), f"{PREFIX}{today.isoformat()}", os.path.join(tmp, "notes.md")
		if not info.get("commit"):
			raise Failed("run.json does not say which commit the lists were made from")
		Path(text).write_text(notes(repo, info, last, found), encoding="utf-8")
		if dry_run:
			return f"{tag} would hold {len(assets(out))} files\n\n" + Path(text).read_text(encoding="utf-8")
		gh("release", "create", tag, "--repo", repo, "--target", info["commit"], "--latest=false", "--title",
			f"Lists of {today.isoformat()}", "--notes-file", text, *assets(out))
	now = releases(repo)[0]
	if now != latest:
		gh("release", "edit", latest, "--repo", repo, "--latest")
		raise Failed(f"{tag} took the place of {latest} as the latest release; {latest} was set back")
	return f"{tag} released"


def main(argv):
	p = argparse.ArgumentParser(prog="weekly_release.py")
	p.add_argument("out")
	p.add_argument("--repo", required=True)
	p.add_argument("--today", type=date.fromisoformat, default=datetime.now(timezone.utc).date())
	p.add_argument("--dry-run", action="store_true")
	a = p.parse_args(argv)
	try:
		print(release(a.out, a.repo, a.today, a.dry_run))
	except (Failed, OSError, ValueError) as e:
		print(f"error: no release of the lists: {e}", file=sys.stderr)
		return 1
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
