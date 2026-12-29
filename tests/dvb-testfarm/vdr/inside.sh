#!/bin/sh
# inside.sh: channel-lists-update-vdr.sh next to a running VDR, with every shell and downloader. farm_servers.py starts it in the
#   image of the Dockerfile next to it.
#   In /t: art/ (channel-lists-update-vdr.sh and lists-common.sh), feed/ (formats/vdr, services and SHA256SUMS of the results
#   branch), config/ (a small configuration of VDR).
#   The feed is served by BusyBox httpd on 127.0.0.1:8080 in the container; VDR is a background process, stopped and
#   started by a small systemctl for the unit vdr (the container has no systemd). No tuner: SAT>IP is off.
#   One line "@@ <id> <ok|fail|skip|info> <note>" per check.
T=${T:-/t}
S=$T/art/channel-lists-update-vdr.sh
C=/var/lib/vdr
W=/tmp/vdr-checks
URL=http://127.0.0.1:8080
mkdir -p "$W" "$C" /srv/vdr/video /var/cache/vdr
res() { echo "@@ $1 $2 $3"; }
run() {
	echo "\$ $*"
	"$@" > "$W/out" 2>&1
	rc=$?
	cat "$W/out"
	echo "(rc=$rc)"
}
says() { grep -qi -- "$1" "$W/out"; }

cp -R "$T/config/." "$C/"
grep -v '^satip\.OperatingMode\|^UpdateChannels' "$C/setup.conf" > "$W/setup" || true
printf 'satip.OperatingMode = 0\nUpdateChannels = 0\n' >> "$W/setup"
cat "$W/setup" > "$C/setup.conf"
printf '0.0.0.0/0\n' > "$C/svdrphosts.conf"
busybox syslogd -O "$W/syslog"

# the service manager of a VDR host: vdr as a background process
cat > /usr/local/bin/systemctl <<'SC'
#!/bin/sh
start() {
	setsid /usr/bin/vdr -u root -c /var/lib/vdr -v /srv/vdr/video -E /var/cache/vdr/epg.data --cachedir=/var/cache/vdr \
		--resdir=/usr/share/vdr -L /usr/lib/vdr/plugins --no-kbd -l 3 -P 'satip -d 1 -s 127.0.0.1|DVBS2-1|disabled' \
		> /tmp/vdr-checks/vdr.out 2>&1 < /dev/null &
	i=0
	while [ $i -lt 60 ]; do
		svdrpsend -p 6419 STAT disk 2>/dev/null | grep -q '^250' && return 0
		sleep 1; i=$((i + 1))
	done
	return 1
}
case $1 in
	cat) [ "$2" = vdr ] || [ "$2" = vdr.service ] ;;
	is-active) shift; q=0; [ "$1" = --quiet ] && q=1; if pidof vdr > /dev/null; then [ $q = 1 ] || echo active; else [ $q = 1 ] || echo inactive; exit 3; fi ;;
	stop) pkill -TERM -x vdr; i=0; while pidof vdr > /dev/null && [ $i -lt 30 ]; do sleep 1; i=$((i + 1)); done; ! pidof vdr > /dev/null ;;
	start) start ;;
	restart) "$0" stop && "$0" start ;;
	*) echo "systemctl stand-in: $*" >&2; exit 1 ;;
esac
SC
chmod 755 /usr/local/bin/systemctl
busybox httpd -p 127.0.0.1:8080 -h "$T/feed"

# lstc: the channel lines VDR has now (SVDRP LSTC, without the "250-" and the channel numbers)
lstc() { svdrpsend -p 6419 LSTC 2>/dev/null | sed -n 's/^250[- ][0-9]* //p' | tr -d '\r'; }
lines() { grep -v '^:' "$1" | grep -c .; }
loaded() {  # loaded FILE: VDR runs, has channels, and every line LSTC gives is a line of FILE as written (VDR drops
	# a line whose channel ID it has already, so it may show fewer)
	pidof vdr > /dev/null || return 1
	lstc > "$W/lstc"
	grep -v '^:' "$1" | grep . > "$W/want"
	echo "VDR has $(grep -c . "$W/lstc") channels (SVDRP LSTC), the files $(grep -c . "$W/want") lines"
	[ -s "$W/lstc" ] && ! grep -vxF -f "$W/want" "$W/lstc" > /dev/null
}
no_error() { ! grep -qi 'error in .*channels.conf\|channels.conf.*error' "$W/syslog" "$W/vdr.out" 2>/dev/null; }

systemctl start || { res vdr.start fail "VDR does not answer on SVDRP"; exit 0; }
res vdr.version info "$(vdr -V 2>/dev/null | sed -n 1p) / $(sh -c 'readlink -f /bin/sh')"
res vdr.tools info "$(wget --version 2>/dev/null | sed -n 1p | cut -d' ' -f1-3); $(curl --version 2>/dev/null | sed -n 1p | cut -d' ' -f1-2); $(busybox 2>&1 | sed -n 1p | cut -d' ' -f1-2)"

# one case per shell/downloader: install a transponder file and a services group over http, VDR stopped and started,
# then LSTC must give the lines of the file; the second run says unchanged and leaves VDR running; restore.
# shellcheck disable=SC2086  # $envs and $X are split on purpose
case_run() {  # case_run ID NOTE ENV... -- SHELL... : install, unchanged, restore ($X: options of the script)
	id=$1; note=$2; shift 2
	envs=""
	while [ "$1" != -- ]; do envs="$envs $1"; shift; done
	shift
	cp "$T/config/channels.conf" "$W/orig.conf"
	ok=1
	run env $envs "$@" "$S" $X -u "$URL" -c "$C/channels.conf" install "dvb-c/be-Telenet.conf" "services/satellites/19.2e/"
	[ $rc -eq 0 ] || ok=0
	cat "$T/feed/formats/vdr/dvb-c/be-Telenet.conf" "$T/feed/services/satellites/19.2e/channels.conf" > "$W/expect"
	loaded "$W/expect" || { ok=0; echo "LSTC has lines that are not in the files:"; grep -vxF -f "$W/want" "$W/lstc" | head -5; }
	run env $envs "$@" "$S" $X -u "$URL" -c "$C/channels.conf" install "dvb-c/be-Telenet.conf" "services/satellites/19.2e/"
	{ [ $rc -eq 0 ] && says unchanged && pidof vdr > /dev/null; } || ok=0
	run env $envs "$@" "$S" -c "$C/channels.conf" restore
	{ [ $rc -eq 0 ] && loaded "$W/orig.conf"; } || ok=0
	no_error || ok=0
	if [ $ok = 1 ]; then res "vdr.$id" ok "$note: installed over http (VDR stopped and started, LSTC = the files), unchanged, restore"; else res "vdr.$id" fail "$note: see the log"; fi
}

X=""
mkdir -p "$W/bbwget"
ln -sf /usr/bin/busybox "$W/bbwget/wget"
case_run gnuwget "GNU wget $(wget --version | sed -n 1p | cut -d' ' -f3), dash as sh" SATUPD_DOWNLOADER=wget -- dash
case_run curl "curl $(curl --version | sed -n 1p | cut -d' ' -f2)" SATUPD_DOWNLOADER=curl -- dash
# BusyBox wget (-k): refused without -k first
run env SATUPD_DOWNLOADER=wget PATH="$W/bbwget:$PATH" dash "$S" -u "$URL" -c "$C/channels.conf" -n install dvb-c/be-Telenet.conf
if [ $rc -ne 0 ] && says certificate; then
	X=-k; case_run bbwget "BusyBox wget with -k (refused without it)" SATUPD_DOWNLOADER=wget PATH="$W/bbwget:$PATH" -- dash; X=
else
	res vdr.bbwget fail "BusyBox wget without -k was not refused (rc=$rc)"
fi
case_run bbsh "BusyBox sh as the shell, the default downloader" -- busybox sh
case_run dash "dash (Debian's sh), the default downloader" -- dash

# --country: every file of a country, each channel ID once, so VDR has exactly the lines of the file
cp "$T/config/channels.conf" "$C/channels.conf"
run dash "$S" -u "$URL" -c "$C/channels.conf" install --country nl
ok=1
[ $rc -eq 0 ] || ok=0
loaded "$C/channels.conf" || ok=0
[ "$(grep -c . "$W/lstc")" = "$(lines "$C/channels.conf")" ] || ok=0
n=$(lines "$C/channels.conf")
run busybox sh "$S" -u "$URL" -c "$C/channels.conf" install --country=nl
{ [ $rc -eq 0 ] && says unchanged && pidof vdr > /dev/null; } || ok=0
no_error || ok=0
if [ $ok = 1 ]; then res vdr.country ok "install --country nl: $n channels, VDR has every one (SVDRP LSTC), unchanged with BusyBox sh"; else res vdr.country fail "see the log"; fi
echo Europe/Amsterdam > /etc/timezone
run dash "$S" -u "$URL" list --country auto
if [ $rc -eq 0 ] && says "auto: country nl"; then res vdr.country_auto ok "--country auto: nl from Europe/Amsterdam and zone.tab"; else res vdr.country_auto fail "rc=$rc"; fi

# every VDR file of the results branch at once: VDR must load them without an error and keep the lines as written
systemctl stop
find "$T/feed/formats/vdr" "$T/feed/services" -name '*.conf' | sort | while read -r f; do grep -v '^:' "$f"; done > "$C/channels.conf"
cp "$C/channels.conf" "$W/all.conf"
: > "$W/syslog"
if systemctl start && loaded "$W/all.conf" && no_error; then
	res vdr.all ok "$(lines "$W/all.conf") channel lines of the results loaded without an error, $(lines "$W/lstc") channels after VDR dropped double IDs"
else
	res vdr.all fail "$(lines "$W/all.conf") channel lines of the results: see the log"
	grep -i 'error' "$W/syslog" | head -n 5
	[ -s "$W/lstc" ] && grep -vxF -f "$W/want" "$W/lstc" | head -n 5
fi

systemctl stop
cp "$T/config/channels.conf" "$C/channels.conf"
res vdr.done info "end"
