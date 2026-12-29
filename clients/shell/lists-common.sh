# lists-common.sh - shell functions shared by the update scripts of the receivers (sh + BusyBox, no bash).
#
# Sourced, never run. Used by clients/neutrino/channel-lists-update-neutrino.sh; written so that
# clients/shell/channel-lists-update.sh can use the same functions. The script that sources it sets:
#   LOG, LOG_LINES, QUIET  the log file, how many lines it keeps, 1: no output (only the log)
#   DOWNLOADER, INSECURE   curl, wget or python (empty: curl when installed, else a wget that checks certificates, else
#                          python with PYFETCH, else wget), 1: accept BusyBox wget without a certificate check
#   PYFETCH                fetch.py of the lite plugin, or empty: downloads with the Python of the image
#   NIM                    /proc/bus/nim_sockets (for has_tuner and tuners_known)
#   CRONTAB, CRON_MARK     the crontab command, the marker at the end of the weekly job (cron_lines)
#   ROOT                   prefix of the system files (the tests: a fake root), else empty (box_zone, country_of_zone)
# and defines fail() (log the error, clean up, exit 1).
# Only what every BusyBox has: head without its option -c (BusyBox head without FEATURE_FANCY_HEAD, as on OpenPLi 9.2
# and NI) and no command builtin (the ash of NI is built without it): head_bytes and have below instead.
# shellcheck shell=sh

# have NAME: NAME is a program (or a builtin) of this image. `type` is in every sh; `which` as a last resort.
have() {
	type "$1" >/dev/null 2>&1 || which "$1" >/dev/null 2>&1
}

# head_bytes N [FILE]: the first N bytes of FILE (or of stdin), what head with -c does elsewhere. From a file one read
# of N bytes; from a pipe (short reads) dd with iflag=fullblock where dd has it, else byte by byte (slow, but exact). A
# missing or unreadable FILE returns 1.
head_bytes() {
	if [ $# -gt 1 ]; then
		[ -r "$2" ] || return 1
		dd if="$2" bs="$1" count=1 2>/dev/null
		return
	fi
	if [ -z "$DD_FULLBLOCK" ]; then
		DD_FULLBLOCK=0
		[ "$(printf abc | dd bs=2 count=1 iflag=fullblock 2>/dev/null)" = ab ] && DD_FULLBLOCK=1
	fi
	if [ "$DD_FULLBLOCK" = 1 ]; then
		dd bs="$1" count=1 iflag=fullblock 2>/dev/null
	else
		dd bs=1 count="$1" 2>/dev/null
	fi
}

# hold_signals and release_signals: around the making of a lock or a work file. A signal that comes between the moment it is
# there and the moment the script knows it (its variable is set, so the EXIT trap removes it) waits for release_signals,
# which ends the run through the EXIT trap. unbroken PROGRAM ...: for the program that makes it, in a subshell or $( ): a
# hangup or Ctrl-C goes to the programs of a terminal too, and must not end it halfway.
hold_signals() {
	SIGNAL=""
	trap 'SIGNAL=1' INT TERM HUP PIPE
}

release_signals() {
	trap 'exit 1' INT TERM HUP PIPE
	[ -z "$SIGNAL" ] || exit 1
}

unbroken() {
	trap '' INT TERM HUP PIPE
	exec "$@"
}

# dead_lock: the lock folder is of a run that was killed (kill -9, too little memory): the process in its file pid is gone.
# It is moved away first, so only one of two runs takes it over; without the file the owner is unknown, so it stays.
dead_lock() {
	owner=$(cat "$LOCK_DIR/pid" 2>/dev/null)
	case $owner in ''|*[!0-9]*) return 1 ;; esac
	[ -d "/proc/$$" ] && [ ! -d "/proc/$owner" ] || return 1
	mv "$LOCK_DIR" "$LOCK_DIR.$$" 2>/dev/null || return 1
	if [ "$(cat "$LOCK_DIR.$$/pid" 2>/dev/null)" != "$owner" ]; then
		mv "$LOCK_DIR.$$" "$LOCK_DIR"  # another run took it over in between: it is that one's
		return 1
	fi
	rm -f "$LOCK_DIR.$$/pid"
	rmdir "$LOCK_DIR.$$" 2>/dev/null
	return 0
}

# take_lock: the lock folder $LOCK_DIR for this run (LOCK), with its process number in the file pid; free_lock: gone again.
take_lock() {
	(unbroken mkdir "$LOCK_DIR") 2>/dev/null || return 1
	LOCK=$LOCK_DIR
	echo $$ > "$LOCK/pid"
}

free_lock() {
	[ -z "$LOCK" ] || { rm -f "$LOCK/pid"; rmdir "$LOCK" 2>/dev/null; }
}

# The output to the terminal without a word of its own on stderr when the reader is gone (`| head -n 1`): the write
# fails, the PIPE trap of the script ends the run and removes the lock; dash ("echo: I/O error") and BusyBox ash
# ("write error: Broken pipe") would also say so on stderr.
log() {
	line="$(date '+%Y-%m-%d %H:%M:%S') $*"
	[ "$QUIET" = 1 ] || echo "$*" 2>/dev/null
	[ -L "$LOG" ] && return 0  # never write through a link
	{ echo "$line" >> "$LOG"; } 2>/dev/null  # the braces: also no word of the shell when it can not open the file
}

# Keep the log small: only its last LOG_LINES lines.
trim_log() {
	[ -f "$LOG" ] && [ ! -L "$LOG" ] || return 0
	n=$({ wc -l < "$LOG"; } 2>/dev/null | tr -d ' ')
	case $n in ''|*[!0-9]*) return 0 ;; esac
	if [ "$n" -gt "$LOG_LINES" ]; then
		{ tail -n "$LOG_LINES" "$LOG" > "$LOG.$$"; } 2>/dev/null && mv -f "$LOG.$$" "$LOG" 2>/dev/null
		rm -f "$LOG.$$"
	fi
}

# curl when installed, else wget; with only BusyBox wget (or none) the Python of the image, when it can check certificates.
# A DOWNLOADER set by the caller (or SATUPD_DOWNLOADER) is kept.
pick_downloader() {
	[ -n "$DOWNLOADER" ] || { have curl && DOWNLOADER=curl; }
	[ -n "$DOWNLOADER" ] || { have wget && ! busybox_wget && DOWNLOADER=wget; }
	[ -n "$DOWNLOADER" ] || { can_pyfetch && DOWNLOADER=python; }
	[ -n "$DOWNLOADER" ] || { have wget && DOWNLOADER=wget; }
	return 0
}

# can_pyfetch: fetch.py is there with a Python that can check certificates (FETCH_PYTHON).
FETCH_PYTHON=""
can_pyfetch() {
	[ -n "$PYFETCH" ] && [ -f "$PYFETCH" ] || return 1
	[ -z "$FETCH_PYTHON" ] || return 0
	for FETCH_PYTHON in python3 python python2; do
		have "$FETCH_PYTHON" && "$FETCH_PYTHON" "$PYFETCH" --check >/dev/null 2>&1 && return 0
	done
	FETCH_PYTHON=""
	return 1
}

# pyfetch URL FILE LIMIT SECONDS: a download with fetch.py. Its exit codes are those of curl, and 61: the clock is wrong.
pyfetch() {
	status=$(time_limit "$DL_TIMEOUT" "$FETCH_PYTHON" "$PYFETCH" "$1" "$2" "$3" "$4" 2>/dev/null)
}

# clock_wrong: the clock is before this script was made (many boxes start in 1970 until they receive a channel), so no
# certificate of a server can be right.
clock_wrong() {
	year=$(date '+%Y' 2>/dev/null)
	case $year in ''|*[!0-9]*) return 1 ;; esac
	[ "$year" -lt 2026 ]
}

fail_clock() {
	fail "the clock of this receiver is wrong ($(date '+%Y-%m-%d')), so it can not check the server. Set the clock (tune a channel, or set the time in the menu) and try again"
}

# A download that can not work stops before anything is fetched, with the reason (not as a missing SHA256SUMS).
check_downloader() {
	pick_downloader
	case $URL in https://*) [ "$INSECURE" = 1 ] || ! clock_wrong || fail_clock ;; esac
	[ -n "$DOWNLOADER" ] || fail "neither curl nor wget is installed"
	if [ "$DOWNLOADER" = python ]; then
		can_pyfetch || fail "the Python of this image can not check certificates (SATUPD_DOWNLOADER)"
		return 0
	fi
	have "$DOWNLOADER" || fail "$DOWNLOADER is not installed (SATUPD_DOWNLOADER)"
	if [ "$DOWNLOADER" = wget ] && busybox_wget; then
		[ "$INSECURE" = 1 ] || fail "this image has only BusyBox wget, which can not check the certificate of the server; install curl (opkg install curl) or run with -k to accept that"
		# Noted here, once per run: fetch runs in a subshell per list, where FETCH_NOTED would not stay set.
		log "note: downloading without a certificate check (-k)"
		FETCH_NOTED=1
	fi
	return 0
}

# BusyBox wget (with its own TLS) does not check the certificate of the server: the file and its checksum could come
# from anyone in between. Refused unless INSECURE=1 (-k); curl or GNU wget check it.
busybox_wget() {
	wget --help 2>&1 | head -n 3 | grep -qi busybox
}

# wget_once: the options that make GNU wget try once (it tries 20 times by default, with -T 120 up to ~40 minutes on a
# server that does not answer, all that time holding the lock) and tell the answer of the server (-S, for http_status);
# BusyBox wget tries once, has no such option and names the status of an error by itself.
wget_once() {
	busybox_wget || echo "--tries=1 -S"
}

# http_status FILE: the last HTTP status in what wget wrote on stderr (FILE); empty when there is none.
http_status() {
	sed -n 's|.*HTTP/[0-9.]* \([0-9][0-9][0-9]\).*|\1|p' "$1" 2>/dev/null | tail -n 1
}

# ca_opts: the CA bundle of the image for curl (--cacert) or GNU wget (--ca-certificate), when the image has one. NI and
# Tango's Neutrino have the bundle but no /etc/ssl/cert.pem and no hash links, so curl's default store finds no issuer
# (curl error 60) and every https download failed. SATUPD_CA: another bundle (or "none": the default store only).
ca_bundle() {
	case ${SATUPD_CA:-} in
		none) return 0 ;;
		?*) [ -f "$SATUPD_CA" ] && echo "$SATUPD_CA"; return 0 ;;
	esac
	for ca_file in /etc/ssl/certs/ca-certificates.crt /etc/pki/tls/certs/ca-bundle.crt /etc/ssl/cert.pem; do
		[ -f "$ca_file" ] && { echo "$ca_file"; return 0; }
	done
	return 0
}

ca_opts() {
	ca=$(ca_bundle)
	[ -n "$ca" ] || return 0
	case $1 in
		curl) echo "--cacert $ca" ;;
		wget) busybox_wget || echo "--ca-certificate=$ca" ;;
	esac
}

# time_limit SECONDS COMMAND...: COMMAND, stopped after SECONDS when the image has timeout: `timeout N` (coreutils,
# BusyBox from 1.30) or `timeout -t N` (older BusyBox); without timeout COMMAND runs as it is (its own -T still holds).
# coreutils gets --foreground: else timeout runs COMMAND in a process group of its own and Ctrl-C would wait for it.
# The form is found once per shell (the exit status of a stopped command: 124, or 143 for a TERM).
# 9>&-: without the lock of the plugin (fd 9 of channel-lists-update.sh). BusyBox timeout leaves a process that looks once
# a second whether COMMAND still runs; it has the open files of the script, and kept the lock for up to a second after it.
DL_TIMEOUT=${SATUPD_DL_TIMEOUT:-150}
time_limit() {
	if [ -z "$TIMEOUT_FORM" ]; then
		if timeout --foreground 5 sh -c : >/dev/null 2>&1 9>&-; then TIMEOUT_FORM=foreground
		elif timeout 5 sh -c : >/dev/null 2>&1 9>&-; then TIMEOUT_FORM=new
		elif timeout -t 5 sh -c : >/dev/null 2>&1 9>&-; then TIMEOUT_FORM=old
		else TIMEOUT_FORM=none
		fi
	fi
	tl_secs=$1
	shift
	case $TIMEOUT_FORM in
		foreground) timeout --foreground "$tl_secs" "$@" 9>&- ;;
		new) timeout "$tl_secs" "$@" 9>&- ;;
		old) timeout -t "$tl_secs" "$@" 9>&- ;;
		*) "$@" ;;
	esac
}

# sha256 of a file with whatever the image has (BusyBox and coreutils have sha256sum, NI for the Vu+ boxes only openssl,
# NI for the Coolstream boxes only Lua, which every Neutrino has for its plugins); empty when none.
sha256_of() {
	if have sha256sum; then
		sha256sum "$1" 2>/dev/null | awk '{ print $1 }'
	elif have openssl; then
		openssl dgst -sha256 "$1" 2>/dev/null | awk '{ print $NF }'
	elif have lua; then
		lua_sha256 "$1" 2>/dev/null
	fi
}

# lua_sha256 FILE: its sha256 (FIPS 180-4) in Lua 5.2 (bit32) or later (operators); an older Lua fails and prints nothing.
# About 7 seconds for satellites.xml and 17 for cables.xml on a Coolstream Trinity Duo.
lua_sha256() {
	lua - "$1" <<-'LUA'
		local file = assert(io.open(arg[1], "rb"))
		local data = file:read("*a")
		file:close()
		local bit = bit32 or assert(load([[
			local function rshift(a, n) return a >> n end
			return { rshift = rshift, rrotate = function(a, n) return (a >> n | a << (32 - n)) & 0xffffffff end,
				band = function(a, b) return a & b end, bnot = function(a) return ~a & 0xffffffff end,
				bxor = function(a, b, c) return a ~ b ~ (c or 0) end }]]))()
		local rshift, rrotate, band, bnot, bxor = bit.rshift, bit.rrotate, bit.band, bit.bnot, bit.bxor
		local floor, M = math.floor, 4294967296
		-- the constants: the first 32 bits of the fractions of the cube and square roots of the first primes
		local k, h, n, p = {}, {}, 0, 2
		local function fraction(x) return floor((x - floor(x)) * M) end
		while n < 64 do
			local prime = true
			for d = 2, floor(p ^ 0.5) do if p % d == 0 then prime = false end end
			if prime then
				n = n + 1
				k[n] = fraction(p ^ (1 / 3))
				if n <= 8 then h[n] = fraction(p ^ 0.5) end
			end
			p = p + 1
		end
		local size = #data
		data = data .. "\128" .. ("\0"):rep((55 - size) % 64 + 3)
		for i = 4, 0, -1 do data = data .. string.char(floor(size * 8 / 256 ^ i) % 256) end
		local w = {}
		for block = 1, #data, 64 do
			for i = 0, 15 do
				local b1, b2, b3, b4 = data:byte(block + i * 4, block + i * 4 + 3)
				w[i + 1] = ((b1 * 256 + b2) * 256 + b3) * 256 + b4
			end
			for i = 17, 64 do
				local x, y = w[i - 15], w[i - 2]
				w[i] = (w[i - 16] + bxor(rrotate(x, 7), rrotate(x, 18), rshift(x, 3)) + w[i - 7]
					+ bxor(rrotate(y, 17), rrotate(y, 19), rshift(y, 10))) % M
			end
			local a, b, c, d, e, f, g, j = h[1], h[2], h[3], h[4], h[5], h[6], h[7], h[8]
			for i = 1, 64 do
				local t1 = j + bxor(rrotate(e, 6), rrotate(e, 11), rrotate(e, 25)) + bxor(band(e, f), band(bnot(e), g)) + k[i] + w[i]
				local t2 = bxor(rrotate(a, 2), rrotate(a, 13), rrotate(a, 22)) + bxor(band(a, b), band(a, c), band(b, c))
				j, g, f, e, d, c, b, a = g, f, e, (d + t1) % M, c, b, a, (t1 + t2) % M
			end
			local s = { a, b, c, d, e, f, g, j }
			for i = 1, 8 do h[i] = (h[i] + s[i]) % M end
		end
		local out = {}
		for i = 1, 8 do out[i] = ("%08x"):format(h[i]) end
		print(table.concat(out))
	LUA
}

# The checksum of name $2 in the SHA256SUMS file $1 ("<sha256>  <name>" or "<sha256> *<name>"); empty when none.
sums_line() {
	awk -v n="$2" '($2 == n || $2 == "*" n) && $1 ~ /^[0-9a-f]+$/ && length($1) == 64 { print $1; exit }' "$1" 2>/dev/null
}

# http_error URL STATUS: the message for a server that answered with an error (STATUS: 404, ...; may be empty). 429 and
# 5xx pass by themselves. Else the lists moved or the address is wrong; for the default source (DEFAULT_URL of the script)
# a source of one's own is named.
http_error() {
	he_default=$DEFAULT_URL
	[ -n "$he_default" ] || he_default=//
	case $2 in
		429) echo "the server gets too many requests from this internet connection (429) for $1: try again later"; return ;;
		5??) echo "the server has a problem ($2) for $1: try again later"; return ;;
	esac
	case $1 in
		"$he_default"*) echo "the default source answered with an error${2:+ ($2)} for $1: its lists may have moved (a newer version of this script knows where); or use a source of your own with -u URL${CONF:+ (or URL= in $CONF)} or a local copy with -s DIR" ;;
		*) echo "the server answered with an error${2:+ ($2)} for $1 (wrong address?)" ;;
	esac
}

# server_of URL: scheme and host of URL (https://example.org/a/b -> https://example.org).
server_of() {
	printf '%s\n' "$1" | awk -F/ '{ print $1 "//" $3 }'
}

# fetch URL FILE LIMIT: download URL into FILE (on tmpfs), at most LIMIT bytes. Errors are explained with fail; a
# download above LIMIT is refused (wget has no size limit: its output is cut at LIMIT + 1 bytes). A server that already
# did not answer in this run (NO_ANSWER, set by fetch_quiet) is not asked again: one download timeout, not two.
fetch() {
	if [ -n "$NO_ANSWER" ] && [ "$NO_ANSWER" = "$(server_of "$1")" ]; then
		fail "no answer from the server for $1 ($NO_ANSWER_WHY)"
	fi
	pick_downloader
	if [ "$DOWNLOADER" = curl ]; then
		# shellcheck disable=SC2046  # ca_opts: an option and a path without spaces, or nothing
		status=$(curl -fsSL $(ca_opts curl) --max-time 120 --max-filesize "$3" -w '%{http_code}' -o "$2" "$1" 2>/dev/null)
		code=$?
		case $code in
			35|51|58|60|77)  # the certificates of the image may be too old: fetch.py brings its own
				if can_pyfetch; then
					DOWNLOADER=python
					fetch "$@"
					return
				fi ;;
		esac
		case $code in
			0) ;;
			28) fail "no answer from the server for $1 within 120 seconds" ;;
			22) fail "$(http_error "$1" "$status")" ;;
			35|51|58|60|77) fail "https does not work on this image (curl error $code; certificates missing?)" ;;
			63) fail "$1 is more than $3 bytes" ;;
			*) fail "download of $1 failed (curl error $code)" ;;
		esac
	elif [ "$DOWNLOADER" = python ]; then
		can_pyfetch || fail "the Python of this image can not check certificates"
		pyfetch "$1" "$2" "$3" 120
		code=$?
		case $code in
			0) ;;
			28|124|137|143) fail "no answer from the server for $1 in time" ;;
			22) fail "$(http_error "$1" "$status")" ;;
			60) fail "the certificate of the server is not right, so nothing was downloaded. Try again later" ;;
			61) fail_clock ;;
			63) fail "$1 is more than $3 bytes" ;;
			*) fail "download of $1 failed (no network connection?)" ;;
		esac
	elif [ "$DOWNLOADER" = wget ]; then
		if busybox_wget; then
			[ "$INSECURE" = 1 ] || fail "this image has only BusyBox wget, which can not check the certificate of the server; install curl (opkg install curl) or run with -k to accept that"
			[ -n "$FETCH_NOTED" ] || log "note: downloading without a certificate check (-k)"
			FETCH_NOTED=1
		fi
		# shellcheck disable=SC2046  # wget_once: options without spaces, or nothing
		{ time_limit "$DL_TIMEOUT" wget -q $(wget_once) $(ca_opts wget) -T 120 -O - "$1" 2> "$2.code"; echo "exit $?" >> "$2.code"; } | head_bytes $(($3 + 1)) > "$2"
		code=$(sed -n '$s/^exit //p' "$2.code" 2>/dev/null)
		status=$(http_status "$2.code")
		rm -f "$2.code"
		size=$(wc -c < "$2" | tr -d ' ')
		[ "$size" -le "$3" ] || fail "$1 is more than $3 bytes"
		case ${code:-1} in
			0) ;;
			124|137|143) fail "no answer from the server for $1 within $DL_TIMEOUT seconds" ;;
			8) fail "$(http_error "$1" "$status")" ;;
			5) fail "https does not work on this image (wget: certificate check failed)" ;;
			4) fail "no network connection (wget)" ;;
			*)
				case $status in [45]??) fail "$(http_error "$1" "$status")" ;; esac  # BusyBox wget
				fail "download of $1 failed (wget error $code; a BusyBox wget without https support also ends here)" ;;
		esac
	else
		fail "neither curl nor wget is installed"
	fi
}

# fetch_quiet URL FILE LIMIT: the same, but a failure only returns 1 (for SHA256SUMS, which may be missing). A server
# that does not answer is noted in NO_ANSWER (fetch then fails at once for it), and not asked again here either.
fetch_quiet() {
	pick_downloader
	rm -f "$2"
	[ -n "$NO_ANSWER" ] && [ "$NO_ANSWER" = "$(server_of "$1")" ] && return 1
	if [ "$DOWNLOADER" = curl ]; then
		# shellcheck disable=SC2046  # ca_opts: an option and a path without spaces, or nothing
		curl -fsSL $(ca_opts curl) --max-time 60 --max-filesize "$3" -o "$2" "$1" 2>/dev/null
		code=$?
		case $code in
			35|51|58|60|77)
				if can_pyfetch; then
					DOWNLOADER=python
					fetch_quiet "$@"
					return
				fi ;;
		esac
		if [ "$code" = 28 ]; then
			NO_ANSWER=$(server_of "$1")
			NO_ANSWER_WHY="none within 60 seconds for an earlier file"
		fi
		[ "$code" = 0 ] || { rm -f "$2"; return 1; }
	elif [ "$DOWNLOADER" = python ]; then
		can_pyfetch || return 1
		pyfetch "$1" "$2" "$3" 60
		code=$?
		case $code in 28|124|137|143) NO_ANSWER=$(server_of "$1"); NO_ANSWER_WHY="none in time for an earlier file" ;; esac
		[ "$code" = 0 ] || { rm -f "$2"; return 1; }
	elif [ "$DOWNLOADER" = wget ]; then
		if busybox_wget && [ "$INSECURE" != 1 ]; then return 1; fi
		# shellcheck disable=SC2046  # wget_once: options without spaces, or nothing
		{ time_limit "$DL_TIMEOUT" wget -q $(wget_once) $(ca_opts wget) -T 60 -O - "$1" 2>/dev/null; echo $? > "$2.code"; } | head_bytes "$3" > "$2"
		code=$(cat "$2.code" 2>/dev/null)
		rm -f "$2.code"
		case $code in
			124|137|143) NO_ANSWER=$(server_of "$1"); NO_ANSWER_WHY="none within $DL_TIMEOUT seconds for an earlier file" ;;
			4) NO_ANSWER=$(server_of "$1"); NO_ANSWER_WHY="network failure for an earlier file (wget)" ;;
		esac
	else
		return 1
	fi
	[ -s "$2" ]
}

# QAM-B (J.83 annex B, cable in North America) in a line of nim_sockets, in the ways a driver may write it. enigma2 reads
# its channels from atsc.xml, not from cables.xml.
ANNEX_B='(J\.?83[-_ .]*(ANNEX[-_ .]*)?B|DVB-?C[-_ .]*ANNEX[-_ .]*B|QAM[-_ ]?B)([^A-Z0-9]|$)'

# A tuner that is there and that enigma2 is set to use for ATSC ($SETTINGS). A DVB-C tuner whose driver can do QAM-B too
# says only DVB-C in nim_sockets; enigma2 offers it ATSC in the tuner setup, off until the user switches it on (OpenATV:
# atsc.configMode, OpenPLi and OpenViX: configModeATSC).
atsc_switched_on() {
	[ "${SETTINGS+set}" ] && [ -r "$SETTINGS" ] || return 1  # the Neutrino and VDR scripts have none
	# shellcheck disable=SC2013  # slot numbers, one word per line
	for slot in $(sed -n 's/^config\.Nims\.\([0-9][0-9]*\)\.atsc\.configMode=enabled.*/\1/p
		s/^config\.Nims\.\([0-9][0-9]*\)\.configModeATSC=[Tt]rue.*/\1/p' "$SETTINGS"); do
		grep -q "^[[:space:]]*NIM Socket $slot:" "$NIM" && return 0
	done
	return 1
}

# A tuner for $1 (satellites, cables, terrestrial or atsc) in $NIM (/proc/bus/nim_sockets, which the Vu+ and other drivers
# have under every image, Neutrino too): its "Type:" line, or a "Mode n:" line of a multi-standard tuner ("Type: DVB-S2",
# "Type: DVB-T2", "Mode 1: DVB-C"), read as enigma2's NimManager reads it.
has_tuner() {
	tuner_line='^[[:space:]]*(Type|Mode [0-9]+)[[:space:]]*:[[:space:]]*'
	[ -r "$NIM" ] || return 1
	case $1 in
		satellites) grep -qiE "$tuner_line(DVB-S)" "$NIM" ;;
		cables) grep -iE "$tuner_line(DVB-C|J83)" "$NIM" | grep -qviE "$tuner_line$ANNEX_B" ;;
		terrestrial) grep -qiE "$tuner_line(DVB-T)" "$NIM" ;;
		atsc) grep -qiE "$tuner_line(ATSC|$ANNEX_B)" "$NIM" || atsc_switched_on ;;
		*) return 1 ;;
	esac
}

# Any tuner line at all: without one (no nim_sockets, or an empty one) the tuners of the box are unknown.
tuners_known() {
	[ -r "$NIM" ] && grep -qiE "^[[:space:]]*(Type|Mode [0-9]+)[[:space:]]*:" "$NIM"
}

# The kind of tuner of a list, for the messages.
tuner_word() {
	case $1 in satellites) echo satellite ;; cables) echo cable ;; atsc) echo "ATSC or QAM-B cable" ;; *) echo terrestrial ;; esac
}

# box_zone: the time zone of the system (Europe/Amsterdam): /etc/timezone, else where /etc/localtime points
# to. Also when /etc/timezone names no place (Universal): older enigma2 (OpenPLi up to 7.2) sets only the link.
box_zone() {
	bz=$(sed -n 1p "$ROOT/etc/timezone" 2>/dev/null | tr -d ' \r')
	case $bz in
		Etc/*) ;;
		*/*) echo "$bz"; return ;;
	esac
	bz_link=$(readlink "$ROOT/etc/localtime" 2>/dev/null | sed -n 's|.*zoneinfo/||p')
	echo "${bz_link:-$bz}"
}

# country_of_zone ZONE: its country (small letters) in the zone.tab of the system; empty when unknown.
country_of_zone() {
	awk -v z="$1" '!/^#/ && $3 == z { print tolower(substr($1, 1, 2)); exit }' "$ROOT/usr/share/zoneinfo/zone.tab" 2>/dev/null
}

# copy_whole SRC DST: copy SRC to DST (mode 644) through a temporary file next to DST, flushed before it is renamed:
# after a full flash or a power cut there is the whole copy or none, never half a file that a later run keeps or puts
# back.
copy_whole() {
	cw_tmp="$(dirname "$2")/.$(basename "$2").$$"
	cp "$1" "$cw_tmp" 2>/dev/null && cmp -s "$1" "$cw_tmp" && chmod 644 "$cw_tmp" && sync && mv -f "$cw_tmp" "$2" &&
		sync && return 0
	rm -f "$cw_tmp"
	return 1
}

# same_list NEW CURRENT: NEW is the same list as CURRENT, byte for byte or apart from the line with the time of the run
# ("File created on ..." in the comment at the top of the results), which every run of the results writes anew. Such a
# list is "unchanged": installing it would replace the backup with the same content and lose the list of before the
# last real change. A missing CURRENT is not the same. Two files next to NEW (on tmpfs) for the comparison.
same_list() {
	[ -f "$2" ] || return 1
	cmp -s "$1" "$2" && return 0
	awk 'NR <= 20 && !d && /File created on/ { d = 1; next } { print }' "$1" > "$1.cmp-a" 2>/dev/null
	awk 'NR <= 20 && !d && /File created on/ { d = 1; next } { print }' "$2" > "$1.cmp-b" 2>/dev/null
	cmp -s "$1.cmp-a" "$1.cmp-b"
	sl_rc=$?
	rm -f "$1.cmp-a" "$1.cmp-b"
	return $sl_rc
}

# cron_lines mine|others PATH: the lines of root's crontab that are the weekly job of this script (mine), or all other
# lines (others); empty lines are left out. The job is the line that ends in the marker "# $CRON_MARK", whatever the
# file name of the script, or a line of an older version without the marker whose command is the script itself (PATH):
# cron replaces that with a job with the marker. Every other line stays, also lines that only mention the name, such as
# the plugin's own "/usr/bin/channel-lists-update --tool cron ... | logger -t channel-lists-update". Only awk as BusyBox
# has it; "crontab -l" without a crontab prints nothing here.
# crontab_write: the crontab from stdin. An image with the crontab applet but no crond and no crontabs folder (OpenPLi
# 7.3, neutrino-ddt) answers "can't change directory": then cron is not available there, said as such.
crontab_write() {
	if ! cw_out=$("$CRONTAB" - 2>&1); then
		case $cw_out in
			*"can't change directory"*|*"can't change dir"*)
				fail "cron is not available on this image: crontab can not write its folder (${cw_out#crontab: }); crond is not set up. Run $(basename "$0") by hand to update the lists" ;;
		esac
		fail "could not write the crontab${cw_out:+ ($cw_out)}"
	fi
}

# cron_command PATH: the script as the command of the weekly job; with sh when the file is not executable (started as
# "sh script", or from the menu of Neutrino): cron could not run it then.
cron_command() {
	if [ -x "$1" ]; then echo "$1"; else echo "/bin/sh $1"; fi
}

cron_lines() {
	"$CRONTAB" -l 2>/dev/null | awk -v want="$1" -v mark="# $CRON_MARK" -v path="$2" '
		{
			line = $0
			sub(/[ \t\r]+$/, "", line)
			if (line ~ /^[ \t]*$/) next
			ours = length(line) >= length(mark) && substr(line, length(line) - length(mark) + 1) == mark
			if (!ours && index(line, "#") == 0 && $6 == path) ours = 1
			if ((want == "mine") == ours) print line
		}'
}
