# Box checklist for a new plugin version

A short, repeatable check of a new version of the plugin "Channel Lists Update" on a real receiver. The tests in `tests/`
cover the logic with stand-ins for enigma2; tuning, scanning, the GUI restart, the screens and opkg can only be checked
on a box. Run this list before a release (and before a new version goes to more boxes of your own), once per image
you can test:

- **OpenATV 8**: tested, required before a release.
- **OpenPLi** and **OpenViX**: partly tested ([what has been tested](supported-images.md#what-has-been-tested)). Run the
  list when you have such a box. A failure there is an issue, not a release blocker.

Use a test receiver only: some steps restart the GUI, run a full scan or fill the flash. Note the hardware model (for
example Vu+ Solo4K), never the address, location or owner of the box. A step that does not give the expected result
is an issue with the step number, the image and the self-test report (`channel-lists-update --report`).

## Before you start

- `<box>` is the address of the receiver on your network, `<version>` the version of the new package.
- Log in as root (ssh or telnet). Keep a copy of the settings, to put them back afterwards:
  `tar czf /tmp/e2-before.tgz /etc/enigma2 && ls -l /tmp/e2-before.tgz` (copy it to a PC; `/tmp` is lost at a reboot).
- Plugin log: the plugin writes lines starting with `[ChannelListsUpdate]` to enigma2's debug log. Switch on debug logs
  in the log settings of the image; the files are usually in `/home/root/logs/`. On this page "the log" means
  `grep -h '\[ChannelListsUpdate\]' /home/root/logs/*.log | tail -20` (note the real path if it differs on an image).
- Crash check (used after many steps): `ls -t /home/root/logs/ | grep -i crash | head -3` shows no crash log newer
  than the step. Expected after every step: no new crash log, no green screen.
- Screenshots of the TV for an issue: `wget -O step.png 'http://<box>/grab?format=png'` (needs OpenWebif).
- `python3 --version` is 3.9 or newer.

## The steps

Each step: what to do, how to check, and the expected result.

## 1. Install and upgrade the package

| What | How to check | Expected |
|---|---|---|
| Fresh install (plugin not installed) | `opkg install /tmp/enigma2-plugin-extensions-channellistsupdate_<version>_all.ipk; echo $?` | Exit 0; the message "Channel Lists Update installed: restart the GUI ..." |
| Package and files | `opkg list-installed \| grep channellistsupdate`; `ls /usr/lib/enigma2/python/Plugins/Extensions/ChannelListsUpdate/ /usr/bin/channel-lists-update /etc/opkg/channellistsupdate-feed.conf` | Version `<version>`; plugin folder with `locale/`, the command and the feed file exist |
| Upgrade over the previous release (with settings, a token and a state from that version) | Before: `cp /etc/enigma2/channellistsupdate.conf /tmp/conf-before`; install the new `.ipk` the same way; `diff /tmp/conf-before /etc/enigma2/channellistsupdate.conf`; `ls -l /etc/enigma2/channellistsupdate.token` | Exit 0; settings kept (a diff only where the changelog announces a moved setting); token still there, mode `-rw-------` root |
| Language pack (box set to a language other than English, German or Dutch) | Open the plugin, answer the question about the language pack with Yes; again on a box without internet | Question and main screen in the language of the box; with internet all screens in it at once; without internet a clear message, and the line "Install the language pack" stays |
| Feed | `opkg update && opkg list-upgradable \| grep channellistsupdate` | The feed is read without errors; a newer release is offered |

## 2. First start

| What | How to check | Expected |
|---|---|---|
| Restart the GUI after the install | `init 4; sleep 5; init 3`, then the log and the crash check | The plugin loads: log lines without `Traceback`; no crash log |
| Plugin browser | Open the plugin browser of the image | The tile "Channel Lists Update" with its icon (HD and FHD skin) |
| First question (fresh install only) | Open the plugin | The question "Welcome! Should this plugin keep your receiver's lists up to date?" appears once, "Yes, keep up to date" preselected, and never over live TV without opening the plugin; after Yes: `grep -A3 '^\[satellites\]' /etc/enigma2/channellistsupdate.conf` shows `schedule = weekly` |
| Not asked again | Restart the GUI, open the plugin again | No question |
| Screens | Open each of the four lines of the main screen; RED closes | Every screen opens and closes; texts fit, in the language of the image; no crash |
| Main screen | Look at the four lines and the status | Update lists, Contribute scans, Test and report a problem, Advanced, each with its state on the right; while nothing was installed the status says "Not updated yet; next check: ..." |
| No empty buttons | Contribute scans while it is off | Only RED and GREEN are drawn |
| Token on the TV | Contribute scans on, step 2, YELLOW, type a few characters | Only dots, also while the line is selected; OK and TEXT open no virtual keyboard; the help of the number keys does not cover the description |
| Time notation | Settings of the image: switch the clock to am/pm (where the skin allows it), open the plugin | Times on the screens and in the status in am/pm; back to 24 hours afterwards |

## 3. Self-test

| What | How to check | Expected |
|---|---|---|
| On the TV | Test and report a problem > GREEN | "Everything OK (N checks)" or only warnings that apply to this box, each with what to do |
| Without an OpenWebif password and with a token set | `grep -i 'OpenWebif.auth' /etc/enigma2/settings` (no line = authentication off), then GREEN | A warning that OpenWebif has no password, with the advice to switch authentication on |
| Command line | `channel-lists-update --self-test; echo $?` | The same lines as on the TV (OK / WARN / FAIL / INFO), including schedule, clock and security, except the image lines of enigma2 (component_scan, fe_params, nimmanager, raw_channel, restart, tsid_onid); the tuners by their name in `/proc/bus/nim_sockets`, without positioner, unicable or FBC; the last line says that the TV checks more; the plugin version is `<version>` |
| Report | `channel-lists-update --report >/dev/null; grep -E -c '([0-9]{1,3}\.){3}[0-9]{1,3}' /tmp/channellistsupdate/report.txt` | Count `0`: no IP addresses; no token, MAC address, host name or serial number in the file either |
| Tune test | Test and report a problem > YELLOW, choose a position the dish receives | A lock on a named tuner; live TV is not interrupted |
| JSON | `channel-lists-update --self-test --json; echo $?; ls -l /tmp/channellistsupdate/selftest-cli.json` | One JSON object with `"format": "channel-lists-update-selftest"`, `"version": 1`, the same counts as the lines; exit code 1 only with a FAIL; the file has mode 600 and `/tmp/channellistsupdate/selftest.json` (the plugin's) is unchanged; no IP address, token, MAC address, host name or serial number in it |
| Issue form | BLUE, scan the code, "Open a GitHub issue with this report" | The form "Receiver problem" with image, box type, plugin version, Python and the report filled in, label `receiver` |
| After an update | Update lists > YELLOW, wait 10 s, `cat /tmp/channellistsupdate/selftest.json` | `"trigger": "update"` and the time of the update; no notice while Report problems is off |
| Report problems | Advanced > Report problems on; make the repository check fail: Advanced > For developers > Upstream repository `kevinrossnl/no-such-repo`; Update now (it fails) | About 5 s later one report screen with "The self-test after the update found a problem." and a QR code to the phone page; the screen waits until the InfoBar is in front; after the next update not again; with the box in standby the screen comes when it is switched on; after `init 4; init 3` before the screen was shown it comes after the start (when the InfoBar is in front), and once it has been shown not again after a GUI restart; `selftest_notice` in `/etc/enigma2/channellistsupdate/state.json` holds keys while it waits; no account name in the `key` of `/tmp/channellistsupdate/selftest.json`; put the upstream repository back afterwards |

## 4. Manual update of satellites.xml

| What | How to check | Expected |
|---|---|---|
| Update now | Update lists > YELLOW (Update now) | Status "Installed: N satellites, M transponders" or "satellites.xml is already up to date"; the question "Restart the GUI now?" |
| Installed file | `ls -l /etc/enigma2/satellites.xml /etc/enigma2/channellistsupdate/satellites.xml.previous; md5sum /etc/tuxbox/satellites.xml` | Our file in `/etc/enigma2`; the image's file in `/etc/tuxbox` has the same md5 as before the step |
| Restart and what's new | Yes on the question; open Update lists | "In use now: community satellites.xml, ..."; a line "What's new (dd-mm)" whose OK shows the list |
| Restore previous / image's file | Update lists > Restore: "Restore the previous satellites.xml", then again Restore: "Use the list that came with the box again" | First the previous file is back; then `/etc/enigma2/satellites.xml` is gone and the status names the image's file after the GUI restart |
| Cable/terrestrial (only on a box with such a tuner) | Update lists | "Also update cables.xml" / "terrestrial.xml" are there and on; without such a tuner they are not shown (the same for "atsc.xml" with a tuner for ATSC or QAM-B cable) |

## 5. Scheduled update and standby

Make sure a new file is waiting first: Restore > "Restore the previous satellites.xml" (or "Use the list that came with the box again") makes
the file on the box differ from the newest one.

| What | How to check | Expected |
|---|---|---|
| Schedule | Update lists: Daily, time 5 minutes from now (Advanced: Catch up a missed time = Always); GREEN; put the box in standby | Within about 10 minutes the log shows `satellites.xml update done`, `restarting the GUI to load the new satellites.xml` and `GUI restarted in standby: starting in standby without waking the TV` |
| Standby behaviour | Look at the TV and the box during the restart | The TV stays off; the box is in standby again afterwards |
| Waiting | Repeat with a recording running (or a timer within the next minutes) | The log shows `satellites.xml update waits: ...`; no GUI restart and the recording is complete |
| Window | Advanced > Catch up a missed time: only within a few minutes, keep the box switched on until the window has passed | Nothing is installed or restarted outside the window; the status shows the next chance |
| After switching on | Switch the box on after the scheduled update | The short note "Changed for your satellites and regions" appears once, only when something changed for them (if "Show what's new after an update" is on), and closes by itself; also while a recording runs in the background; not after a start from deep standby |
| Afterwards | Set the schedule back to what it was | |

## 6. Full scan and the restore of the channel list

Use one position with few transponders, the box not recording, no timer in the next hour.

| What | How to check | Expected |
|---|---|---|
| Before | `cd /etc/enigma2 && md5sum lamedb lamedb5 lcndb bouquets.* userbouquet.* 2>/dev/null > /tmp/channels.md5; df -k /etc/enigma2` | |
| Scan | Contribute scans > When and what: scan type "Thorough: full scan", Satellites: one position; YELLOW (Scan now) | Status "Scan finished: ..."; the log shows `full scan: backup of ...` and `channel list restored` |
| Channel list unchanged | `cd /etc/enigma2 && md5sum -c /tmp/channels.md5 \| grep -v ': OK$'; ls userbouquet.LastScanned.* 2>/dev/null` | No output: every file OK, no LastScanned bouquet; live TV plays the same channel list |
| Backup cleaned up | `ls -A /etc/enigma2/channellistsupdate/restore/ 2>/dev/null; df -k /etc/enigma2` | `restore/` is empty or gone; free space back to about what it was before |
| Scan result | `grep -c '^t:' /etc/enigma2/channellistsupdate/scan.lamedb5` | More than 0 |
| Timer | Add a timer that starts within the estimated scan time, start the full scan by hand | The scan does not start and names the timer |
| Aborted scan (optional, test box only) | Pull the plug during the second of several positions, start the box | At start the log shows `channel list restored`; `md5sum -c /tmp/channels.md5` all OK; `restore/` empty |

## New channels after an update

Only when a version changed this part. **Not tested on a receiver yet**, so use a test box and keep a settings backup. The steps take
two channels out of the list and let the plugin find them again. Choose a transponder that the box receives, with at least three channels,
that is in `satellites.xml` and that no recording uses.

Save this as `/tmp/prepare.py`, with the position (west negative), frequency, polarization and symbol rate as in `satellites.xml`:

```
import json, sys
sys.path.insert(0, "/usr/lib/enigma2/python/Plugins/Extensions/ChannelListsUpdate")
import scanlogic
POSITION, FREQUENCY, POLARIZATION, SYMBOL_RATE = 192, 11229000, 1, 22000000
gone = None
for name in ("lamedb", "lamedb5"):
	path = "/etc/enigma2/" + name
	data = open(path, "rb").read()
	f = scanlogic.ServiceFile(data)
	if gone is None:
		tps = [t for t in f.transponders if (f.carrier(t) or (0, 0, 9, 0))[0::2] == (POSITION % 3600, POLARIZATION) and abs(f.carrier(t)[1] - FREQUENCY) <= 3000]
		gone = set([s for s in f.services if s[1:] in tps and f.shown(s) and s not in scanlogic.channels_in_use()][:2])
		print("taken out:", [f.shown(s) for s in gone])
	open(path, "wb").write(f.without_services(gone))
path = "/etc/enigma2/channellistsupdate/state.json"
state = json.load(open(path))
state["new_channels"] = {"queue": [[POSITION, FREQUENCY, POLARIZATION, SYMBOL_RATE, -1, -1, 0, 0, -1]]}
json.dump(state, open(path, "w"))
```

| What | How to check | Expected |
|---|---|---|
| Off | Advanced: **Add new channels automatically** is *Off* after installing. Leave it off for one scheduled update | No line `search for new channels` in the log; `lamedb` the same |
| Prepare | Switch it on, GREEN. Then `init 4; sleep 5; python3 /tmp/prepare.py; cd /etc/enigma2; cp lamedb /tmp/lamedb.before; md5sum bouquets.* userbouquet.* lcndb 2>/dev/null > /tmp/bouquets.md5; init 3` | Two channels named under "taken out"; they are not in the channel list |
| Search | Let the GUI run for 10 minutes, then standby for 10 minutes. The TV stays off | The log shows `search for new channels: backup of ...`, `channel list restored` and `search for new channels done: 1 transponders searched, 2 channels added` |
| Only added | `diff /tmp/lamedb.before /etc/enigma2/lamedb \| grep '^<'` before the GUI restarts | No output |
| Bouquets | `cd /etc/enigma2 && md5sum -c /tmp/bouquets.md5 \| grep -v ': OK$'; ls userbouquet.LastScanned.* 2>/dev/null` | No output, or only a LastScanned bouquet that was there before |
| On the TV | Switch the box on | The note "Channels added: 2"; both channels play and are under **New** or the satellite; own channel names and favourites as before; What's new names both |
| After a restart | Restart the GUI | The two channels are still there |
| Not again | Standby for 10 minutes | No new search in the log |
| Take back | Put one of the two in a favourites list. Update lists > Restore > **Remove the channels that were added automatically** > Yes | "Channels removed: 1"; the one in the favourites stays |
| Stopped by the user | Prepare again; switch the box on during the search | `aborted: the receiver left standby`; live TV plays; `lamedb` as `/tmp/lamedb.before` |
| Stopped by a recording | Prepare again; start a recording through OpenWebif during the search | The recording runs; the log shows `aborted: a recording started`; `lamedb` as `/tmp/lamedb.before` |
| Waits for a timer | Prepare again; add a timer that starts within 5 minutes | `search for new channels waits: a timer starts at ...` |
| Power cut (test box only) | Prepare again; pull the plug during the search, start the box | `channel list restored` and `the search for new channels was interrupted`; `lamedb` as `/tmp/lamedb.before`; no search in the first 15 minutes |

## 7. Full flash

Only on a test box, and remove the fill file straight after the step. Do not put the box in standby in between.

| What | How to check | Expected |
|---|---|---|
| Fill | `dd if=/dev/urandom of=/etc/enigma2/zz-fill bs=64k 2>/dev/null; sync; df -k /etc/enigma2` (random data, because UBIFS and JFFS2 compress zeros; on ext4 `fallocate -l <free bytes>` is faster) | `Available` 0 |
| Save a setting | Change a setting in the plugin, GREEN | A message that the settings could not be saved (no space or read-only); the screen stays open; no crash |
| Update now | YELLOW in Update lists | Fails with a message; `/etc/enigma2/satellites.xml` unchanged (md5 as before) and no half file next to it |
| Full scan | Start the full scan of step 6 | Refused because of the free space, before anything is changed; channel list unchanged |
| Phone page | Save a change on the phone page | An error on the page, no crash on the TV |
| Clean up | `rm /etc/enigma2/zz-fill; sync; df -k /etc/enigma2`, restart the GUI | Free space back; the plugin works as before |

## 8. Settings page and phone page

| What | How to check | Expected |
|---|---|---|
| Opens | `http://<box>/channellistsupdate` on a phone or PC; OpenWebif > Extras lists "Channel Lists Update" | The page with the four parts of the TV in the same order (Update lists, Contribute scans, Test and report a problem, Advanced), each with a Save button; the fields for developers folded; time fields; the token is never shown |
| Host check | `curl -s -o /dev/null -w '%{http_code}\n' -H 'Host: evil.example' http://<box>/channellistsupdate` and the same with `-d action=forget` | `403` both times, and no form in the body |
| Own address | The same `curl` without the `-H` option, and with the box's host name | `200` |
| Yes on the TV (OpenWebif authentication off) | On the page: Forget the token, or switch "Contribute scans" on; `md5sum /etc/enigma2/channellistsupdate.conf` before and after | The page says the change waits; a question on the TV with No preselected. No: file and token unchanged. Yes: applied |
| Harmless change | Change the update time on the page | Applied at once, no question on the TV |
| QR code | Advanced > Set up from your phone, scan the code | The page opens with the key; changes are applied at once while that screen is open |
| Authentication on | Switch OpenWebif authentication on, open the page | Login asked; changes applied at once. Switch it back afterwards if it was off |

## 9. Contributing scans and the pull request

Use a test account with a fork of the repository and a fine-grained token for that fork only.

| What | How to check | Expected |
|---|---|---|
| Account | Contribute scans on: the consent screen shows when the box scans, what becomes public (GitHub name and account number, receiver name and country, name of the tuner, dish sizes, transponders and their signal) and what never does; GREEN, then link (code/QR, or a token via the phone page, or YELLOW: on the TV, shown as dots only); BLUE (Test connection); `channel-lists-update --test` | Token works, fork found, can write; the token is never shown |
| Dish sizes | The consent screen and Contribute scans show the line **Dishes**; OK opens one line per dish of the tuner setup (a multifeed as one dish, a motor as "Motor dish"); GREEN on the consent screen with a dish on "Choose" | The message "Choose the size of every dish ..."; with a size (or "Don't know") it goes on; `grep dishes /etc/enigma2/channellistsupdate.conf` shows every dish with its size; Dishes > Which dish each satellite is on: give one satellite another number, GREEN: a new dish line asks for its size |
| Quick scan | When and what: Satellites: one position, scan type "Quick: known transponders", YELLOW (Scan now) | "Scan finished: N of M transponders received on ..."; `grep -c '"type"' /etc/enigma2/channellistsupdate/scan-signal.json` gives 1 (rows of the providers); the channel list is unchanged (`md5sum -c /tmp/channels.md5`); `/etc/enigma2/channellistsupdate/scan-signal.json` has an entry per tuned transponder with `snr` in dB on a tuner that reports it; a message with the weak transponders when some have less than 3 dB margin |
| Upload | YELLOW (Send now) in Contribute scans, the question names file, count, positions and that it becomes public; Yes | "Uploaded: pull request opened" or, with a fine-grained token, "open the pull request on GitHub" with a compare link |
| Pull request | Open the pull request on GitHub | The `receiver-uploads` check runs and passes; only `inputs/receivers/<account>/<name>.*` changed; the commit author is a `noreply` address |
| Nothing changed | Upload again without a new scan | "nothing changed", no new commit |
| Clean up | Close the test pull request if it should not be merged; Contribute scans > GitHub > Remove the link of this receiver | `ls /etc/enigma2/channellistsupdate.token` reports no such file |

## 10. GUI restart

| What | How to check | Expected |
|---|---|---|
| From the menu | The image's "Standby / Restart > Restart GUI" | The plugin loads again; no crash log; settings and status as before |
| From the shell | `init 4; sleep 5; init 3` | Same |
| Into standby | A scheduled update in standby (step 5) | The box comes back in standby, the TV stays off |
| Pending restore at start | `ls /etc/enigma2/channellistsupdate/restore/restore-pending 2>/dev/null` after every restart | No file (a file means a restore is still open: an issue) |

## 11. Remove the package

| What | How to check | Expected |
|---|---|---|
| Remove | `opkg remove enigma2-plugin-extensions-channellistsupdate; echo $?`, then restart the GUI | Exit 0; no tile in the plugin browser; no crash |
| Files gone | `ls /usr/lib/enigma2/python/Plugins/Extensions/ChannelListsUpdate /usr/bin/channel-lists-update /etc/opkg/channellistsupdate-feed.conf` | All three: no such file or directory |
| Files kept | `ls /etc/enigma2/channellistsupdate.conf /etc/enigma2/channellistsupdate/ /etc/enigma2/satellites.xml` | Settings, state and an installed satellites.xml stay (enigma2 keeps reading our satellites.xml: choose "Use the list that came with the box again" before removing to go back). With a region or provider the plugin renamed: that list and the names of before are back |
| Token gone | `ls /etc/enigma2/channellistsupdate.token; grep -c '^token = .' /etc/enigma2/channellistsupdate.conf` (never print the token) | No such file; 0 |
| Reinstall | Install the package again (step 1) | Settings and schedule are taken over; no first question |

## Afterwards

Put the settings back if the steps changed them (`tar xzf e2-before.tgz -C /` after copying the archive back to
`/tmp`, then restart the GUI), remove `/tmp/channels.md5`, `/tmp/conf-before` and any test pull request.

## Sign-off per image

Tick each step that gave the expected result; write down the step number and what happened for every step that did
not. Copy the list into the release issue or pull request.

## OpenATV 8 (tested; required before a release)

Image version: ____ · Box (hardware model): ____ · Plugin version: ____ · Date: ____

- [ ] 1. Install and upgrade
- [ ] 2. First start
- [ ] 3. Self-test
- [ ] 4. Manual update
- [ ] 5. Scheduled update and standby
- [ ] 6. Full scan and restore
- [ ] 7. Full flash
- [ ] 8. Settings page and phone page
- [ ] 9. Contributing scans and the pull request
- [ ] 10. GUI restart
- [ ] 11. Remove the package

## OpenPLi (expected to work)

Image version: ____ · Box (hardware model): ____ · Plugin version: ____ · Date: ____

Note where the log and the crash logs are, and the menu path of "Restart GUI" and of the plugin browser, if they differ
from [the steps](#the-steps).

- [ ] 1. Install and upgrade
- [ ] 2. First start
- [ ] 3. Self-test (the start-up check may switch off a part this image can not run: note which)
- [ ] 4. Manual update
- [ ] 5. Scheduled update and standby
- [ ] 6. Full scan and restore
- [ ] 7. Full flash
- [ ] 8. Settings page and phone page (OpenWebif authentication: `config.OpenWebif.auth`, as on OpenATV)
- [ ] 9. Contributing scans and the pull request
- [ ] 10. GUI restart
- [ ] 11. Remove the package

## OpenViX (expected to work)

Image version: ____ · Box (hardware model): ____ · Plugin version: ____ · Date: ____

Note where the log and the crash logs are, and the menu path of "Restart GUI" and of the plugin browser, if they differ
from [the steps](#the-steps).

- [ ] 1. Install and upgrade
- [ ] 2. First start
- [ ] 3. Self-test (the start-up check may switch off a part this image can not run: note which)
- [ ] 4. Manual update
- [ ] 5. Scheduled update and standby
- [ ] 6. Full scan and restore
- [ ] 7. Full flash
- [ ] 8. Settings page and phone page (note the name of the OpenWebif authentication setting)
- [ ] 9. Contributing scans and the pull request
- [ ] 10. GUI restart
- [ ] 11. Remove the package
