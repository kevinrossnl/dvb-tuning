#!/bin/sh
# channel-lists-update-vdr.sh - put channels.conf files of the dvb-tuning project into VDR's channels.conf.
#
# Downloads one or more files of the results branch (the transponder lines of formats/vdr/, or the channels of a
# services group, services/<type>/<group>/channels.conf), checks them against the SHA256SUMS of the branch and as VDR
# reads them, keeps a backup of channels.conf, stops VDR, writes the new channels.conf and starts VDR again. VDR has
# no command to read channels.conf again, and it writes its own copy back when it ends: the file is only changed while
# VDR is stopped. It does not scan or upload.
#
# Usage: channel-lists-update-vdr.sh [options] command [name ...]
# Commands:
#   list [WORD]      the files that can be installed (with WORD: only the names that contain it)
#   install NAME...  install these files: a full name of the list ("dvb-s/Astra-1KR-1L-1M-1N-19.2E.conf",
#                    "services/satellites/19.2e/channels.conf") or a part of one that only one name contains
#                    ("19.2E.conf", "nl-Ziggo", "services/satellites/19.2e/")
#   list | install [NAME...] --country CC
#                    every cable and terrestrial file of a country (dvb-c/nl-*, dvb-t/nl-*), several: nl,de; generic:
#                    the search lists for any country; auto: the country of the time zone of this machine. A
#                    transponder that is in more than one file (a list of the whole country and one per area) goes in
#                    once. With names: those files too
#   status           channels.conf, its channels and its backups
#   restore          put the newest backup back (the current file becomes a backup itself)
#   restore original put the channels.conf of before the first install back (kept as channels.conf.orig)
# Options:
#   -c FILE    VDR's channels.conf (default: /var/lib/vdr/channels.conf, else /etc/vdr/channels.conf)
#   -m MODE    replace (the default): channels.conf becomes the chosen files; append: the channels of the chosen
#              files whose channel ID is not in channels.conf yet are added at its end (with their group line)
#   -R MODE    how VDR is stopped and started: auto (the default: systemctl when VDR is a systemd service), systemd,
#              none (VDR is not stopped). While a vdr process runs that is not this service: refused, unless -f
#   -S NAME    the systemd unit (default vdr)
#   -u URL     the results branch (default https://raw.githubusercontent.com/kevinrossnl/dvb-tuning/results)
#   -s DIR     a local copy of the results branch instead of a download (or an unpacked vdr.tar.gz: then only the
#              formats/vdr/ names, below DIR/formats/vdr or DIR itself)
#   -n  dry run: download and check, change nothing        -f  write also while a vdr process runs
#   -q  quiet: only the log file, no output                -k  allow BusyBox wget, which can not check certificates
# Every file is checked against the SHA256SUMS of its folder on the branch (formats/vdr/SHA256SUMS, the top
# SHA256SUMS for services/); for the default source a missing checksum is an error. A local copy (-s) may come without
# SHA256SUMS: then only the content check applies (the log says so). Nothing is changed unless every file passes.
# Exit code 0: installed, unchanged or dry run; 1: refused or failed; 2: wrong usage.

ROOT=${SATUPD_ROOT:-}  # a fake root of the tests (time zone, zone.tab)
DEFAULT_URL="https://raw.githubusercontent.com/kevinrossnl/dvb-tuning/results"
TAG="channel-lists-update-vdr"
LOG=${SATUPD_LOG:-/tmp/channel-lists-update-vdr.log}
LOG_LINES=500
TMPFS=${SATUPD_TMP:-${TMPDIR:-/tmp}}
DOWNLOADER=${SATUPD_DOWNLOADER:-}
PYFETCH=""  # lists-common.sh: only the lite plugin for enigma2 has fetch.py
SYSTEMCTL=${SATUPD_SYSTEMCTL:-systemctl}
MAX_BYTES=8388608  # per file; the largest transponder file is far below 1 MB
SUMS_BYTES=8388608  # the top SHA256SUMS lists every file of the branch
KEEP_BACKUPS=5
NIM=/dev/null  # lists-common.sh: no enigma2 tuner list here

URL=$DEFAULT_URL
SOURCE=""
CHANNELS=""
MODE=replace
RESTART=auto
UNIT=vdr
COUNTRIES=""  # --country
DRY=0
FORCE=0
QUIET=0
INSECURE=0
WORK=""
READY=""  # the file that is put ready next to channels.conf (put_ready)
VDR_STOPPED=0  # 1: this script stopped VDR and has not started it again

script_dir=$(cd "$(dirname "$0")" && pwd)
for LIB in "${SATUPD_LIB:-}" "$script_dir/lists-common.sh" "$script_dir/../shell/lists-common.sh"; do
	[ -n "$LIB" ] && [ -f "$LIB" ] && break
	LIB=""
done
[ -n "$LIB" ] || { echo "ERROR: lists-common.sh not found next to $0 (it comes with this script)"; exit 1; }
# shellcheck source-path=SCRIPTDIR source=../shell/lists-common.sh
. "$LIB"

fail() {
	log "ERROR: $*"
	cleanup
	exit 1
}

usage() {
	sed -n '2,/^# Exit code/{s/^# \{0,1\}//;p}' "$0"
	exit 2
}

# At every end of the run, also after an error or a signal: VDR runs again when this script stopped it.
cleanup() {
	trap '' INT TERM HUP PIPE
	[ "$VDR_STOPPED" = 1 ] && start_vdr
	[ -n "$READY" ] && rm -f "$READY"
	READY=""
	[ -n "$WORK" ] && rm -rf "$WORK"
	WORK=""
}

parse_opts() {
	while getopts "c:m:R:S:u:s:nfqkh" opt; do
		case $opt in
			c) CHANNELS=$OPTARG ;;
			m) MODE=$OPTARG ;;
			R) RESTART=$OPTARG ;;
			S) UNIT=$OPTARG ;;
			u) URL=${OPTARG%/} ;;
			s) SOURCE=${OPTARG%/} ;;
			n) DRY=1 ;;
			f) FORCE=1 ;;
			q) QUIET=1 ;;
			k) INSECURE=1 ;;
			*) usage ;;
		esac
	done
	case $MODE in replace|append) ;; *) echo "ERROR: -m replace or append"; exit 2 ;; esac
	case $RESTART in auto|systemd|none) ;; *) echo "ERROR: -R auto, systemd or none"; exit 2 ;; esac
	case $UNIT in ''|*[!A-Za-z0-9@._-]*) echo "ERROR: -S: not a unit name"; exit 2 ;; esac
	if [ -z "$CHANNELS" ]; then
		CHANNELS=/var/lib/vdr/channels.conf
		[ -e "$CHANNELS" ] || [ ! -e /etc/vdr/channels.conf ] || CHANNELS=/etc/vdr/channels.conf
	fi
	if [ -L "$CHANNELS" ]; then  # the file itself is replaced, not the link to it
		link=$CHANNELS
		CHANNELS=$(readlink -f "$link")
		[ -n "$CHANNELS" ] || { echo "ERROR: $link is a link to nowhere"; exit 1; }
	fi
}

start_work() {
	trap cleanup EXIT
	hold_signals
	WORK=$(unbroken mktemp -d "$TMPFS/$TAG.XXXXXX")
	release_signals
	[ -n "$WORK" ] || fail "no temporary folder in $TMPFS"
}

# --- the index: the names of the SHA256SUMS files ---------------------------------------------------------------------
# get_sums REL: the SHA256SUMS of folder REL ("formats/vdr" or "" for the top) into $WORK, its path on stdout; empty
# when there is none (only allowed for a local copy).
get_sums() {
	gs_name=$(echo "${1:-top}" | tr '/' '_')
	gs_out="$WORK/sums-$gs_name"
	if [ -n "$SOURCE" ]; then
		gs_src="$SOURCE/${1:+$1/}SHA256SUMS"
		[ -f "$gs_src" ] || return 0
		head_bytes "$SUMS_BYTES" "$gs_src" > "$gs_out"
	else
		fetch_quiet "$URL/${1:+$1/}SHA256SUMS" "$gs_out" "$SUMS_BYTES" || return 0
	fi
	echo "$gs_out"
}

# The installable names: the .conf files of formats/vdr/ (without the folder) and services/*/*/channels.conf.
load_index() {
	INDEX="$WORK/index"
	: > "$INDEX"
	VDR_SUMS=$(get_sums formats/vdr)
	VDR_LOCAL="$SOURCE/formats/vdr"
	TOP_SUMS=""
	if [ -n "$VDR_SUMS" ]; then
		awk '{ n = $2; sub(/^\*/, "", n) } n ~ /^dvb-[sct]\/[^\/]+\.conf$/ { print n }' "$VDR_SUMS" >> "$INDEX"
	elif [ -n "$SOURCE" ]; then
		for d in "$SOURCE/formats/vdr" "$SOURCE"; do
			[ -d "$d/dvb-s" ] || [ -d "$d/dvb-c" ] || [ -d "$d/dvb-t" ] || continue
			(cd "$d" && ls dvb-s/*.conf dvb-c/*.conf dvb-t/*.conf 2>/dev/null) >> "$INDEX"
			VDR_LOCAL=$d
			break
		done
	fi
	if [ -z "$SOURCE" ] || [ -f "$SOURCE/SHA256SUMS" ] || [ -d "$SOURCE/services" ]; then
		TOP_SUMS=$(get_sums "")
		if [ -n "$TOP_SUMS" ]; then
			awk '{ n = $2; sub(/^\*/, "", n) } n ~ /^services\/[a-z]+\/[^\/]+\/channels\.conf$/ { print n }' "$TOP_SUMS" >> "$INDEX"
		elif [ -n "$SOURCE" ]; then
			(cd "$SOURCE" && ls services/*/*/channels.conf 2>/dev/null) >> "$INDEX"
		fi
	fi
	where=$URL
	[ -z "$SOURCE" ] || where=$SOURCE
	if [ ! -s "$INDEX" ] && [ -z "$SOURCE" ] && [ "$URL" = "$DEFAULT_URL" ]; then
		fail "no VDR files found in the default source $URL (no formats/vdr/SHA256SUMS): its lists moved; use a source of your own with -u URL or a local copy with -s DIR"
	fi
	[ -s "$INDEX" ] || fail "no VDR files found in $where (no formats/vdr/SHA256SUMS: is the branch older than the VDR export?)"
}

# resolve WORD: RESOLVED = the one name of the index that is WORD or contains it (fail otherwise).
resolve() {
	if grep -qxF -- "$1" "$INDEX"; then
		RESOLVED=$1
		return 0
	fi
	rs_n=$(grep -cF -- "$1" "$INDEX")
	case $rs_n in
		1) RESOLVED=$(grep -F -- "$1" "$INDEX") ;;
		0) fail "no VDR file matches '$1' (see: $0 list)" ;;
		*) fail "'$1' matches $rs_n files, e.g. $(grep -F -- "$1" "$INDEX" | head -n 3 | tr '\n' ' ')- give more of the name" ;;
	esac
}

# country_prefixes: PREFIXES = the start of the file names of each country of --country (nl; gb is uk in the names, as in
# dtv-scan-tables; generic is auto). The country of the time zone for auto.
country_prefixes() {
	PREFIXES=""
	for cc in $(echo "$COUNTRIES" | tr ',ABCDEFGHIJKLMNOPQRSTUVWXYZ' ' abcdefghijklmnopqrstuvwxyz'); do
		if [ "$cc" = auto ]; then
			zone=$(box_zone)
			cc=$(country_of_zone "$zone")
			[ -n "$cc" ] || fail "--country auto: no country for the time zone of this machine (${zone:-none set}); give the country code"
			log "auto: country $cc, from the time zone $zone"
		fi
		case $cc in
			generic) cc=auto ;;
			gb) cc=uk ;;
			[a-z][a-z]) ;;
			*) fail "--country expects two-letter country codes (nl or nl,de), generic or auto, not '$cc'" ;;
		esac
		grep -q "^dvb-[ct]/$cc-" "$INDEX" || fail "no cable or terrestrial file for the country $cc (see: $0 list)"
		case " $PREFIXES " in *" $cc "*) ;; *) PREFIXES="$PREFIXES $cc" ;; esac
	done
	[ -n "$PREFIXES" ] || fail "--country needs a country code (nl or nl,de), generic or auto"
}

# country_names: the files of the countries of --country, one per line.
country_names() {
	for cc in $PREFIXES; do
		grep "^dvb-[ct]/$cc-" "$INDEX"
	done
}

# get_file NAME OUT: download (or copy) NAME into OUT and check its checksum.
get_file() {
	case $1 in
		services/*) gf_rel=$1; gf_sums=$TOP_SUMS; gf_local="$SOURCE/$1" ;;
		*) gf_rel="formats/vdr/$1"; gf_sums=$VDR_SUMS; gf_local="$VDR_LOCAL/$1" ;;
	esac
	if [ -n "$SOURCE" ]; then
		[ -f "$gf_local" ] || fail "$gf_local: not there"
		head_bytes $((MAX_BYTES + 1)) "$gf_local" > "$2"
		[ "$(wc -c < "$2" | tr -d ' ')" -le "$MAX_BYTES" ] || fail "$1 is more than $MAX_BYTES bytes"
	else
		fetch "$URL/$gf_rel" "$2" "$MAX_BYTES"
	fi
	gf_want=""  # the names in both SHA256SUMS are relative to their folder: the name of the index
	[ -n "$gf_sums" ] && gf_want=$(sums_line "$gf_sums" "$1")
	if [ -z "$gf_want" ]; then
		[ -n "$SOURCE" ] || fail "$1: no checksum in the SHA256SUMS of the branch; nothing installed"
		log "note: $1 without a checksum (local copy): only the content check"
		return 0
	fi
	gf_have=$(sha256_of "$2")
	[ -n "$gf_have" ] || fail "neither sha256sum nor openssl is installed: the checksum can not be checked"
	[ "$gf_have" = "$gf_want" ] || fail "$1: the checksum does not match the SHA256SUMS of the branch; nothing installed"
}

# check_content FILE NAME: every line a group line (":...") or a channel of 13 fields with a name, a whole frequency,
# a source (S<position>E|W, C, T), parameters, SID 1-65535 and whole NID/TID/RID: what VDR's cChannel::Parse needs.
# Comment lines are refused (VDR reads channels.conf without comments).
check_content() {
	awk -F: '
		/^:/ { next }
		{
			n++
			if (NF != 13) { print "line " NR ": " NF " fields, VDR needs 13"; bad = 1; exit }
			if ($1 == "" || $1 ~ /^;/) { print "line " NR ": no name"; bad = 1; exit }
			if ($2 !~ /^[0-9]+$/ || $5 !~ /^[0-9]+$/) { print "line " NR ": frequency or symbol rate not a number"; bad = 1; exit }
			if ($3 == "") { print "line " NR ": no parameters"; bad = 1; exit }
			if ($4 !~ /^(S[0-9]+(\.[0-9])?[EW]|C|T)$/) { print "line " NR ": source " $4; bad = 1; exit }
			if ($10 !~ /^[0-9]+$/ || $10 + 0 < 1 || $10 + 0 > 65535) { print "line " NR ": SID " $10; bad = 1; exit }
			if ($11 !~ /^[0-9]+$/ || $12 !~ /^[0-9]+$/ || $13 !~ /^[0-9]+$/) { print "line " NR ": NID, TID or RID"; bad = 1; exit }
		}
		END { if (!bad && n == 0) print "no channel" }' "$1" > "$1.problem"
	if [ -s "$1.problem" ]; then
		fail "$2: $(cat "$1.problem") - not a channels.conf VDR reads; nothing installed"
	fi
	rm -f "$1.problem"
}

# The channel ID of a channel line (VDR: Source-NID-TID-SID-RID, with the frequency in MHz plus 100000-400000 for the
# polarization in place of the TID when NID and TID are 0), as an awk function for the programs below.
# shellcheck disable=SC2016
ID_FN='
	function tkey(f, p, s,   pol) {
		f = f + 0
		while (f > 20000) f = int(f / 1000)
		if (s ~ /^S/) {
			pol = toupper(p)
			gsub(/[^HVLR]/, "", pol)
			pol = substr(pol, 1, 1)
			if (pol == "H") f += 100000; else if (pol == "V") f += 200000
			else if (pol == "L") f += 300000; else if (pol == "R") f += 400000
		}
		return f
	}
	function channel_id(   t) {
		t = ($11 + 0 || $12 + 0) ? $12 + 0 : tkey($2, $3, $4)
		return $4 "-" ($11 + 0) "-" t "-" ($10 + 0) "-" ($13 + 0)
	}'

count_channels() {
	awk -F: '!/^:/ && NF == 13 { n++ } END { print n + 0 }' "$1" 2>/dev/null
}

# build NEW FILE...: the new channels.conf from the checked files, by MODE. append: channels.conf, then per file the
# channels whose ID is not there yet (nor in an earlier file), each run of them after the group line before it. With
# --country also for replace: the files of a country overlap, and VDR drops a channel whose ID it already has.
build() {
	bd_new=$1
	shift
	bd_old=$CHANNELS
	if [ "$MODE" = replace ] || [ ! -s "$CHANNELS" ]; then
		if [ -z "$COUNTRIES" ]; then
			cat "$@" > "$bd_new"
			return
		fi
		bd_old=/dev/null
	fi
	# shellcheck disable=SC2016
	awk -F: "$ID_FN"'
		FNR == 1 { group = "" }
		!files { if (!/^:/ && NF == 13) seen[channel_id()] = 1; next }
		/^:/ { group = $0; next }
		NF == 13 {
			id = channel_id()
			if (id in seen) next
			seen[id] = 1
			if (group != "") { print group; group = "" }
			print
		}' "$bd_old" files=1 "$@" > "$bd_new.added" || return 1
	if [ -s "$bd_new.added" ]; then
		# awk 1: the last line of channels.conf may have no line end
		awk 1 "$bd_old" > "$bd_new" && cat "$bd_new.added" >> "$bd_new"
	else
		cat "$bd_old" > "$bd_new"
	fi
}

# --- VDR ------------------------------------------------------------------------------------------------------------------
vdr_running() {
	pidof vdr >/dev/null 2>&1 || pgrep -x vdr >/dev/null 2>&1
}

use_systemd() {
	case $RESTART in
		none) return 1 ;;
		systemd) return 0 ;;
	esac
	have "$SYSTEMCTL" && "$SYSTEMCTL" cat "$UNIT.service" >/dev/null 2>&1
}

stop_vdr() {
	if use_systemd; then
		if "$SYSTEMCTL" is-active --quiet "$UNIT"; then
			log "stopping VDR ($SYSTEMCTL stop $UNIT)"
			VDR_STOPPED=1
			"$SYSTEMCTL" stop "$UNIT" || fail "$SYSTEMCTL stop $UNIT failed; nothing changed"
			return 0
		fi
		sv_why="not as the systemd service $UNIT, which is not active"
	else
		sv_why="not as a systemd service here, or -R none"
	fi
	if vdr_running && [ "$FORCE" != 1 ]; then
		fail "VDR is running ($sv_why): stop VDR first (it writes channels.conf back when it ends), or run with -f"
	fi
}

start_vdr() {
	log "starting VDR ($SYSTEMCTL start $UNIT)"
	"$SYSTEMCTL" start "$UNIT" || log "WARNING: $SYSTEMCTL start $UNIT failed; start VDR by hand"
	VDR_STOPPED=0
}

# The end of a run that changed channels.conf.
finish() {
	[ "$VDR_STOPPED" = 1 ] && start_vdr
	log "check with: svdrpsend LSTC | tail  (VDR's SVDRP port 6419)"
	cleanup
}

# The backups of channels.conf (channels.conf.<date>-<time>.bak), the newest first.
backups_newest_first() {
	for b in "$CHANNELS".*.bak; do
		[ -f "$b" ] && echo "$b"
	done | sort -r
}

# keep_copy COPY: a copy of channels.conf with its owner and mode, whole or not at all (a full disk).
keep_copy() {
	READY="$(dirname "$CHANNELS")/.$(basename "$CHANNELS").$$"
	cp -p "$CHANNELS" "$READY" 2>/dev/null && cmp -s "$CHANNELS" "$READY" && mv -f "$READY" "$1" && return 0
	rm -f "$READY"
	return 1
}

# keep_original: channels.conf of before the first install as channels.conf.orig, which no later run removes (an empty
# one when there was no channels.conf).
keep_original() {
	[ ! -e "$CHANNELS.orig" ] || return 0
	if [ -f "$CHANNELS" ]; then
		keep_copy "$CHANNELS.orig" || fail "no copy of $CHANNELS possible; nothing changed"
	else
		: > "$CHANNELS.orig" || fail "can not write in $(dirname "$CHANNELS")"
	fi
	log "kept for good: $CHANNELS.orig"
}

# write_channels NEW: backup of channels.conf, then NEW in its place with the owner and mode of the old file.
write_channels() {
	stamp=$(date '+%Y%m%d-%H%M%S')
	while [ -e "$CHANNELS.$stamp.bak" ]; do  # one of this second: never write over it
		sleep 1
		stamp=$(date '+%Y%m%d-%H%M%S')
	done
	# The names give the order: with a clock that went back (a box that starts in 1970) one after the newest backup.
	newest=$(backups_newest_first | head -n 1)
	newest=${newest#"$CHANNELS."}
	stamp=$(echo "$stamp ${newest%.bak}" | awk '{ split($1, a, "-"); split($2, b, "-")
		if (b[1] + 0 > a[1] + 0 || (b[1] + 0 == a[1] + 0 && b[2] + 0 > a[2] + 0)) print b[1] "-" sprintf("%06d", b[2] + 1); else print $1 }')
	if [ -f "$CHANNELS" ]; then
		keep_copy "$CHANNELS.$stamp.bak" || fail "no backup of $CHANNELS possible; nothing changed"
		log "backup: $CHANNELS.$stamp.bak"
	fi
	READY="$(dirname "$CHANNELS")/.$(basename "$CHANNELS").$$"
	cat "$1" > "$READY" || fail "can not write in $(dirname "$CHANNELS")"
	if [ -f "$CHANNELS" ]; then
		chmod "$(stat -c %a "$CHANNELS" 2>/dev/null || echo 644)" "$READY" 2>/dev/null
		chown "$(stat -c %u:%g "$CHANNELS" 2>/dev/null)" "$READY" 2>/dev/null
	else
		chmod 644 "$READY"
	fi
	mv -f "$READY" "$CHANNELS" || fail "can not replace $CHANNELS"
	backups_newest_first | tail -n +$((KEEP_BACKUPS + 1)) | while IFS= read -r b; do rm -f "$b"; done
}

# --- commands -------------------------------------------------------------------------------------------------------------
cmd_list() {
	start_work
	check_source
	load_index
	if [ -n "$COUNTRIES" ]; then
		country_prefixes
		country_names > "$WORK/names"
	else
		cat "$INDEX" > "$WORK/names"
	fi
	if [ -n "$1" ]; then grep -F -- "$1" "$WORK/names"; else cat "$WORK/names"; fi
	cleanup
}

check_source() {
	if [ -n "$SOURCE" ]; then
		[ -d "$SOURCE" ] || fail "$SOURCE: not a folder"
	else
		check_downloader
	fi
}

cmd_install() {
	[ $# -gt 0 ] || [ -n "$COUNTRIES" ] || { echo "ERROR: install needs at least one name or --country CC (see: $0 list)"; exit 2; }
	start_work
	check_source
	load_index
	: > "$WORK/names"
	for word in "$@"; do
		resolve "$word"
		echo "$RESOLVED" >> "$WORK/names"
	done
	if [ -n "$COUNTRIES" ]; then
		country_prefixes
		country_names >> "$WORK/names"
	fi
	files=""
	i=0
	while IFS= read -r name; do
		i=$((i + 1))
		get_file "$name" "$WORK/file-$i"
		check_content "$WORK/file-$i" "$name"
		log "$name: $(count_channels "$WORK/file-$i") channels, checked"
		files="$files $WORK/file-$i"
	done < "$WORK/names"
	# shellcheck disable=SC2086
	build "$WORK/new" $files || fail "no room for the new channels.conf in $TMPFS"
	before=$(count_channels "$CHANNELS")
	after=$(count_channels "$WORK/new")
	if [ -f "$CHANNELS" ] && cmp -s "$WORK/new" "$CHANNELS"; then
		log "$CHANNELS is unchanged ($after channels)"
		cleanup
		return 0
	fi
	if [ "$DRY" = 1 ]; then
		log "dry run: $CHANNELS would go from $before to $after channels ($MODE); nothing changed"
		cleanup
		return 0
	fi
	stop_vdr
	if [ "$MODE" = append ]; then  # VDR may have written channels it found when it stopped
		# shellcheck disable=SC2086
		build "$WORK/new" $files || fail "no room for the new channels.conf in $TMPFS"
		before=$(count_channels "$CHANNELS")
		after=$(count_channels "$WORK/new")
	fi
	keep_original
	write_channels "$WORK/new"
	log "$CHANNELS: $before -> $after channels ($MODE)"
	finish
}

cmd_status() {
	echo "channels.conf: $CHANNELS"
	if [ -f "$CHANNELS" ]; then
		echo "channels:      $(count_channels "$CHANNELS")"
	else
		echo "channels:      (no file)"
	fi
	echo "backups:"
	backups_newest_first | sed 's/^/  /'
	[ -f "$CHANNELS.orig" ] && echo "  $CHANNELS.orig (before the first install)"
	if use_systemd; then echo "VDR:           systemd unit $UNIT ($("$SYSTEMCTL" is-active "$UNIT" 2>/dev/null))"
	elif vdr_running; then echo "VDR:           running (not through systemd)"
	else echo "VDR:           not running"; fi
}

# The file is a copy of the user's own channels.conf: it goes back as it is, whatever is in it (channels of a plugin,
# ATSC, or nothing).
cmd_restore() {
	case ${1:-} in
		'')
			from=$(backups_newest_first | head -n 1)
			[ -n "$from" ] || fail "no backup of $CHANNELS" ;;
		original)
			from="$CHANNELS.orig"
			[ -f "$from" ] || fail "no original of $CHANNELS kept: nothing was installed since it was put back" ;;
		*) usage ;;
	esac
	[ "$DRY" = 1 ] && { log "dry run: would put $from back"; return 0; }
	start_work
	cat "$from" > "$WORK/restore" || fail "can not read $from"
	stop_vdr
	write_channels "$WORK/restore"
	rm -f "$from"
	# The original is channels.conf itself again: the next install keeps what is there then.
	[ -f "$CHANNELS.orig" ] && cmp -s "$WORK/restore" "$CHANNELS.orig" && rm -f "$CHANNELS.orig"
	log "$from put back ($(count_channels "$CHANNELS") channels)"
	finish
}

# --country CC (or --country=CC) may stand anywhere; getopts has no long options.
take=0
for a in "$@"; do
	shift
	if [ "$take" = 1 ]; then
		COUNTRIES="${COUNTRIES:+$COUNTRIES,}$a"
		take=0
		continue
	fi
	case $a in
		--country) take=1 ;;
		--country=?*) COUNTRIES="${COUNTRIES:+$COUNTRIES,}${a#*=}" ;;
		--country=) echo "ERROR: --country needs a country code"; exit 2 ;;
		*) set -- "$@" "$a" ;;
	esac
done
[ "$take" = 0 ] || { echo "ERROR: --country needs a country code"; exit 2; }
parse_opts "$@"
shift $((OPTIND - 1))
trim_log
command=${1:-}
[ $# -gt 0 ] && shift
case $command in
	list) cmd_list "${1:-}" ;;
	install) cmd_install "$@" ;;
	status|restore)
		[ -z "$COUNTRIES" ] || { echo "ERROR: --country goes with list or install"; exit 2; }
		"cmd_$command" "$@" ;;
	*) usage ;;
esac
