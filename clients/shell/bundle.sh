#!/bin/sh
# bundle.sh - write channel-lists-update.sh as one file, with lists-common.sh inlined between its BEGIN and END lines
# (the release attaches that file: one download to install on a box).
#
# Usage: clients/shell/bundle.sh > channel-lists-update.sh
set -eu
here=$(cd "$(dirname "$0")" && pwd)
[ -r "$here/lists-common.sh" ] || { echo "bundle.sh: no $here/lists-common.sh" >&2; exit 1; }
grep -q '^# BEGIN lists-common.sh$' "$here/channel-lists-update.sh" || { echo "bundle.sh: no BEGIN line" >&2; exit 1; }
awk -v lib="$here/lists-common.sh" '
	/^# BEGIN lists-common.sh$/ {
		print "# lists-common.sh (inlined by bundle.sh)"
		while ((getline line < lib) > 0) if (line !~ /^# shellcheck shell=/) print line
		close(lib); skip = 1; next
	}
	/^# END lists-common.sh$/ { skip = 0; next }
	!skip
' "$here/channel-lists-update.sh"
