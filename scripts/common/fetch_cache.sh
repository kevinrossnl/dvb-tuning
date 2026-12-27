#!/bin/sh
# Copy the derived data of the "cache" branch into $1 (default: sources-cache/):
#   positions/positions-reference.json -> $1/positions-reference.json (the derived lists and download dates of the
#     position check: satellites/positions_sources_cached.py --reference)
#   cables-terrestrial/cables-terrestrial-feeds.zip -> $1/cables-terrestrial-feeds.zip (the feeds of official sources:
#     cables-terrestrial/sources.py export --previous, and unpack in the results workflow)
#   cables-terrestrial/requests.json -> $1/cables-terrestrial-requests.json (the last request per source,
#     failed ones too: cables-terrestrial/sources.py fetch --requests; every source at most once a week)
#   cables-terrestrial/list-dates.json -> $1/list-dates.json (since when the open lists have their content: results/list_dates.py)
#   operators/missing.json -> $1/operators-missing.json (used by satellites/operators_update.py: satellites missing at CelesTrak)
#   operators/sec-fleets.json -> $1/sec-fleets.json (used by satellites/sec_fleets.py: the fleet lists of the newest SEC reports)
# The downloaded files themselves (open sources, ITU and CelesTrak, official terrestrial lists) are not in the branch:
# they are kept in the GitHub Actions cache of the workflows (raw-cache/, actions/cache), see docs/how-it-works/.
# Nothing happens when the branch does not exist yet; a branch that can not be read (network error, outage at GitHub)
# fails, so the cached state is never silently started from scratch.
set -eu
D=${1:-sources-cache}
B=${CACHE_BRANCH:-cache}
mkdir -p "$D"
STATE=$("$(dirname "$0")/fetch_branch.sh" "$B")
if [ "$STATE" != found ]; then
	echo "no $B branch yet"
	exit 0
fi
if git cat-file -e FETCH_HEAD:positions/positions-reference.json 2>/dev/null; then
	git show FETCH_HEAD:positions/positions-reference.json > "$D/positions-reference.json"
	echo "position reference: $(git log -1 --format='%ci' FETCH_HEAD -- positions/positions-reference.json 2>/dev/null || echo found)"
fi
if git cat-file -e FETCH_HEAD:cables-terrestrial/cables-terrestrial-feeds.zip 2>/dev/null; then
	git show FETCH_HEAD:cables-terrestrial/cables-terrestrial-feeds.zip > "$D/cables-terrestrial-feeds.zip"
	echo "cable and terrestrial feeds: $(git log -1 --format='%ci' FETCH_HEAD -- cables-terrestrial/cables-terrestrial-feeds.zip 2>/dev/null || echo found)"
fi
if git cat-file -e FETCH_HEAD:cables-terrestrial/requests.json 2>/dev/null; then
	git show FETCH_HEAD:cables-terrestrial/requests.json > "$D/cables-terrestrial-requests.json"
	echo "record of requests (cables and terrestrial): $(git log -1 --format='%ci' FETCH_HEAD -- cables-terrestrial/requests.json 2>/dev/null || echo found)"
fi
if git cat-file -e FETCH_HEAD:cables-terrestrial/list-dates.json 2>/dev/null; then
	git show FETCH_HEAD:cables-terrestrial/list-dates.json > "$D/list-dates.json"
	echo "days of the open lists: found"
fi
if git cat-file -e FETCH_HEAD:operators/missing.json 2>/dev/null; then
	git show FETCH_HEAD:operators/missing.json > "$D/operators-missing.json"
	echo "operators state: found"
fi
if git cat-file -e FETCH_HEAD:operators/sec-fleets.json 2>/dev/null; then
	git show FETCH_HEAD:operators/sec-fleets.json > "$D/sec-fleets.json"
	echo "SEC fleet lists: found"
fi
