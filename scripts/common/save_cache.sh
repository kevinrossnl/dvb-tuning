#!/bin/sh
# Save a cache zip in the cache branch: save_cache.sh ZIP PATH_IN_BRANCH MESSAGE
# The branch keeps only the newest version of every file (scripts/common/publish_branch.sh latest), so caches and
# uploads do not pile up. Needs push access to origin (in the workflow: the checkout credentials).
# Does nothing when ZIP does not exist.
set -eu
[ -f "$1" ] || { echo "no new cache for $2"; exit 0; }
exec sh "$(dirname "$0")/publish_branch.sh" latest "${CACHE_BRANCH:-cache}" "$3" "$2=$1"
