"""The screenshots of the user guide show the current texts: every text read off a screenshot is a text of the
plugin (a line of a msgid in the .pot, with its placeholders filled in) or an example value listed with it. When a
text of the plugin changes, this test fails until the screenshot is made again and the list below follows it."""
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IMAGES = os.path.join(ROOT, "docs", "users", "images")
POT = os.path.join(ROOT, "clients", "enigma2", "plugin", "ChannelListsUpdate", "locale", "ChannelListsUpdate.pot")

# image -> (texts of the plugin on it, example values and names on it that are not translated texts of the plugin)
SCREENSHOTS = {
	"phone-page.png": ([
		"Mode: changes are applied at once (the QR code screen is open on the TV).", "Update lists",
		"Keeps the satellite list (and the cable or terrestrial list if you have such a tuner) up to date. No account needed.",
		"Automatic update", "Weekly", "Day (weekly)", "Which lists", "Satellites", "Save", "Contribute scans",
		"Every Tuesday around 05:30, in standby:", "the receiver checks the known transponders (about 20 min)",
		"also tries frequencies that providers announce and that are not in the list yet",
		"Public: your GitHub name, the name and country of the receiver, the dish sizes, the transponders received and their signal.",
		"Also public: the number of your GitHub account and the name of the tuner.",
		"Also public: what the providers broadcast about these transponders.",
		"Never: what you watch, recordings, favourites, your IP address.",
		"Not linked to GitHub yet: sign in with GitHub, or paste an access token.", "Receiver name", "Country",
		"Which dish each satellite is on", "Send the channels too", "When and what", "Automatic scan", "Scan type",
		"Satellites to scan", "Test connection", "Test and report a problem", "Self-test and report", "Advanced",
		"Catch up a missed time", "Show what's new after an update", "Report problems", "Add new channels automatically",
		"After an update the receiver searches the new and changed transponders of your satellites in standby and adds the channels it finds. Your own channels and favourites stay as they are.",
		"Send right after the scan", "Also scan behind a positioner", "Update my fork automatically",
		"For developers: only change this if you know what you are doing",
		"This page is not encrypted: use it only on your own network.",
	], ["vusolo4k", "Germany (DE)", "Astra 1 (19.2E)", "Astra 3 (23.5E)", "Hotbird (13.0E)", "GitHub", "Channel Lists Update"]),
	"main-screen.png": ([
		"Update lists", "Contribute scans", "Test and report a problem", "Advanced",
		"Keeps the satellite list (and the cable or terrestrial list if you have such a tuner) up to date. No account needed.",
		"community satellites.xml, 210 satellites (12/20)", "Next automatic update: 12/23 05:12",
		"Last upload: 12/19 14:33, 229 transponders, pull request opened", "Close", "Open",
	"On · weekly",
	], ["Channel Lists Update", "On"]),
	"update-lists.png": ([
		"Update lists", "Automatic update", "Weekly", "Day", "Time", "Which lists", "Satellites", "All satellites",
		"What's new (12/20)", "Restore",
		"In standby the receiver checks for a new list. Then only the box's software restarts; the TV stays off. Choose Not automatically to do everything yourself.",
		"community satellites.xml, 210 satellites (12/20)", "Next automatic update: 12/23 05:12", "Close", "Save",
		"Update now", "Wednesday",
	], ["05:12"]),
	"contribute-scans.png": ([
		"Contribute scans", "linked", "Receiver name", "Country", "Dishes", "When and what", "Send the channels too",
		"Switching off stops scanning and sending; your link stays saved.",
		"Last upload: 12/19 14:33, 229 transponders, pull request opened", "Next scheduled scan: 12/22 05:30", "Close", "Save",
		"Send now", "Test connection",
	], ["GitHub", "vusolo4k", "Netherlands (NL)", "85–90 cm", "Weekly · quick", "On"]),
	"advanced.png": ([
		"Advanced", "Catch up a missed time", "Always", "Show what's new after an update", "Report problems",
		"Add new channels automatically", "Send right after the scan", "Also scan behind a positioner", "Update my fork automatically",
		"When the receiver was busy or switched off at the planned time, the update or scan is caught up later. Choose how long after the time that may still happen.",
		"Off", "Close", "Save",
	], ["UPDATE LISTS", "CONTRIBUTE SCANS", "OTHER", "On"]),
	"advanced-developers.png": ([
		"Advanced", "For developers: only change this if you know what you are doing", "Upstream repository", "Upload mode",
		"pull request from my fork", "Fork owner", "Pull request to branch", "Source (branch:path)",
		"Contributions go as a pull request from your fork.", "Close", "Save",
	], ["kevinrossnl/dvb-tuning", "main", "results:formats/enigma2/satellites.xml"]),
	"phone-setup-qr.png": ([
		"Set up from your phone", "Scan the code with your phone (on the same network as the receiver) or open this address:",
		"Fill in the settings there and press Save. The link works while this screen is open, at most 10 minutes.",
		"The link works for one phone and one save.",
		"Waiting for the phone ... (9:54 left)", "Close",
	], ["http://192.0.2.10/channellistsupdate?key=EXAMPLEKEY"]),
	"consent.png": ([
		"Contribute scans - step 1 of 2", "Every Tuesday around 05:30, in standby:",
		"the receiver checks the known transponders (about 25 min)",
		"also tries frequencies that providers announce and that are not in the list yet",
		"• and sends the result to the project, as a proposal under your name.",
		"Public: your GitHub name, the name and country of the receiver, the dish sizes, the transponders received and their signal.",
		"Also public: the number of your GitHub account and the name of the tuner.",
		"Also public: what the providers broadcast about these transponders.",
		"Never: what you watch, recordings, favourites, your IP address.", "Country", "Dishes", "Receiver name",
		"Send the channels too", "Public. Where the receiver is.", "Cancel", "Agree, continue",
	], ["Netherlands (NL)", "85–90 cm", "vusolo4k", "On"]),
	"whats-new.png": ([
		"Changed for your satellites and regions:", "Newest version of the satellite list: transponders",
		"transponders: 0 new, 0 removed, 26 changed on 13 satellites",
		"What's new", "Close",
	], ["~ 11307 H 23000", "Hispasat 30W-5/30W-6 30.0W: 2 changed", "Changed: 11454 H frequency 11456 → 11454", "(12/20)"]),
	"when-and-what.png": ([
		"When and what", "Automatic scan", "Weekly", "Day", "Tuesday", "Time", "Scan type", "Quick: known transponders",
		"Satellites", "all 4",
		"The receiver scans by itself around the chosen time, only in standby. Not automatically: only when you press Scan now.",
		"Last scan: never", "Next scheduled scan: 12/22 05:30", "Close", "Save", "Scan now",
	], ["05:30"]),
	"link-github.png": ([
		"Contribute scans - step 2 of 2: link to GitHub", "1. Scan the code with your phone, or go to github.com/login/device",
		"2. Log in to GitHub (or create a free account) and enter the code above.", "3. Press Authorize.",
		"Why? Your scans go into the project as a proposal under your name. For that the receiver must be able to make a copy (fork) and a proposal for you.",
		"Note: GitHub gives this link write access to all your public repositories. You can always revoke it: github.com > Settings > Applications.",
		"Waiting for GitHub ... (14:54 left)", "Close", "Token on the TV", "Token via phone",
	], ["ABCD-1234"]),
	"self-test.png": (["Test and report a problem", "Everything OK (15 checks)", "Close", "Self-test", "Tune test", "Report", "Plugin version: 1.0"],
		["Box: Vu+ Solo4K"]),
	"token-on-tv.png": ([
		"Access token", "The token is never shown, only dots. Type it with the number keys or a USB keyboard; easier: Token via phone.",
		"Close", "Save",
	], []),
	"whats-new-note.png": (["Changed for your satellites and regions:", "1 changed"], ["28.2E"]),
}


def _msgids():
	"""Every msgid and msgid_plural of the .pot, each as a text of its own."""
	texts = []
	for line in open(POT, encoding="utf-8").read().splitlines():
		m = re.match(r'(?:(msgid|msgid_plural|msgstr\S*) )?"(.*)"$', line)
		if not m:
			continue
		if m.group(1):
			texts.append([m.group(1), ""])
		texts[-1][1] += m.group(2)
	return [bytes(t, "utf-8").decode("unicode_escape").encode("latin-1").decode("utf-8") for key, t in texts if t and key.startswith("msgid")]


def _patterns():
	"""(regular expression, length of its fixed text) per line of every msgid: the placeholders match any text."""
	out = []
	for msgid in _msgids():
		for line in msgid.split("\n"):
			if line.strip():
				pieces = re.split(r"%\(\w+\)[sd]|%[sd]", line)
				out.append((re.compile(".+?".join(re.escape(p) for p in pieces)), len("".join(pieces))))
	return out


PATTERNS = _patterns()


def is_plugin_text(text):
	"""True when text is a line of a msgid; filled-in placeholders may make up at most 60 % of it (a msgid that is
	only "%(name)s (%(code)s)" says nothing about a text)."""
	return any(fixed >= max(3, 0.4 * len(text)) and p.fullmatch(text) for p, fixed in PATTERNS)


def test_every_screenshot_is_on_a_page_of_the_user_guide():
	folder = os.path.dirname(IMAGES)
	pages = "".join(open(os.path.join(folder, n), encoding="utf-8").read() for n in os.listdir(folder) if n.endswith(".md"))
	assert not [n for n in sorted(os.listdir(IMAGES)) if f"images/{n}" not in pages]


@pytest.mark.parametrize("image", sorted(SCREENSHOTS))
def test_every_text_on_a_screenshot_is_a_current_text(image):
	assert os.path.exists(os.path.join(IMAGES, image)), image
	texts, examples = SCREENSHOTS[image]
	missing = [t for t in texts if not is_plugin_text(t)]
	assert not missing, "%s shows texts the plugin no longer has (make the screenshot again): %s" % (image, missing)
	assert not [e for e in examples if is_plugin_text(e) and e != "GitHub"], "list texts of the plugin under texts"


def test_both_forms_of_a_text_with_a_number_are_read():
	assert {"%(count)d warning", "%(count)d warnings"} <= set(_msgids())


def test_the_matcher_refuses_an_old_text():
	assert is_plugin_text("Every Tuesday around 05:30, in standby:")
	assert not is_plugin_text("Dish (optional)")
	assert not is_plugin_text("Public: your GitHub name, the name and country of the receiver, the transponders received.")


def test_the_consent_screenshot_names_the_dish_sizes_and_the_signal():
	texts = [t for image, (texts, _e) in SCREENSHOTS.items() if image in ("consent.png", "phone-page.png") for t in texts]
	assert any("the dish sizes" in t and "their signal" in t for t in texts)
