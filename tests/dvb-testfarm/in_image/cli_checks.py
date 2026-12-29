"""cli_checks.py MIRROR NIM: the command line of Channel Lists Update as opkg installed it, with the image's own
Python 3, against a local copy of the results branch. Downloads that would go to raw.githubusercontent.com
are served from FEED_URL (an http server next to the image, through the image's urllib) or, without FEED_URL,
straight from MIRROR; /proc/bus/nim_sockets is the fixture NIM. Prints "@@ <id> <ok|fail> <note>" lines."""
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, "/usr/lib/enigma2/python/Plugins/Extensions/ChannelListsUpdate")
import channel_lists_update as c  # noqa: E402

MIRROR, NIM = sys.argv[1], sys.argv[2]
FEED_URL = os.environ.get("FEED_URL", "")
MARKER = "/refs/heads/results/"
c.tuner_deliveries.__defaults__ = (NIM,) + c.tuner_deliveries.__defaults__[1:]
served = []


def transport(method, url, headers, body, timeout, response_headers=None):
	if method == "GET" and MARKER in url:
		rel = url.split(MARKER, 1)[1]
		served.append(rel)
		if FEED_URL:
			return c.urllib_transport(method, FEED_URL + "/" + rel, headers, body, timeout, response_headers)
		p = os.path.join(MIRROR, rel)
		if os.path.isfile(p):
			with open(p, "rb") as f:
				return 200, f.read()
	return 404, b""


transport.gives_headers = True


def res(key, state, note):
	print("@@ cli.%s %s %s" % (key, state, note))
	sys.stdout.flush()


def md5(path):
	try:
		with open(path, "rb") as f:
			return hashlib.md5(f.read()).hexdigest()
	except OSError:
		return None


def cli(*args):
	lines = []
	rc = c.main(list(args), transport=transport, out=lambda *a: lines.append(" ".join(str(x) for x in a)))
	text = "\n".join(lines)
	print("$ channel-lists-update %s\n%s\n(rc=%s)" % (" ".join(args), text, rc))
	return rc, text


def same(name):
	return md5("/etc/enigma2/" + name) == md5(os.path.join(MIRROR, "formats", "enigma2", name))


def check(key, fn):
	try:
		fn()
	except Exception as e:  # one broken check must not hide the others
		res(key, "fail", "%s: %s" % (type(e).__name__, e))


def dry_run():
	rc, text = cli("--update-satellites", "--dry-run")
	if rc == 0 and not os.path.exists("/etc/enigma2/satellites.xml"):
		res("dry_run", "ok", "--update-satellites --dry-run: checked, nothing written")
	else:
		res("dry_run", "fail", "rc=%s" % rc)


def update_sat():
	# --positions all: a weak box (MIPS, less than 512 MB) takes the positions of its tuners by default (lists_weak
	# checks that), and this check compares the whole list with the mirror
	rc, _ = cli("--update-satellites", "--positions", "all")
	rc2, text2 = cli("--update-satellites", "--positions", "all")
	how = "over http from the server of the test" if FEED_URL else "from the mirror"
	if rc == 0 and rc2 == 0 and same("satellites.xml") and os.path.exists(c.SAT_STATE):
		res("update_sat", "ok", "--update-satellites %s: installed with state.json; second run rc 0" % how)
	else:
		res("update_sat", "fail", "rc=%s/%s" % (rc, rc2))


def update_net():
	rc, _ = cli("--update-cables", "--update-terrestrial", "--countries", "all")
	if rc == 0 and same("cables.xml") and same("terrestrial.xml"):
		res("update_net", "ok", "--update-cables --update-terrestrial --countries all with the multi-standard tuner fixture")
	else:
		res("update_net", "fail", "rc=%s" % rc)


def restore():
	rcs = [cli("--restore-satellites", "image")[0], cli("--restore-cables", "image")[0], cli("--restore-terrestrial", "image")[0]]
	left = [n for n in ("satellites.xml", "cables.xml", "terrestrial.xml") if os.path.exists("/etc/enigma2/" + n)]
	if rcs == [0, 0, 0] and not left:
		res("restore", "ok", "--restore-satellites/-cables/-terrestrial image: the image's lists again")
	else:
		res("restore", "fail", "rc=%s, left %s" % (rcs, left))


def created_only():
	"""A list whose only difference is its "File created on" line is unchanged (as the plugin's update screen)."""
	global MIRROR, FEED_URL
	rc0, _ = cli("--update-satellites")
	before = md5("/etc/enigma2/satellites.xml")
	saved = MIRROR, FEED_URL
	MIRROR, FEED_URL = os.path.join(os.path.dirname(saved[0]), "feed-created"), ""
	try:
		rc, text = cli("--update-satellites")
	finally:
		MIRROR, FEED_URL = saved
	if rc0 == 0 and rc == 0 and "unchanged" in text.lower() and md5("/etc/enigma2/satellites.xml") == before:
		res("created_only", "ok", "--update-satellites with only a new File created on line: unchanged, the file kept")
	else:
		res("created_only", "fail", "rc=%s/%s" % (rc0, rc))


def report():
	rc, text = cli("--report")
	path = "/tmp/channellistsupdate/report.txt"
	body = open(path).read() if os.path.exists(path) else ""
	if rc in (0, 1) and body and not re.search(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", body):
		res("report", "ok", "--report: %s written (%d bytes), no IP address in it" % (path, len(body)))
	else:
		res("report", "fail", "rc=%s, %d bytes" % (rc, len(body)))


# the upload of the cron job (--tool cron) as a dry run: the box's channel list (a lamedb5 of dvb-tuning's tests) read and
# turned into the upload with the image's Python; nothing is sent (no token)
LAMEDB = os.path.join(os.path.dirname(NIM), "lamedb5")


def upload_cron():
	if not os.path.exists(LAMEDB):
		res("upload_cron", "skip", "no lamedb5 fixture")
		return
	rc, text = cli("--dry-run", "--tool", "cron", "--file", LAMEDB)
	m = re.search(r"would upload (\d+) bytes from \S+ \((\d+) transponders", text)
	if rc == 0 and m and int(m.group(2)) > 0:
		res("upload_cron", "ok", "--dry-run --tool cron: the upload of %s transponders (%s bytes) prepared, nothing sent" % (m.group(2), m.group(1)))
	else:
		res("upload_cron", "fail", "rc=%s" % rc)


def upload_nosat():
	"""A box whose tuners have no satellite set (saved by the plugin in state.json) sends no channel list."""
	if not os.path.exists(LAMEDB):
		res("upload_nosat", "skip", "no lamedb5 fixture")
		return
	saved = open(c.SAT_STATE, "rb").read() if os.path.exists(c.SAT_STATE) else None
	try:
		os.makedirs(os.path.dirname(c.SAT_STATE), exist_ok=True)
		state = json.loads(saved.decode()) if saved else {}
		state["tuners"] = {"positions": [], "time": 0}
		with open(c.SAT_STATE, "w") as f:
			json.dump(state, f)
		rc, text = cli("--dry-run", "--tool", "cron", "--file", LAMEDB)
	finally:
		if saved is None:
			os.remove(c.SAT_STATE)
		else:
			with open(c.SAT_STATE, "wb") as f:
				f.write(saved)
	if rc == 1 and "no tuner of this box has a satellite set" in text and "would upload" not in text:
		res("upload_nosat", "ok", "tuners without satellites: the channel list is refused (nothing would be uploaded)")
	else:
		res("upload_nosat", "fail", "rc=%s" % rc)


# lists per country and position: the counts of the parts in index.json are the expected result
def index_parts():
	with open(os.path.join(MIRROR, "formats", "enigma2", "index.json"), encoding="utf-8") as f:
		return json.load(f)["parts"]


def networks(kind, codes):
	return sum(p["networks"] for p in index_parts() if p["kind"] == kind and p["code"] in codes)


def count(name, tag):
	try:
		with open("/etc/enigma2/" + name, encoding="utf-8") as f:
			return f.read().count("<%s " % tag)
	except OSError:
		return -1


def has_index():
	return os.path.exists(os.path.join(MIRROR, "formats", "enigma2", "index.json"))


def lists_countries():
	rc, _ = cli("--update-cables", "--update-terrestrial", "--countries", "nl")
	want_c, want_t = networks("cables", ("_common-short", "nl")), networks("terrestrial", ("_common", "nl"))
	got_c, got_t = count("cables.xml", "cable"), count("terrestrial.xml", "terrestrial")
	if rc == 0 and want_c and got_c == want_c and got_t == want_t:
		res("lists_countries", "ok", "--countries nl: cables.xml %d and terrestrial.xml %d entries, as the parts in index.json" % (got_c, got_t))
	else:
		res("lists_countries", "fail", "rc=%s, cables %s/%s, terrestrial %s/%s" % (rc, got_c, want_c, got_t, want_t))


def lists_search():
	rc, _ = cli("--update-cables", "--cable-countries", "de", "--search-lists", "extended")
	want, got = networks("cables", ("_common", "de")), count("cables.xml", "cable")
	rc2, _ = cli("--update-cables", "--cable-countries", "de", "--search-lists", "short")
	want2, got2 = networks("cables", ("_common-short", "de")), count("cables.xml", "cable")
	if rc == 0 and rc2 == 0 and got == want and got2 == want2 and want > want2:
		res("lists_search", "ok", "--search-lists extended %d, short %d entries (de), as index.json" % (got, got2))
	else:
		res("lists_search", "fail", "rc=%s/%s, extended %s/%s, short %s/%s" % (rc, rc2, got, want, got2, want2))


def lists_all():
	rc, _ = cli("--update-cables", "--countries", "nl", "--all-lists")
	full = same("cables.xml")
	rc2, _ = cli("--update-cables", "--countries", "nl")
	back = count("cables.xml", "cable") == networks("cables", ("_common-short", "nl"))
	if rc == 0 and full and rc2 == 0 and back:
		res("lists_all", "ok", "--all-lists: the full cables.xml once; the next update the choice (nl) again")
	else:
		res("lists_all", "fail", "rc=%s/%s, full %s, choice again %s" % (rc, rc2, full, back))


def lists_suggest():
	old = None
	if os.path.exists("/etc/timezone"):
		with open("/etc/timezone") as f:
			old = f.read()
	with open("/etc/timezone", "w") as f:
		f.write("Europe/Berlin\n")
	try:
		rc, text = cli("--suggest-lists")
	finally:
		if old is None:
			os.remove("/etc/timezone")
		else:
			with open("/etc/timezone", "w") as f:
				f.write(old)
	if rc == 0 and re.search(r"\bde\b", text):
		res("lists_suggest", "ok", "--suggest-lists: de from the time zone Europe/Berlin")
	else:
		res("lists_suggest", "fail", "rc=%s" % rc)


def lists_back():
	rc, _ = cli("--save-lists", "--countries", "nl")
	saved = "COUNTRIES=nl" in open(c.LISTS_CONF).read()
	rc2, _ = cli("--save-lists", "--countries", "all")
	rc3, _ = cli("--update-cables")
	if rc == 0 and saved and rc2 == 0 and rc3 == 0 and same("cables.xml"):
		res("lists_back", "ok", "--save-lists --countries nl saved; --countries all: the full cables.xml again")
	else:
		res("lists_back", "fail", "rc=%s/%s/%s, saved %s, full %s" % (rc, rc2, rc3, saved, same("cables.xml")))
	try:
		os.remove(c.LISTS_CONF)
	except OSError:
		pass



SETTINGS = "/etc/enigma2/settings"


def with_settings(lines, fn):
	"""fn() with lines appended to /etc/enigma2/settings, which is put back afterwards."""
	old = open(SETTINGS).read() if os.path.exists(SETTINGS) else None
	with open(SETTINGS, "a") as f:
		f.write("".join(line + "\n" for line in lines))
	try:
		return fn()
	finally:
		if old is None:
			os.remove(SETTINGS)
		else:
			with open(SETTINGS, "w") as f:
				f.write(old)


def lists_tuner():
	"""A terrestrial region (OpenATV's key dvbt.terrestrial) and a cable provider (OpenPLi's key cable.scan_provider) of
	Austria set in a tuner: the proposal of both lists is at (set in the tuners), with the border area."""
	rc0, _ = cli("--update-cables", "--update-terrestrial", "--countries", "all")
	rc, text = with_settings(["config.Nims.1.dvbt.terrestrial=Austria: Burgenland, all sites (Europe DVB-T)",
		"config.Nims.2.cable.scan_provider=CNI"], lambda: cli("--suggest-lists"))
	ter = re.search(r"^terrestrial\.xml: .*proposal at\b.*\(border area: [a-z,]+\) \(set in the tuners\)", text, re.M)
	cab = re.search(r"^cables\.xml: .*proposal at\b.*\(set in the tuners\)", text, re.M)
	if rc0 == 0 and rc == 0 and ter and cab:
		res("lists_tuner", "ok", "--suggest-lists: at (and its border area) from a region and a provider set in the tuners")
	else:
		res("lists_tuner", "fail", "rc=%s/%s, terrestrial %s, cables %s" % (rc0, rc, bool(ter), bool(cab)))


def satellites_in(path="/etc/enigma2/satellites.xml"):
	try:
		with open(path, encoding="utf-8") as f:
			return [int(x) for x in re.findall(r'<sat [^>]*position="(-?\d+)"', f.read())]
	except OSError:
		return []


def lists_weak():
	"""A weak box (256 MB): without a choice the satellites of the tuners (the four of the settings fixture)."""
	meminfo = "/tmp/in-image/meminfo-weak"
	with open(meminfo, "w") as f:
		f.write("MemTotal:         262144 kB\n")
	saved = c.box_strength.__defaults__
	c.box_strength.__defaults__ = (saved[0], meminfo)
	try:
		rc, text = cli("--suggest-lists")
		rc2, _ = cli("--update-satellites", "--force")
	finally:
		c.box_strength.__defaults__ = saved
	got = sorted(set(satellites_in()))
	if rc == 0 and "box: weak (satellites by default: auto)" in text and rc2 == 0 and got == [130, 192, 235, 282]:
		res("lists_weak", "ok", "a weak box (256 MB): satellites.xml with the four positions of the tuners, without a choice")
	else:
		res("lists_weak", "fail", "rc=%s/%s, positions %s" % (rc, rc2, got))


def lists_arc():
	"""A positioner with a known site (the tuners file of the plugin): the proposal is the visible arc, the update
	installs the positions in it."""
	path = c.TUNERS_FILE
	old = open(path).read() if os.path.exists(path) else None
	os.makedirs(os.path.dirname(path), exist_ok=True)
	with open(path, "w") as f:
		f.write("rotor\nsite 10.0 50.0\n")
	try:
		with open(c.LISTS_CONF, "w") as f:
			f.write("POSITIONS=auto\n")
		rc, text = cli("--suggest-lists")
		rc2, _ = cli("--update-satellites", "--force")
	finally:
		if old is None:
			os.remove(path)
		else:
			with open(path, "w") as f:
				f.write(old)
		os.remove(c.LISTS_CONF)
	m = re.search(r"^satellites\.xml: .*proposal (\d+\.\dW|\d+\.\dE)-(\d+\.\d[EW]) \(the visible arc\)", text, re.M)
	got = sorted(set(satellites_in()))
	def tenths(t):
		return int(round(float(t[:-1]) * 10)) * (-1 if t.endswith("W") else 1)
	inside = m and got and all(tenths(m.group(1)) <= p <= tenths(m.group(2)) for p in got)
	if rc == 0 and rc2 == 0 and m and inside and len(got) > 4:
		res("lists_arc", "ok", "positioner at 10.0E 50.0N: proposal %s-%s (the visible arc), %d positions installed, all in it" % (m.group(1), m.group(2), len(got)))
	else:
		res("lists_arc", "fail", "rc=%s/%s, arc %s, %d positions" % (rc, rc2, m.groups() if m else None, len(got)))


def atsc():
	"""atsc.xml: only with a tuner for it (made up: no ATSC hardware), a small list of our own."""
	global MIRROR, FEED_URL
	if "atsc" not in c.NETWORK_FILES:
		res("atsc", "skip", "this version of the plugin has no atsc.xml")
		return
	target, image = "/etc/enigma2/atsc.xml", md5("/etc/tuxbox/atsc.xml")
	saved = MIRROR, FEED_URL, c.tuner_deliveries.__defaults__
	MIRROR, FEED_URL = os.path.join(os.path.dirname(NIM), "atsc"), ""
	try:
		asked = len(served)
		rc, _ = cli("--update-atsc")
		none = not os.path.exists(target) and len(served) == asked
		res("atsc_none", "ok" if none else "fail", "--update-atsc without a tuner for it: rc=%s, nothing downloaded or installed" % rc)
		for nim, key in (("nim-atsc", "cli.atsc_atsc"), ("nim-qamb", "cli.atsc_qamb")):
			c.tuner_deliveries.__defaults__ = (os.path.join(os.path.dirname(NIM), nim),) + saved[2][1:]
			rc, _ = cli("--update-atsc")
			good = rc == 0 and same("atsc.xml")
			rc2, text = cli("--update-atsc")
			good = good and rc2 == 0 and "unchanged" in text.lower()
			rc3, _ = cli("--restore-atsc", "image")
			good = good and rc3 == 0 and not os.path.exists(target) and md5("/etc/tuxbox/atsc.xml") == image
			res(key[4:], "ok" if good else "fail", "--update-atsc, unchanged, --restore-atsc image (made-up tuner): rc=%s/%s/%s" % (rc, rc2, rc3))
	finally:
		MIRROR, FEED_URL, c.tuner_deliveries.__defaults__ = saved


for key, fn in (("dry_run", dry_run), ("update_sat", update_sat), ("created_only", created_only), ("update_net", update_net),
		("report", report), ("restore", restore), ("upload_cron", upload_cron), ("upload_nosat", upload_nosat),
		("atsc", atsc)):
	check(key, fn)
if has_index():
	for key, fn in (("lists_countries", lists_countries), ("lists_search", lists_search), ("lists_all", lists_all),
			("lists_suggest", lists_suggest), ("lists_back", lists_back), ("lists_tuner", lists_tuner),
			("lists_weak", lists_weak), ("lists_arc", lists_arc)):
		check(key, fn)
	cli("--restore-cables", "image")
	cli("--restore-terrestrial", "image")
print("served: %s" % ", ".join(sorted(set(served))))
