#!/bin/sh
# Run the generator with a receiver scan of a pull request before it is merged: the scan of HEAD in the code
# and data of BASE, with the cached open sources, then the checks of the results workflow (enigma2 reads the output,
# output check, services check, value and deviation check against the previous output; the same for cables.xml and
# terrestrial.xml when written). Exit 0 when a results run with this scan would publish, 1 when it would stop
# because of the scan, 2 when it would stop without the scan too (a problem of main, not of this scan; the
# generator runs a second time without the scan to tell), 4 when it could not run: there are no open sources in WORK.
#   checks/receiver_generate.sh BASE HEAD ACCOUNT/RECEIVER WORK
# WORK holds the inputs (fetched by the workflow from the GitHub Actions cache and the cache and results branches,
# nothing else is downloaded):
#   open-sources.zip (the downloaded open sources, raw-cache/open-sources.zip of the Actions cache; without it nothing
#   runs: exit 4), positions-reference.json (optional: the derived lists of the position check,
#   positions/positions-reference.json of the cache branch),
#   previous.xml (optional: the satellites.xml of the results branch), previous-cables.xml and
#   previous-terrestrial.xml (optional: the lists of the results branch), <list>-retention.json, previous-<list>-regions.json
#   and previous-<list>-region-map.json (optional: the state of the results branch), cables-terrestrial-feeds.zip (the feeds
#   of the official sources, of the cache branch; without it only those of inputs/feeds/ of BASE) and list-dates.json
#   (optional, of the cache branch).
# Nothing from the pull request is executed: the scan is only read by the generator of BASE (git show, no checkout).
# The trust rules apply as in every run (an account that is not trusted only makes proposals); the report of this
# run is WORK/out/reports/satellites.md (WORK/out-without/ of the run without the scan). When it stops, WORK/error has the last error
# line of the run with the scan. That line can hold text of the scan: escape it before it is shown.
set -eu
BASE=$1
HEAD=$2
NAME=$3
W=$4
case $NAME in
	*/*/*|/*|*/|*..*|"") echo "not a receiver name: $NAME" >&2; exit 1 ;;
esac
if [ ! -f "$W/open-sources.zip" ]; then
	echo "no cache of the open sources: the generator check could not run"
	exit 4
fi
rm -rf "$W/tree" "$W/tree-without" "$W/open" "$W/out" "$W/out-without" "$W/error" "$W/part-error"
mkdir -p "$W/tree" "$W/tree-without" "$W/open"
W=$(cd "$W" && pwd)
git archive "$BASE" | tar -x -C "$W/tree"
git archive "$BASE" | tar -x -C "$W/tree-without"
mkdir -p "$W/tree/inputs/receivers/${NAME%/*}"
for ext in lamedb5 json; do
	git show "$HEAD:inputs/receivers/$NAME.$ext" > "$W/tree/inputs/receivers/$NAME.$ext"
done
python3 - "$W" <<'PY'
import os, sys, zipfile
w = sys.argv[1]
zipfile.ZipFile(os.path.join(w, "open-sources.zip")).extractall(os.path.join(w, "open"))
if os.path.exists(os.path.join(w, "positions-reference.json")):
	import json
	with open(os.path.join(w, "positions-reference.json"), encoding="utf-8") as f:
		ref = json.load(f)
	os.makedirs(os.path.join(w, "open", "positions"), exist_ok=True)
	for key, name in (("itu", "itu-filings.json"), ("celestrak", "geo-objects.json")):
		if isinstance(ref, dict) and isinstance(ref.get(key), dict):
			with open(os.path.join(w, "open", "positions", name), "w", encoding="utf-8") as f:
				json.dump(ref[key], f)
	with open(os.path.join(w, "open", "positions", "index.json"), "w", encoding="utf-8") as f:
		json.dump(ref.get("index", {}) if isinstance(ref, dict) else {}, f)
PY
KINDS=$(python3 -m dvbgen.deliveries folders --networks)
# shellcheck disable=SC2086 # one word per kind
for f in previous.xml satellites-retention.json $(printf 'previous-%s.xml ' $KINDS) $(printf '%s-retention.json ' $KINDS) \
		$(printf 'previous-%s-regions.json ' $KINDS) $(printf 'previous-%s-region-map.json ' $KINDS); do
	[ ! -f "$W/$f" ] || cp "$W/$f" "$W/open/$f"
done
for t in tree tree-without; do
	[ ! -f "$W/list-dates.json" ] || { mkdir -p "$W/$t/sources-cache"; cp "$W/list-dates.json" "$W/$t/sources-cache/list-dates.json"; }
done
# The feeds of the official sources, as in the results run: they vote there, so without them the lists are others than the
# published ones and every scan would stop here.
FEEDS=-
[ ! -f "$W/cables-terrestrial-feeds.zip" ] || FEEDS=$W/cables-terrestrial-feeds.zip
if ! (cd "$W/tree-without" && python3 scripts/cables-terrestrial/sources.py unpack "$FEEDS" "$W/open/network-feeds" --maintainers inputs/feeds); then
	echo "the feeds of the official sources can not be read: a problem of main, not caused by this scan"
	exit 2
fi

# part COMMAND...: runs a command, shows its output, and when it fails keeps its last error line in WORK/part-error: the
# last line marked as an error, else the last line that is more than a count of problems.
part() {
	if "$@" > "$W/part" 2>&1; then cat "$W/part"; return 0; fi
	cat "$W/part"
	{ grep -aE '^(::)?error(::|: )' "$W/part" || grep -avE '^[[:space:]]*$|with problems$' "$W/part" || :; } \
		| tail -n 1 > "$W/part-error"
	return 1
}

# generate TREE OUT: the generator and the checks of the results workflow (as there), in a subshell. Every command is
# chained with ||: generate runs as the condition of an if, where set -e does not stop anything.
generate() (
	cd "$1" || exit 1
	part sh scripts/results/compare.sh "$W/open" "$2" || exit 1
	part python3 scripts/checks/enigma2_parse.py "$2/satellites.xml" || exit 1
	part python3 scripts/satellites/check_output.py "$2/satellites.xml" || exit 1
	part python3 scripts/checks/services.py "$2/services" || exit 1
	part python3 scripts/checks/previous.py "$2/satellites.xml" "$W/open/previous.xml" || exit 1
	for f in $KINDS; do
		[ -f "$2/$f.xml" ] || continue
		part python3 scripts/checks/enigma2_parse.py "$2/$f.xml" || exit 1
		part python3 scripts/cables-terrestrial/check_output.py "$2/$f.xml" || exit 1
		part python3 scripts/checks/previous.py "$2/$f.xml" "$W/open/previous-$f.xml" || exit 1
	done
)

if generate "$W/tree" "$W/out"; then
	sed -n 's/^## Proposals from receivers (\([0-9]*\))$/proposals from receivers in this run: \1/p' "$W/out/reports/satellites.md"
	echo "the generator accepts the scan"
	exit 0
fi
[ ! -f "$W/part-error" ] || mv "$W/part-error" "$W/error"
echo "the generator or a check stops with the scan; the same run without the scan:"
if generate "$W/tree-without" "$W/out-without"; then
	echo "without the scan the run passes: the scan is the cause"
	exit 1
fi
echo "without the scan the run stops too: a problem of main, not caused by this scan"
exit 2
