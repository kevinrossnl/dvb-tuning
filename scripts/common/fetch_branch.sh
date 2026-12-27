#!/bin/sh
# Fetch the newest commit of a branch of origin into FETCH_HEAD: fetch_branch.sh BRANCH
# Prints "found" (fetched) or "absent" (origin has no such branch), both with exit status 0. Anything else (network
# error, rate limit, an outage at GitHub) exits non-zero and prints nothing on stdout: a branch that can not be read
# must never look like a first run, which would switch off the comparison with the previous output and start the
# retention state from scratch. Callers assign the output to a variable, so the step stops on an error:
#   state=$(scripts/common/fetch_branch.sh results)
#   if [ "$state" = found ]; then ...
set -eu
B=$1
set +e
git ls-remote --exit-code --quiet origin "refs/heads/$B" >/dev/null
RC=$?
set -e
case $RC in
0)
	git fetch -q --depth 1 origin "refs/heads/$B" || { echo "could not fetch the $B branch of origin" >&2; exit 1; }
	echo found
	;;
2) echo absent ;;
*) echo "could not read the branches of origin (git ls-remote exit status $RC); $B is not taken as missing" >&2; exit 1 ;;
esac
