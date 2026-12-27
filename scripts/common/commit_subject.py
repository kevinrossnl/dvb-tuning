#!/usr/bin/env python3
"""The fixed subjects of the commits that bots and tools make (docs/maintainers/commit-subjects.md, "Commit subjects").

	commit_subject.py results DATE                  -> results: 2026-12-13 15:46 UTC
	commit_subject.py cache WHAT DATE               -> cache: open sources: 2026-12-13
	commit_subject.py feeds NAME DATE               -> feeds: lyngsat: 2026-12-13
	commit_subject.py fleets OPERATOR DATE          -> fleets: arabsat: 2026-12-13
	commit_subject.py receiver ACCOUNT/NAME [PR]    -> receiver: anna/vusolo4k: transponders (#12)
	commit_subject.py receiver ACCOUNT/NAME PR services
	                                                -> receiver: anna/vusolo4k: transponders and services (#12)
	commit_subject.py operators DATE                -> operators: 2026-12-14
	commit_subject.py --check SUBJECT               -> exit 0 when SUBJECT follows one of the forms above

The kind comes first, so `git log --oneline` reads as a table and `git log --grep '^feeds: '` finds one kind.
"""
import re
import sys

DATE = r"\d{4}-\d{2}-\d{2}"
NAME = r"[a-z0-9][a-z0-9._-]*"
PATTERNS = {
	"results": re.compile(rf"^results: {DATE}( \d{{2}}:\d{{2}} UTC)?$"),
	"cache": re.compile(rf"^cache: [a-z0-9 ._-]+: {DATE}$"),
	"feeds": re.compile(rf"^feeds: {NAME}: {DATE}$"),
	"fleets": re.compile(rf"^fleets: {NAME}: {DATE}$"),
	"receiver": re.compile(r"^receiver: [A-Za-z0-9-]+/[A-Za-z0-9._-]+: transponders( and services)?( \(#\d+\))?$"),
	"operators": re.compile(rf"^operators: {DATE}$"),
}


def subject(kind, *args):
	if kind == "results":
		text = f"results: {args[0]}"
	elif kind == "cache":
		text = f"cache: {args[0].lower()}: {args[1]}"
	elif kind == "feeds":
		text = f"feeds: {args[0].lower()}: {args[1]}"
	elif kind == "fleets":
		text = f"fleets: {args[0].lower()}: {args[1]}"
	elif kind == "receiver":
		# the scan holds s: lines (services) besides the t: lines: "transponders and services"
		what = "transponders and services" if len(args) > 2 and args[2] == "services" else "transponders"
		text = f"receiver: {args[0]}: {what}" + (f" (#{args[1]})" if len(args) > 1 and args[1] else "")
	elif kind == "operators":
		text = f"operators: {args[0]}"
	else:
		raise ValueError(f"unknown kind {kind!r} (known: {', '.join(PATTERNS)})")
	if not PATTERNS[kind].match(text):
		raise ValueError(f"not a valid {kind} subject: {text!r}")
	return text


def check(text):
	"""-> the kind of a valid subject, or None."""
	return next((kind for kind, pattern in PATTERNS.items() if pattern.match(text)), None)


def main(argv):
	if not argv or argv[0] in ("-h", "--help"):
		print(__doc__)
		return 2
	if argv[0] == "--check":
		kind = check(" ".join(argv[1:]))
		print(kind or "not a known bot subject")
		return 0 if kind else 1
	try:
		print(subject(*argv))
	except (ValueError, IndexError) as e:
		print(e, file=sys.stderr)
		return 2
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
