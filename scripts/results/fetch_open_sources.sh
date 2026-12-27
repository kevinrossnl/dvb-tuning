#!/bin/sh
# Fetch the open sources into $1 (default: open/); after it the names of the sources to fetch (default: all of them), as
# SOURCES in open_sources_cached.py: settings, dtv-scan-tables.
#   settings/: the lamedb of the channel lists (satellites/fetch_settings.py);
#   dtv-scan-tables/dvb-c/, dvb-t/, atsc/: the cable, terrestrial and ATSC lists of dtv-scan-tables (branch
#   tvheadend of github.com/tvheadend/dtv-scan-tables; only these folders are kept), with their commit in commit.txt.
# What can not be fetched is noted and the others are still fetched.
# Every download: https only (also after a redirect), at most 300 s and MAX_FILE bytes per file; the tarball is only
# unpacked when the files of these folders together are at most MAX_UNPACKED bytes. What arrives is checked
# before it is used or cached (open_sources_cached.py).
set -eu
D=${1:-open}
[ $# -eq 0 ] || shift
WANTED=" $* "
[ $# -gt 0 ] || WANTED=
# wanted SOURCE: is it one of the sources asked for?
wanted() {
	[ -n "$WANTED" ] || return 0
	case $WANTED in *" $1 "*) return 0 ;; esac
	return 1
}
MAX_FILE=33554432       # 32 MB per file (satellites.xml is about 0.5 MB, the tarball about 2 MB)
MAX_UNPACKED=67108864   # 64 MB for the files of these folders in the tarball
CURL="curl -fsSL --proto =https --proto-redir =https --max-time 300 --max-filesize $MAX_FILE"
mkdir -p "$D"
if wanted settings; then
	echo "channel lists (settings)"
	python3 "$(dirname "$0")/../satellites/fetch_settings.py" "$D" || echo "channel lists: not fetched"
fi
wanted dtv-scan-tables || exit 0
echo "dtv-scan-tables dvb-c, dvb-t and atsc"
rm -rf "$D/dtv-scan-tables"
mkdir -p "$D/dtv-scan-tables"
TARBALL="$D/dtv-scan-tables.tar.gz"
unpacked() { tar -tzvf "$TARBALL" --wildcards '*/dvb-c/*' '*/dvb-t/*' '*/atsc/*' | awk '{ s += $3 } END { print s + 0 }'; }
size=
if $CURL -o "$TARBALL" https://codeload.github.com/tvheadend/dtv-scan-tables/tar.gz/refs/heads/tvheadend \
		&& size=$(unpacked) && [ "$size" -le "$MAX_UNPACKED" ] \
		&& tar -xzf "$TARBALL" -C "$D/dtv-scan-tables" --strip-components=1 --wildcards '*/dvb-c/*' '*/dvb-t/*' '*/atsc/*'; then
	# GitHub writes the commit in the head of the tarball; metadata/run.json names it (dvbgen/run_info.py).
	gzip -dc "$TARBALL" 2>/dev/null | git get-tar-commit-id > "$D/dtv-scan-tables/commit.txt" 2>/dev/null \
		|| rm -f "$D/dtv-scan-tables/commit.txt"
else
	rm -rf "$D/dtv-scan-tables"
	if [ -n "$size" ] && [ "$size" -gt "$MAX_UNPACKED" ]; then
		echo "dtv-scan-tables: not used ($size bytes unpacked, more than $MAX_UNPACKED)"
	else
		echo "dtv-scan-tables: not fetched"
	fi
fi
rm -f "$TARBALL"
