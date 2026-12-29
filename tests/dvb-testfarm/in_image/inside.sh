#!/bin/sh
# inside.sh GROUP: one group of checks in the image of a receiver, with the image's own /bin/sh, BusyBox, Python, opkg and
#   OpenSSL. farm_images.py starts it, each group in a new container. GROUP: env, script, lists, lite, cli, langpack,
#   neutrino, shells, online.
#   Every check prints one line "@@ <id> <ok|fail|skip|info> <note>"; the rest of the output is the log.
#   In /t (prepare.sh makes it): art/ (channel-lists-update.sh and the packages), feed/ (the results branch), feed-created/ (the
#   same lists with only their "File created on" line changed), feed-older/ (satellites.xml with one transponder less),
#   ref/ (lists per country and position put together on the computer), fixtures/, in_image/ (this folder).
#   KIND = oe-a, vti, other or neutrino (what the script must recognise); FEED_URL = the address of a server with feed/.
# No `command` builtin and no `head -c`: NI's BusyBox sh and OpenPLi's head lack them.
T=${T:-/t}
KIND=${KIND:-oe-a}
FEED_URL=${FEED_URL:-}
S=$T/art/channel-lists-update.sh
L=$T/feed/formats/enigma2
LC=$T/feed-created/formats/enigma2
FX=$T/fixtures
W=/tmp/in-image
mkdir -p "$W"
export SATUPD_NIM="$FX/nim-satellite"

res() { echo "@@ $1 $2 $3"; }
have() {
	for d in /bin /usr/bin /sbin /usr/sbin /usr/local/bin; do [ -x "$d/$1" ] && return 0; done
	return 1
}
# run: the command with its output in the log and in $W/out; $rc = exit code
run() {
	echo "\$ $*"
	"$@" > "$W/out" 2>&1
	rc=$?
	cat "$W/out"
	echo "(rc=$rc)"
}
says() { grep -qi -- "$1" "$W/out"; }
md5() { if [ -f "$1" ]; then md5sum "$1" | cut -d' ' -f1; else echo none; fi; }
same() { [ "$(md5 "$1")" = "$(md5 "$2")" ]; }
orig() { cat "$W/orig.$1"; }  # md5 of the image's /etc/tuxbox/<list>.xml before the script tests

case $KIND in
	oe-a) D=/etc/enigma2 ;;
	*) D=/etc/tuxbox ;;
esac

# What the box has and the container does not: an image whose /etc is a link to /var/etc (DDT) gets an empty /etc from
# Docker (its own hosts and resolv.conf), so its files are linked back; /etc/enigma2, which enigma2 makes at its first
# start, is missing in some images.
if [ ! -e /etc/passwd ] && [ -d /var/etc ]; then
	for f in /var/etc/*; do [ -e "/etc/${f##*/}" ] || ln -s "$f" "/etc/${f##*/}"; done
	echo "note: /etc of the image is a link to /var/etc: its files linked into the /etc of the container"
fi
if [ "$KIND" = oe-a ] && [ ! -d /etc/enigma2 ]; then
	mkdir -p /etc/enigma2
	echo "note: no /etc/enigma2 in the image (enigma2 makes it at its first start): created"
fi

group_env() {
	res env.arch info "$(uname -m)"
	# shellcheck disable=SC2012
	res env.sh info "$(ls -l /bin/sh | sed 's/.*-> //')"
	res env.busybox info "$(busybox 2>&1 | sed -n 1p | cut -d' ' -f1-2)"
	for p in python3 python; do
		if have $p; then res env.$p info "$($p -V 2>&1)"; fi
	done
	if have openssl; then res env.openssl info "$(openssl version 2>&1 | sed -n 1p)"; fi
	if have curl; then res env.curl info "$(curl --version 2>&1 | sed -n 1p | cut -d' ' -f1-2)"; else res env.curl info none; fi
	# shellcheck disable=SC2012
	w=$(ls -l "$(which wget 2>/dev/null)" 2>/dev/null | sed 's/.*-> //')
	if wget --version 2>&1 | grep -q 'GNU Wget'; then res env.wget info "GNU $(wget --version 2>&1 | sed -n 1p | cut -d' ' -f3)"; else res env.wget info "BusyBox (${w:-none})"; fi
	if have opkg; then res env.opkg info "$(opkg --version 2>&1 | sed -n 1p)"; else res env.opkg info none; fi
	if have crontab; then res env.crontab info yes; else res env.crontab info none; fi
	res env.image info "$(sed -n 1,2p /etc/issue 2>/dev/null | sed 's/\\[nl]//g; s/ *$//' | tr '\n' ' ')"
}

# atsc.xml with made-up tuners (no ATSC hardware) and a small list of our own.
script_atsc() {
	A="$FX/atsc/formats/enigma2"
	grep -q 'atsc.xml' "$S" || { res script.atsc skip "this version of the script has no atsc.xml"; return; }
	ok=1
	orig_atsc=$(md5 /etc/tuxbox/atsc.xml)
	for n in nim-satellite nim-multi; do
		SATUPD_NIM="$FX/$n" run sh "$S" status
		[ $rc -eq 0 ] && ! says atsc || ok=0
		SATUPD_NIM="$FX/$n" run sh "$S" -n -s "$L"
		[ $rc -eq 0 ] && ! says atsc || ok=0
	done
	if [ $ok = 1 ] && [ ! -f /etc/enigma2/atsc.xml ]; then res script.atsc_none ok "satellite, terrestrial and cable tuners: atsc.xml never named or installed"; else res script.atsc_none fail "atsc named or installed without a tuner for it"; fi
	for n in "nim-atsc script.atsc_atsc" "nim-qamb script.atsc_qamb" "nim-multi script.atsc_switched_on"; do
		id=${n#* }
		n=${n% *}
		ok=1
		: > "$W/set"
		[ "$n" != nim-multi ] || echo "config.Nims.1.atsc.configMode=enabled" > "$W/set"
		export SATUPD_SETTINGS="$W/set"
		SATUPD_NIM="$FX/$n" run sh "$S" status
		says "ATSC or QAM-B cable yes" || ok=0
		SATUPD_NIM="$FX/$n" run sh "$S" -s "$A" -l atsc
		[ $rc -eq 0 ] && same "$D/atsc.xml" "$A/atsc.xml" || ok=0
		SATUPD_NIM="$FX/$n" run sh "$S" -s "$A" -l atsc
		[ $rc -eq 0 ] && says unchanged || ok=0
		SATUPD_NIM="$FX/$n" run sh "$S" restore -l atsc
		[ $rc -eq 0 ] && [ "$(md5 /etc/tuxbox/atsc.xml)" = "$orig_atsc" ] || ok=0
		[ "$D" != /etc/enigma2 ] || [ ! -f /etc/enigma2/atsc.xml ] || ok=0
		unset SATUPD_SETTINGS
		if [ $ok = 1 ]; then res "$id" ok "$n: status, atsc.xml installed over the image's, unchanged, restored (made-up tuner)"; else res "$id" fail "rc=$rc"; fi
	done
}

script_default_source() {
	run sh "$S" -n -l satellites
	if [ $rc -eq 0 ]; then
		res script.default_source ok "default source over TLS: downloaded and checked"
	elif says "certificate" && ! have curl && ! wget --version 2>&1 | grep -q 'GNU Wget'; then
		res script.default_source ok "only BusyBox wget: refused without -k with the certificate explanation, as it should"
	elif says "certificate"; then
		res script.default_source fail "certificate problem with curl/GNU wget (CA bundle of the image?)"
	else
		res script.default_source fail "rc=$rc"
	fi
}

group_script() {
	[ -r "$S" ] || { res script.present fail "no $S"; return; }
	for f in satellites.xml cables.xml terrestrial.xml; do
		echo "before: /etc/tuxbox/$f $(md5 /etc/tuxbox/$f) $D/$f $(md5 $D/$f)"
		md5 "/etc/tuxbox/$f" > "$W/orig.${f%.xml}"
	done
	crontab -l > "$W/crontab.before" 2>/dev/null

	run sh "$S" status
	case $KIND in
		oe-a) word="OE-A" ;; vti) word="VTi" ;; *) word="" ;;
	esac
	if [ $rc -eq 0 ] && says "$D" && { [ -z "$word" ] || says "$word"; } && says satellites; then
		res script.status ok "kind $KIND, lists to $D, satellite tuners"
	else
		res script.status fail "rc=$rc, expected kind $KIND and $D"
	fi

	before=$(md5 "$D/satellites.xml")
	run sh "$S" -n -s "$L"
	if [ $rc -eq 0 ] && [ "$(md5 "$D/satellites.xml")" = "$before" ] && [ "$(md5 /etc/tuxbox/satellites.xml)" = "$(orig satellites)" ]; then
		res script.dryrun ok "-n -s: checked, nothing changed"
	else
		res script.dryrun fail "rc=$rc or a file changed"
	fi

	run sh "$S" -s "$L"
	ok=1
	[ $rc -eq 0 ] || ok=0
	same "$D/satellites.xml" "$L/satellites.xml" || ok=0
	[ -f "$D/cables.xml" ] && ! same "$D/cables.xml" "$L/cables.xml" && [ "$D" = /etc/enigma2 ] && ok=0
	if [ "$D" = /etc/tuxbox ]; then [ "$(md5 /etc/tuxbox/satellites.xml.orig)" = "$(orig satellites)" ] || ok=0; fi
	[ "$D" = /etc/enigma2 ] && [ "$(md5 /etc/tuxbox/satellites.xml)" != "$(orig satellites)" ] && ok=0
	run sh "$S" -s "$L"
	[ $rc -eq 0 ] && says unchanged || ok=0
	if [ $ok = 1 ]; then res script.update_sat ok "install over the image's list without -f, unchanged on the second run"; else res script.update_sat fail "see the log"; fi

	run sh "$S" -s "$LC"
	if [ $rc -eq 0 ] && says unchanged && same "$D/satellites.xml" "$L/satellites.xml"; then
		res script.created_only ok "lists with only a new File created on line: unchanged"
	else
		res script.created_only fail "rc=$rc"
	fi

	# -c all: the full lists (without it the country of the time zone, group lists)
	run sh "$S" -l all -c all -s "$L"
	if [ $rc -eq 0 ] && same "$D/cables.xml" "$L/cables.xml" && same "$D/terrestrial.xml" "$L/terrestrial.xml"; then
		res script.lists_all ok "-l all -c all: the full cables.xml and terrestrial.xml without a tuner for them"
	else
		res script.lists_all fail "rc=$rc"
	fi

	# previous: install an older version (feed-older: one transponder less), then go back to the one before it
	run sh "$S" -l satellites -s "$T/feed-older/formats/enigma2"
	ok=1
	[ $rc -eq 0 ] && same "$D/satellites.xml" "$T/feed-older/formats/enigma2/satellites.xml" || ok=0
	run sh "$S" previous -l satellites
	[ $rc -eq 0 ] && same "$D/satellites.xml" "$L/satellites.xml" && [ ! -f "$D/satellites.xml.channel-lists-update.bak" ] || ok=0
	run sh "$S" previous -l satellites
	if [ $ok = 1 ]; then res script.previous ok "previous: the version of before the last update back, .bak gone (once; second time rc=$rc)"; else res script.previous fail "see the log"; fi

	printf 'SOURCE=%s\nLISTS=satellites\n' "$L" > /etc/channel-lists-update.conf
	run sh "$S" -n
	if [ $rc -eq 0 ] && ! says "error"; then res script.source_conf ok "SOURCE= and LISTS= in /etc/channel-lists-update.conf"; else res script.source_conf fail "rc=$rc"; fi
	rm -f /etc/channel-lists-update.conf

	SATUPD_NIM="$FX/nim-multi" run sh "$S" status
	if says cables && says terrestrial; then
		SATUPD_NIM="$FX/nim-multi" run sh "$S" -n -s "$L"
		if [ $rc -eq 0 ] && says cables.xml && says terrestrial.xml; then res script.auto_multi ok "auto with a DVB-S2 + DVB-T2/C tuner: all three lists"; else res script.auto_multi fail "rc=$rc"; fi
	else
		res script.auto_multi fail "status does not name cables and terrestrial for the multi-standard tuner"
	fi
	SATUPD_NIM=/nonexistent run sh "$S" -n -s "$L"
	if [ $rc -eq 0 ] && says unknown; then res script.no_tuners ok "no nim_sockets: only satellites.xml with a note"; else res script.no_tuners fail "rc=$rc"; fi

	script_atsc

	if [ -n "$FEED_URL" ]; then
		run sh "$S" -n -u "$FEED_URL/formats/enigma2"
		if [ $rc -eq 0 ]; then
			res script.http ok "-u http://: downloaded with the image's tools"
		else
			run sh "$S" -n -k -u "$FEED_URL/formats/enigma2"
			if [ $rc -eq 0 ]; then res script.http ok "-u http:// needs -k on this image (BusyBox wget only)"; else res script.http fail "rc=$rc"; fi
		fi
	else
		res script.http skip "no FEED_URL"
	fi

	[ -n "${OFFLINE:-}" ] || script_default_source

	if have crontab; then
		run sh "$S" cron
		c1=$rc
		nocrond=0; says "cron is not available on this image" && nocrond=1  # a crontab command without crond
		n=$(crontab -l 2>/dev/null | grep -c 'channel-lists-update.sh')
		run sh "$S" uncron
		n2=$(crontab -l 2>/dev/null | grep -c 'channel-lists-update.sh')
		if [ $c1 -eq 0 ] && [ "$n" = 1 ] && [ $rc -eq 0 ] && [ "$n2" = 0 ]; then res script.cron ok "cron adds one line with the marker, uncron removes it"
		elif [ $nocrond = 1 ] && [ $c1 -ne 0 ] && [ "$n" = 0 ] && [ "$n2" = 0 ]; then res script.cron ok "crontab without crond: cron says that cron is not available and changes nothing"
		else res script.cron fail "lines after cron $n, after uncron $n2"; fi
	else
		run sh "$S" cron
		if [ $rc -eq 0 ] && says "not available"; then res script.cron ok "no crontab: cron says not available and changes nothing"; else res script.cron fail "rc=$rc"; fi
	fi

	run sh "$S" restore
	ok=1
	[ $rc -eq 0 ] || ok=0
	for f in satellites cables terrestrial; do
		[ "$(md5 /etc/tuxbox/$f.xml)" = "$(orig $f)" ] || ok=0
		if [ "$D" = /etc/enigma2 ]; then [ -f "/etc/enigma2/$f.xml" ] && ok=0; fi
		[ -f "$D/$f.xml.orig" ] && ok=0
	done
	if [ $ok = 1 ]; then res script.restore ok "the image's lists back (md5), own files gone"; else res script.restore fail "rc=$rc, see the before/after md5 in the log"; fi
	for f in satellites.xml cables.xml terrestrial.xml; do echo "after: /etc/tuxbox/$f $(md5 /etc/tuxbox/$f) $D/$f $(md5 $D/$f)"; done
}

# Shells and downloaders: the client with each downloader the image has (SATUPD_DOWNLOADER), BusyBox wget through a link to
# the image's BusyBox (-k), and BusyBox sh as the shell, each installing the lists over http from the server of the test,
# unchanged on the second run, then restore/original. A downloader the image does not have: skip.
# shellcheck disable=SC2086  # $envs and $opts are split on purpose
shell_case() {  # shell_case ID NOTE KIND OPTS ENV... -- SHELL...   (KIND enigma2 or neutrino)
	id=$1; note=$2; kind=$3; opts=$4; shift 4
	envs=""
	while [ "$1" != -- ]; do envs="$envs $1"; shift; done
	shift
	ok=1
	if [ "$kind" = neutrino ]; then
		run env $envs "$@" "$NS" $opts -R none -o satellites -u "$FEED_URL/formats/neutrino"
		[ $rc -eq 0 ] && same "$C/satellites.xml" "$NL/satellites.xml" || ok=0
		run env $envs "$@" "$NS" $opts -R none -o satellites -u "$FEED_URL/formats/neutrino"
		[ $rc -eq 0 ] && says "up to date" || ok=0
		run env $envs "$@" "$NS" original -R none
		[ $rc -eq 0 ] && [ "$(md5 "$C/satellites.xml")" = "$(cat "$W/norig.satellites")" ] || ok=0
	else
		run env $envs "$@" "$S" $opts -l satellites -u "$FEED_URL/formats/enigma2"
		[ $rc -eq 0 ] && same "$D/satellites.xml" "$L/satellites.xml" || ok=0
		run env $envs "$@" "$S" $opts -l satellites -u "$FEED_URL/formats/enigma2"
		[ $rc -eq 0 ] && says unchanged || ok=0
		run env $envs "$@" "$S" restore
		[ $rc -eq 0 ] && [ "$(md5 /etc/tuxbox/satellites.xml)" = "$(orig satellites)" ] || ok=0
		if [ "$D" = /etc/enigma2 ]; then [ -f /etc/enigma2/satellites.xml ] && ok=0; fi
	fi
	if [ $ok = 1 ]; then res "shells.$id" ok "$note: installed over http, unchanged on the second run, the image's list back"; else res "shells.$id" fail "$note: see the log"; fi
}

group_shells() {
	[ -n "$FEED_URL" ] || { res shells.feed skip "no FEED_URL"; return; }
	if [ "$KIND" = neutrino ]; then
		k=neutrino p=neutrino_
		NS=$T/art/neutrino/channel-lists-update-neutrino.sh
		NL=$T/feed/formats/neutrino
		C=/var/tuxbox/config
		mkdir -p "$C"
		for f in satellites cables terrestrial; do md5 "$C/$f.xml" > "$W/norig.$f"; done
	else
		k=enigma2 p=script_
		for f in satellites.xml cables.xml terrestrial.xml; do md5 "/etc/tuxbox/$f" > "$W/orig.${f%.xml}"; done
	fi
	mkdir -p "$W/bbwget"
	bb=""
	for b in /bin/busybox /usr/bin/busybox /bin/busybox.nosuid; do [ -x "$b" ] && { bb=$b; break; }; done
	[ -n "$bb" ] || { res shells.busybox fail "no busybox"; return; }
	ln -sf "$bb" "$W/bbwget/wget"
	if wget --version 2>&1 | grep -q 'GNU Wget'; then
		shell_case "${p}gnuwget" "GNU wget $(wget --version 2>&1 | sed -n 1p | cut -d' ' -f3)" $k "" SATUPD_DOWNLOADER=wget -- sh
	else
		res "shells.${p}gnuwget" skip "no GNU wget in this image"
	fi
	if have curl; then
		shell_case "${p}curl" "curl $(curl --version 2>&1 | sed -n 1p | cut -d' ' -f2)" $k "" SATUPD_DOWNLOADER=curl -- sh
	else
		res "shells.${p}curl" skip "no curl in this image"
	fi
	if "$bb" --list 2>/dev/null | grep -qx wget; then
		shell_case "${p}bbwget" "BusyBox wget ($(busybox 2>&1 | sed -n 1p | cut -d' ' -f2)) with -k" $k "-k" SATUPD_DOWNLOADER=wget PATH="$W/bbwget:$PATH" -- sh
	else
		res "shells.${p}bbwget" skip "the BusyBox of this image has no wget applet"
	fi
	shell_case "${p}bbsh" "BusyBox sh ($(busybox 2>&1 | sed -n 1p | cut -d' ' -f2)) as the shell" $k "-k" -- "$bb" sh
}

# Lists per country and position (index.json and its parts). The image's BusyBox awk,
# sed and sha256sum put the lists together; ref/ holds the same choices put together by prepare.sh on the computer.
group_lists() {
	[ -r "$S" ] || { res lists.present fail "no $S"; return; }
	[ -f "$L/index.json" ] || { res lists.index skip "the results of this commit have no index.json"; return; }
	R=$T/ref
	export SATUPD_SETTINGS=/nonexistent SATUPD_TUNERS=/nonexistent
	tz_before=$(cat /etc/timezone 2>/dev/null)
	rm -f /etc/channel-lists-update.conf

	ok=1; bad=""
	for c in "a -l all -c nl -p 19.2E,13.0E" "b -l cables -C de -e" "c -l terrestrial -T de,nl"; do
		# shellcheck disable=SC2086
		set -- $c
		n=$1; shift
		mkdir -p "$W/$n"
		run sh "$S" -s "$L" -d "$W/$n" "$@"
		[ $rc -eq 0 ] || { ok=0; bad="$bad $n:rc=$rc"; }
		for f in "$R/$n"/*.xml; do
			same "$f" "$W/$n/$(basename "$f")" || { ok=0; bad="$bad $n/$(basename "$f")"; }
		done
	done
	if [ $ok = 1 ]; then
		res lists.compose ok "-c nl -p 19.2E,13.0E, -C de -e, -T de,nl: the lists put together from the parts with the image's tools, byte for byte as the reference"
	else
		res lists.compose fail "differs from the reference or failed:$bad"
	fi

	mkdir -p "$W/d"
	SATUPD_SETTINGS=$FX/settings run sh "$S" -s "$L" -d "$W/d" -l satellites -p auto
	n=$(grep -c '<sat ' "$W/d/satellites.xml" 2>/dev/null)
	if [ $rc -eq 0 ] && same "$R/d/satellites.xml" "$W/d/satellites.xml" && [ "$n" = 4 ]; then
		res lists.p_auto ok "-p auto: the four positions of the tuner settings (fixture), as the reference"
	else
		res lists.p_auto fail "rc=$rc, $n positions"
	fi

	# the parts are checked against the index, the index against SHA256SUMS
	rm -rf "$W/bad" "$W/e"
	cp -R "$L" "$W/bad" && mkdir -p "$W/e"
	echo "<!-- changed -->" >> "$W/bad/cables/nl.xml"
	run sh "$S" -s "$W/bad" -d "$W/e" -l cables -C nl
	ok=1
	[ $rc -ne 0 ] && says "does not match index.json" && [ ! -f "$W/e/cables.xml" ] || ok=0
	cp "$L/cables/nl.xml" "$W/bad/cables/nl.xml"
	echo " " >> "$W/bad/index.json"
	run sh "$S" -s "$W/bad" -d "$W/e" -l cables -C nl
	[ $rc -eq 0 ] && same "$W/e/cables.xml" "$L/cables.xml" || ok=0
	if [ $ok = 1 ]; then
		res lists.parts_checked ok "a changed part is refused (does not match index.json); an index that does not match SHA256SUMS: the full list"
	else
		res lists.parts_checked fail "see the log"
	fi
	rm -rf "$W/bad"

	run sh "$S" countries -s "$L"
	if [ $rc -eq 0 ] && says "^nl  *Netherlands" && says "^cables:" && says "^terrestrial:"; then
		res lists.countries ok "countries: the countries of the index (cables and terrestrial)"
	else
		res lists.countries fail "rc=$rc"
	fi

	echo Europe/Berlin > /etc/timezone
	run sh "$S" suggest -s "$L"
	s1=$rc; p1=0
	says "proposal de (the time zone)" && p1=1
	mkdir -p "$W/f"
	run sh "$S" -s "$L" -d "$W/f" -l cables
	if [ $s1 -eq 0 ] && [ $p1 = 1 ] && [ $rc -eq 0 ] && says "put together from .* de (proposal\|put together from .* de (auto\|put together from .* de"; then
		res lists.auto_country ok "auto without a tuner setting: the country of the time zone (Europe/Berlin -> de), suggest says why"
	else
		res lists.auto_country fail "suggest rc=$s1 (proposal de: $p1), update rc=$rc"
	fi

	run sh "$S" set COUNTRIES=nl
	ok=1
	[ $rc -eq 0 ] && grep -q '^COUNTRIES=nl$' /etc/channel-lists-update.conf || ok=0
	run sh "$S" -s "$L" -l cables
	[ $rc -eq 0 ] && says "nl (chosen)" || ok=0
	run sh "$S" proposal
	[ $rc -eq 0 ] && grep -q "^cables	nl	" "$W/out" || ok=0
	run sh "$S" set COUNTRIES=
	[ $rc -eq 0 ] && ! grep -q '^COUNTRIES=' /etc/channel-lists-update.conf 2>/dev/null || ok=0
	if [ $ok = 1 ]; then
		res lists.set ok "set COUNTRIES=nl: saved and used, proposal shows it (the lite plugin's view), set COUNTRIES= removes it"
	else
		res lists.set fail "see the log"
	fi
	run sh "$S" restore -l cables

	if have crontab; then
		run sh "$S" cron -c nl -p 19.2E
		c1=$rc
		nocrond=0; says "cron is not available on this image" && nocrond=1
		line=$(crontab -l 2>/dev/null | grep 'channel-lists-update.sh')
		echo "cron line: $line"
		run sh "$S" uncron
		case $line in
			*"-c nl"*"-p 19.2E"*|*"-p 19.2E"*"-c nl"*)
				if [ $c1 -eq 0 ]; then res lists.cron ok "cron -c nl -p 19.2E: the weekly line keeps the choice"; else res lists.cron fail "rc=$c1"; fi ;;
			"") if [ $nocrond = 1 ]; then res lists.cron skip "crontab without crond: no weekly line (cron says that cron is not available)"; else res lists.cron fail "rc=$c1, no line"; fi ;;
			*) res lists.cron fail "rc=$c1, line without the choice" ;;
		esac
	else
		res lists.cron skip "no crontab"
	fi

	if [ -n "$tz_before" ]; then echo "$tz_before" > /etc/timezone; else rm -f /etc/timezone; fi
	rm -f /etc/channel-lists-update.conf
	unset SATUPD_SETTINGS SATUPD_TUNERS
}

# The Neutrino client's choice of countries and satellites: put together with the image's BusyBox awk/sed,
# byte for byte as ref/n-* (made by prepare.sh on the computer), and the keys it reads in the image's own neutrino.
neutrino_lists() {
	[ -d "$T/ref/n-lists" ] || { res neutrino.countries skip "this commit has no -c nl,de"; return; }
	bin=""
	for b in /usr/bin/neutrino /bin/neutrino /usr/local/bin/neutrino; do [ -f "$b" ] && { bin=$b; break; }; done
	miss=""
	for k in terrestrialName cableName scan.conf frontend.conf _position_; do grep -q "$k" "$bin" 2>/dev/null || miss="$miss $k"; done
	if [ -z "$miss" ]; then res neutrino.keys ok "terrestrialName, cableName, scan.conf, frontend.conf and _position_ are in $bin"; else res neutrino.keys fail "not in ${bin:-neutrino}:$miss"; fi

	CF=$C/channel-lists-update-neutrino.conf
	rm -f "$CF"
	mkdir -p "$C/zapit"
	for f in scan.conf zapit/frontend.conf; do [ -f "$C/$f" ] && cp "$C/$f" "$W/$(basename "$f").before"; done
	cp "$FX/neutrino-frontend.conf" "$C/zapit/frontend.conf"
	run sh "$NS" -s "$NL" -R none -o terrestrial -c nl,de
	if [ $rc -eq 0 ] && same "$C/terrestrial.xml" "$T/ref/n-lists/terrestrial.xml"; then
		run sh "$NS" -s "$NL" -R none -o terrestrial
		if [ $rc -eq 0 ] && says "up to date"; then res neutrino.countries ok "-c nl,de: one terrestrial.xml as the reference, second run unchanged"; else res neutrino.countries fail "second run: rc=$rc"; fi
	else
		res neutrino.countries fail "rc=$rc or not as the reference"
	fi
	if [ -f "$NL/cables/nl.xml" ]; then
		run sh "$NS" -s "$NL" -R none -o cables -C nl,de
		if [ $rc -eq 0 ] && same "$C/cables.xml" "$T/ref/n-lists/cables.xml"; then res neutrino.cable_countries ok "-C nl,de: as the reference"; else res neutrino.cable_countries fail "rc=$rc or not as the reference"; fi
	else
		res neutrino.cable_countries skip "the mirror has no cables/<country>.xml"
	fi
	run sh "$NS" -s "$NL" -R none -o satellites -P auto
	ok=1
	[ $rc -eq 0 ] && same "$C/satellites.xml" "$T/ref/n-lists/satellites.xml" || ok=0
	run sh "$NS" -s "$NL" -R none -o satellites -P 5W-20E
	[ $rc -eq 0 ] && same "$C/satellites.xml" "$T/ref/n-range/satellites.xml" || ok=0
	if [ $ok = 1 ]; then res neutrino.positions ok "-P auto (frontend.conf) and -P 5W-20E: as the reference"; else res neutrino.positions fail "rc=$rc or not as the reference"; fi

	ok=1
	rm -f "$CF"
	printf 'terrestrialName=Leipzig (DVB-T2)\ncableName=Ziggo Groningen\n' > "$C/scan.conf"
	run sh "$NS" -n -s "$NL" -R none -o terrestrial -c auto
	[ $rc -eq 0 ] && says "auto: country de, from" || ok=0
	printf 'terrestrialName=DVB-T/T2-Auto\ncableName=Ziggo Groningen\n' > "$C/scan.conf"
	run sh "$NS" -s "$NL" -R none -o terrestrial -c auto
	[ $rc -eq 0 ] && says "auto: country nl, from" && grep -qx "COUNTRY=nl" "$CF" || ok=0
	if [ $ok = 1 ]; then res neutrino.auto ok "-c auto: de from the image's region, nl from its cable provider, saved"; else res neutrino.auto fail "rc=$rc, see the log"; fi
	rm -f "$CF" "$C/scan.conf"
	run sh "$NS" -n -s "$NL" -R none -o terrestrial -c auto
	if [ $rc -eq 0 ]; then res neutrino.auto_zone info "$(grep '^auto:' "$W/out" | sed -n 1p)"; else res neutrino.auto_zone fail "rc=$rc"; fi

	run sh "$NS" original -R none
	rm -f "$CF" "$C/zapit/frontend.conf"
	for f in scan.conf zapit/frontend.conf; do [ -f "$W/$(basename "$f").before" ] && cp "$W/$(basename "$f").before" "$C/$f"; done
	ok=1
	for f in satellites cables terrestrial; do [ "$(md5 "$C/$f.xml")" = "$(cat "$W/norig.$f")" ] || ok=0; done
	[ $ok = 1 ] || res neutrino.lists_original fail "original did not put the image's lists back"
}

# sums_said: the output of the last run tells the truth about the checksums on this image: checked with sha256sum,
# openssl or Lua, or none of the three is there and the client says so.
sums_said() {
	if have sha256sum || have openssl || have lua; then
		says "checksum matches SHA256SUMS"
	else
		says "no sha256sum, openssl or lua on this image, SHA256SUMS not checked"
	fi
}

# The Neutrino client (clients/neutrino) with the image's sh, BusyBox, downloader and sha256sum/openssl. No zapit
# runs in the container: -R none.
neutrino_default_source() {
	run sh "$NS" -n -R none -o satellites
	if [ $rc -eq 0 ]; then
		res neutrino.default_source ok "default source over TLS: downloaded and checked"
	else
		res neutrino.default_source fail "rc=$rc"
	fi
}

group_neutrino() {
	NS=$T/art/neutrino/channel-lists-update-neutrino.sh
	NL=$T/feed/formats/neutrino
	NO=$T/feed-older/formats/neutrino
	C=/var/tuxbox/config
	[ -r "$NS" ] || { res neutrino.present fail "no $NS"; return; }
	[ -d "$NL" ] || { res neutrino.feed skip "no formats/neutrino in the mirror"; return; }
	mkdir -p "$C"
	for f in satellites cables terrestrial; do md5 "$C/$f.xml" > "$W/norig.$f"; done
	crontab -l > "$W/ncrontab.before" 2>/dev/null

	run sh "$NS" status
	if [ $rc -eq 0 ] && says "satellites.xml"; then res neutrino.status ok "status with the image's sh"; else res neutrino.status fail "rc=$rc"; fi
	if have sha256sum || have openssl; then
		res neutrino.sums info "checksums with $(have sha256sum && echo sha256sum || echo openssl)"
	fi

	run sh "$NS" -n -s "$NL" -R none -o all -c nl
	if [ $rc -eq 0 ] && [ "$(md5 $C/satellites.xml)" = "$(cat "$W/norig.satellites")" ]; then
		res neutrino.dryrun ok "-n: checked, nothing changed"
	else
		res neutrino.dryrun fail "rc=$rc or a file changed"
	fi

	run sh "$NS" -s "$NL" -R none -o all -c nl
	ok=1
	[ $rc -eq 0 ] && same "$C/satellites.xml" "$NL/satellites.xml" && same "$C/cables.xml" "$NL/cables.xml" && same "$C/terrestrial.xml" "$NL/terrestrial/nl.xml" || ok=0
	sums_said || ok=0
	run sh "$NS" -s "$NL" -R none -o all
	[ $rc -eq 0 ] && says "up to date" || ok=0
	if [ $ok = 1 ]; then
		res neutrino.install ok "satellites, cables and terrestrial (nl) installed in $C, second run unchanged$(have sha256sum || have openssl || have lua || echo '; no sha256sum, openssl or lua: the client says so and checks the content only')"
	else
		res neutrino.install fail "see the log"
	fi

	ok=1
	run sh "$NS" -s "$NO" -R none -o satellites
	[ $rc -eq 0 ] && same "$C/satellites.xml" "$NO/satellites.xml" || ok=0
	run sh "$NS" previous -R none
	[ $rc -eq 0 ] && same "$C/satellites.xml" "$NL/satellites.xml" || ok=0
	run sh "$NS" original -R none
	[ $rc -eq 0 ] || ok=0
	for f in satellites cables terrestrial; do [ "$(md5 "$C/$f.xml")" = "$(cat "$W/norig.$f")" ] || ok=0; done
	if [ $ok = 1 ]; then res neutrino.previous ok "previous: the version of before back; original: the image's lists (md5)"; else res neutrino.previous fail "see the log"; fi

	neutrino_lists

	if [ -n "$FEED_URL" ]; then
		run sh "$NS" -n -R none -u "$FEED_URL/formats/neutrino"
		if [ $rc -ne 0 ]; then run sh "$NS" -n -k -R none -u "$FEED_URL/formats/neutrino"; fi
		if [ $rc -eq 0 ]; then res neutrino.http ok "-u http://: downloaded with the image's $(have curl && echo curl || echo wget)"; else res neutrino.http fail "rc=$rc"; fi
	fi

	[ -n "${OFFLINE:-}" ] || neutrino_default_source

	if have crontab; then
		run sh "$NS" cron
		c1=$rc
		nocrond=0; says "cron is not available on this image" && nocrond=1
		n=$(crontab -l 2>/dev/null | grep -c 'channel-lists-update-neutrino.sh')
		run sh "$NS" uncron
		n2=$(crontab -l 2>/dev/null | grep -c 'channel-lists-update-neutrino.sh')
		if [ $c1 -eq 0 ] && [ "$n" = 1 ] && [ $rc -eq 0 ] && [ "$n2" = 0 ]; then res neutrino.cron ok "cron adds the weekly line, uncron removes it (crond itself does not run here)"
		elif [ $nocrond = 1 ] && [ $c1 -ne 0 ] && [ "$n" = 0 ] && [ "$n2" = 0 ]; then res neutrino.cron ok "crontab without crond: cron says that cron is not available and changes nothing"
		else res neutrino.cron fail "rc=$c1, lines $n then $n2"; fi
	else
		res neutrino.cron skip "no crontab"
	fi
}

opkg_install() {
	# $1 = ipk; the image's opkg, offline (no feed): the dependencies must already be installed
	run opkg install "$1"
	if [ $rc -eq 0 ]; then
		res "$2.install" ok "opkg install offline, dependencies already in the image"
		return 0
	fi
	# opkg 0.10 (libsolv): "nothing provides X needed by ..."; older opkg: "cannot satisfy the following dependencies"
	missing=$( { sed -n 's/.*nothing provides \([^ ]*\) needed by.*/\1/p' "$W/out"; sed -n 's/^[[:space:]]*\* \([^ ]*\).*/\1/p' "$W/out"; } | sort -u | tr '\n' ' ')
	run opkg install --force-depends "$1"
	if [ $rc -eq 0 ]; then
		res "$2.install" fail "opkg needs --force-depends, missing: ${missing:-see the log}"
		return 0
	fi
	res "$2.install" fail "opkg install failed: rc=$rc"
	return 1
}

group_lite() {
	P=/usr/lib/enigma2/python/Plugins/Extensions/ChannelListsUpdateLite
	PY=python
	have python || PY=python3
	opkg_install "$(ls "$T"/art/*-lite_*.ipk)" lite || return
	run "$PY" "$T/in_image/lite_checks.py" "$P" "$T" "$KIND"
	grep '^@@ ' "$W/out" >/dev/null || res lite.check fail "lite_checks.py printed no results (rc=$rc)"
	crontab -l 2>/dev/null > "$W/crontab.mid"
	run opkg remove enigma2-plugin-extensions-channellistsupdate-lite
	if [ $rc -eq 0 ] && [ ! -d "$P" ] && ! crontab -l 2>/dev/null | grep -q ChannelListsUpdateLite; then
		res lite.remove ok "opkg remove: folder and weekly job gone"
	else
		res lite.remove fail "rc=$rc"
	fi
}

group_cli() {
	have python3 || { res cli.python skip "no python3"; return; }
	opkg_install "$(ls "$T"/art/enigma2-plugin-extensions-channellistsupdate_*.ipk)" cli || return
	mkdir -p /etc/enigma2
	cp "$FX/plugin.conf" /etc/enigma2/channellistsupdate.conf
	cat "$FX/settings" >> /etc/enigma2/settings
	run /usr/bin/channel-lists-update --self-test --json
	if grep -q '"format"' "$W/out" || grep -q '"results"' "$W/out"; then
		fails=$(grep -o '^  "[^"]*": "FAIL"' "$W/out" | cut -d'"' -f2 | tr '\n' ' ')
		res cli.selftest_json ok "--self-test --json as installed by opkg, JSON written; FAIL: ${fails:-none} (no network, no token)"
	else
		res cli.selftest_json fail "rc=$rc, no JSON"
	fi
	run python3 "$T/in_image/cli_checks.py" "$T/feed" "$FX/nim-multi"
	grep '^@@ ' "$W/out" >/dev/null || res cli.harness fail "cli_checks.py printed no results (rc=$rc)"
	cli_upgrade
}

# The upgrade from the opkg feed the package installs: its feed line pointed at the newer version in feed/opkg/ (what a
# release publishes), the other feeds of the image switched off, then the image's opkg update and upgrade.
cli_upgrade() {
	[ -n "$FEED_URL" ] || { res cli.opkg_upgrade skip "no FEED_URL"; return; }
	conf=/etc/opkg/channellistsupdate-feed.conf
	[ -f "$conf" ] || { res cli.opkg_upgrade fail "the package installed no $conf"; return; }
	pkg=enigma2-plugin-extensions-channellistsupdate
	before=$(opkg list-installed 2>/dev/null | sed -n "s/^$pkg - //p")
	newer=$(sed -n 's/^Version: //p' "$T/feed/opkg/Packages" | sed -n 1p)
	for f in /etc/opkg/*.conf; do
		[ "$f" = "$conf" ] || sed -i 's/^src/#src/' "$f"
	done
	sed -i "s#^src/gz channellistsupdate-feed .*#src/gz channellistsupdate-feed $FEED_URL/opkg#" "$conf"
	run opkg update
	u=$rc
	run opkg upgrade "$pkg"
	after=$(opkg list-installed 2>/dev/null | sed -n "s/^$pkg - //p")
	if [ $u -eq 0 ] && [ "$after" = "$newer" ] && [ "$before" != "$after" ] && [ -x /usr/bin/channel-lists-update ]; then
		res cli.opkg_upgrade ok "opkg update/upgrade from the package's own feed (pointed at a local copy): $before -> $after"
	else
		res cli.opkg_upgrade fail "update rc=$u, version $before -> $after (want $newer)"
	fi
}

# The language packs of the plugin with the image's opkg and Python: i18n.py and languagepack.py as
# opkg installed them, so the same code as behind the question on the TV. lp CODE: Python in the plugin's folder.
lp() {
	run python3 -c "import sys
sys.path.insert(0, '$P')
import i18n, languagepack
i18n.set_language('fr_FR')
$1"
}
lp_core() { lp "assert i18n.missing_pack() == 'fr' and i18n._('Close') == 'Fermer' and i18n._('Automatic update') == 'Automatic update'"; }
lp_full() { lp "assert i18n.missing_pack() is None and i18n._('Close') == 'Fermer' and i18n._('Automatic update') != 'Automatic update'"; }
lp_install() { lp "sys.exit(0 if languagepack.install('fr', print) else 1)"; }
lp_feed() { sed -i "s#^src/gz channellistsupdate-feed .*#src/gz channellistsupdate-feed $1#" /etc/opkg/channellistsupdate-feed.conf; }
lp_check() {  # ID CONDITION-RC NOTE
	if [ "$2" -eq 0 ]; then res "$1" ok "$3"; else res "$1" fail "$3"; fi
}
version_of() { opkg list-installed 2>/dev/null | sed -n "s/^$1 - //p"; }

group_langpack() {
	have python3 || { res langpack.python skip "no python3"; return; }
	[ -d "$T/feed/opkg-packs" ] || { res langpack.packs skip "this version of the plugin has no language packs"; return; }
	[ -n "$FEED_URL" ] || { res langpack.packs skip "no FEED_URL"; return; }
	P=/usr/lib/enigma2/python/Plugins/Extensions/ChannelListsUpdate
	M=$P/locale/fr/LC_MESSAGES
	pkg=enigma2-plugin-extensions-channellistsupdate
	fr=channellistsupdate-locale-fr
	main=$(ls "$T/art/${pkg}"_*.ipk)
	export PYTHONDONTWRITEBYTECODE=1
	opkg_install "$main" langpack.plugin || return
	for f in /etc/opkg/*.conf; do
		[ "$f" = /etc/opkg/channellistsupdate-feed.conf ] || sed -i 's/^src/#src/' "$f"
	done
	lp_core
	lp_check langpack.core $rc "only the plugin: core translation (French), the rest English"
	lp_feed http://127.0.0.1:9/none
	lp_install
	[ $rc -ne 0 ] && [ ! -f "$M/ChannelListsUpdate.mo" ] && [ -z "$(version_of $fr)" ] && lp_core
	lp_check langpack.offline $rc "no internet: the installation reports a failure, core translation and English as before"
	lp_feed "$FEED_URL/opkg-packs"
	lp_install
	[ $rc -eq 0 ] && lp_full && [ -n "$(version_of $fr)" ] && [ "$(version_of $fr)" = "$(version_of $pkg)" ]
	lp_check langpack.install $? "pack from the feed through languagepack.py: whole plugin in French ($(version_of $fr))"
	before=$(version_of $pkg)
	lp_feed "$FEED_URL/opkg"
	run opkg update
	run opkg upgrade
	newer=$(sed -n 's/^Version: //p' "$T/feed/opkg/Packages" | sed -n 1p)
	[ "$(version_of $pkg)" = "$newer" ] && [ "$(version_of $fr)" = "$newer" ] && lp_full && [ $rc -eq 0 ]
	lp_check langpack.upgrade $? "opkg update/upgrade: plugin and pack $before -> $(version_of $pkg) / $(version_of $fr), still French"
	run opkg remove $fr
	[ $rc -eq 0 ] && [ ! -f "$M/ChannelListsUpdate.mo" ] && [ -f "$M/ChannelListsUpdateCore.mo" ] && lp_core && [ $rc -eq 0 ]
	lp_check langpack.remove $? "pack removed: core translation and English again"
	lp_feed http://127.0.0.1:9/none
	run opkg install "$(ls "$T/feed/opkg/$fr"_*.ipk)"
	[ $rc -eq 0 ] && lp_full && [ $rc -eq 0 ]
	lp_check langpack.local_file $? "pack from a file, without a feed"
	# as an image's plugin browser removes the plugin (it does not show the pack); then installed again: opkg still lists
	# the pack, without its file
	run opkg remove $pkg
	[ $rc -eq 0 ] && [ ! -d "$P" ] && [ -z "$(version_of $pkg)" ]
	lp_check langpack.remove_plugin $? "opkg remove of the plugin alone while a pack is installed: allowed, folder gone with the texts of the pack"
	run opkg install "$main"
	lp_feed "$FEED_URL/opkg-packs"
	lp_install
	[ $rc -eq 0 ] && lp_full && [ $rc -eq 0 ]
	lp_check langpack.reinstall $? "plugin installed again: the pack installs again"
	run opkg remove $fr $pkg
	[ $rc -eq 0 ] && [ ! -d "$P" ] && [ -z "$(version_of $fr)$(version_of $pkg)" ]
	lp_check langpack.remove_both $? "opkg remove of pack and plugin in one command: folder gone"
}

group_tls() {
	U=https://github.com/
	if have curl; then
		run curl -sS -o /dev/null -w '%{http_code}' "$U"
		if [ $rc -eq 0 ]; then res tls.curl ok "curl: certificate of github.com checked"; else res tls.curl fail "rc=$rc"; fi
	else
		res tls.curl skip "no curl"
	fi
	if wget --version 2>&1 | grep -q 'GNU Wget'; then
		run wget -q -O /dev/null "$U"
		if [ $rc -eq 0 ]; then res tls.wget ok "GNU wget: certificate checked"; else res tls.wget fail "rc=$rc"; fi
	else
		run wget -q -O /dev/null "$U"
		if [ $rc -eq 0 ]; then res tls.wget info "BusyBox wget: https works but without a certificate check"; else res tls.wget info "BusyBox wget: no https (rc=$rc)"; fi
	fi
	if have openssl; then
		echo | openssl s_client -connect github.com:443 -servername github.com -verify_return_error > "$W/out" 2>&1
		rc=$?
		sed -n '/Verify return code/p' "$W/out"
		if [ $rc -eq 0 ] && grep -q 'Verify return code: 0' "$W/out"; then res tls.openssl ok "openssl s_client: chain verified"; else res tls.openssl fail "rc=$rc $(sed -n 's/.*Verify return code: //p' "$W/out" | sed -n 1p)"; fi
	fi
	for p in python3 python; do
		have $p || continue
		run $p -c 'import ssl,sys
try:
    from urllib.request import urlopen
except ImportError:
    from urllib2 import urlopen
ctx = ssl.create_default_context()
r = urlopen("https://github.com/", context=ctx, timeout=30)
print(r.getcode(), ssl.OPENSSL_VERSION)'
		if [ $rc -eq 0 ]; then res tls.$p ok "$(sed -n '$p' "$W/out")"; else res tls.$p fail "$(grep -o '[A-Za-z]*Error[^)]*' "$W/out" | sed -n '$p')"; fi
		break
	done
}

# What needs the internet, in a container of its own: the others have no network (OFFLINE=1).
group_online() {
	group_tls
	if [ "$KIND" = neutrino ]; then
		NS=$T/art/neutrino/channel-lists-update-neutrino.sh
		C=/var/tuxbox/config
		mkdir -p "$C"
		neutrino_default_source
	else
		script_default_source
	fi
}

case ${1:-} in
	online) group_online ;;
	env) group_env ;;
	script) group_script ;;
	lite) group_lite ;;
	cli) group_cli ;;
	langpack) group_langpack ;;
	lists) group_lists ;;
	neutrino) group_neutrino ;;
	shells) group_shells ;;
	*) echo "usage: inside.sh env|script|lists|lite|cli|langpack|neutrino|shells|online" >&2; exit 2 ;;
esac
exit 0
