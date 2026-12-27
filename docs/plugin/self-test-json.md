# Self-test as JSON

`channel-lists-update --self-test --json` prints the self-test as one JSON object. The exit code is 1 when a check failed
(FAIL), otherwise 0. The code is `to_json` in `clients/enigma2/plugin/ChannelListsUpdate/selftest.py`.

The result is also saved, in a folder of root with mode 700. The files have mode 600:

| File in `/tmp/channellistsupdate/` | Written by |
| --- | --- |
| `selftest-cli.json` | The command line (`"trigger": "cli"`) |
| `selftest.json` | The plugin, after every update of the lists (`"update"`) and after the self-test on the screen (`"manual"`) |

They are two files, because a notice on the TV must show the self-test of the plugin. Only that one has the lines of the
image and the tuners.

## Format

```json
{
 "format": "channel-lists-update-selftest",
 "version": 1,
 "created": "2026-12-19T21:55:10Z",
 "trigger": "cli",
 "plugin": "1.0+git54747726b",
 "python": "3.12.1",
 "image": "openATV 8.0.1",
 "box": "Vu+ Solo4K",
 "status": "FAIL",
 "counts": {"OK": 14, "WARN": 1, "FAIL": 1, "INFO": 9},
 "areas": {"repository": "FAIL", "space": "WARN", "feed": "OK", "box": "INFO"},
 "results": [
  {"status": "FAIL", "area": "repository", "text": "cables.xml: HTTP 404", "key": "repository: %(file)s: %(error)s"}
 ]
}
```

| Field | Meaning |
| --- | --- |
| `format`, `version` | Always `channel-lists-update-selftest`; the version goes up only when a field changes its meaning or goes away. New fields keep the version: readers ignore what they do not know. |
| `created` | When the self-test ran, UTC. |
| `trigger` | `cli` (command line), `update` (after an update of the lists), `manual` (the screen "Test and report a problem"). |
| `plugin`, `python`, `image`, `box` | From the results, as in the issue form. |
| `status` | The worst status of all checks: `FAIL`, `WARN` or `OK` (INFO lines do not count). |
| `counts` | The number of lines per status. |
| `areas` | The worst status per area (`box`, `image`, `tuners`, `repository`, `space`, `state`, `feed`, ...). |
| `results` | Every line: `status` (OK/WARN/FAIL/INFO), `area`, `text` (English) and `key`. |
| `key` | The kind of the line without its values, for example `space: %(path)s: %(free)d MB free`: [The key](#the-key). |

### The key

The same problem has the same key on every box, so a program can group problems by it. The key is the area and
the English template of the text. The templates of labels are filled in, for example `state: last upload: %(when)s OK -
%(message)s`. A text without a template is used as it is, with its numbers as `#`.

### Nothing personal

Every text and key is scrubbed like the report: no token, address, host name, serial number, GitHub
user name, region or provider. See [What is in the
report](../users/test-and-report.md#what-is-in-the-report-and-what-is-not).

## Report problems

With `report_problems = yes` in `[satellites]` (the setting **Report problems**, off by default) a FAIL after an update
opens the report screen on the TV once (`selftest.report_notice`). For the user: [Report problems after an
update](../users/test-and-report.md#report-problems-after-an-update).

- **When:** as soon as the InfoBar is in front. Until the screen has really opened, the notice waits in `state.json`
  (`selftest_notice`). So a GUI restart, a reboot or standby does not lose it. A reboot that emptied `/tmp` does; the next
  update then shows it.
- **Once:** when the screen has opened, the keys of its failures are kept (`selftest_notified`). The same failures are not
  shown again.
- **A GUI restart before the self-test ran:** the self-test runs after the next start (`selftest_pending`, at most a day
  old).

Nothing is sent by itself. The plugin has no token for issues, and there is no server that collects reports.

## Every day from cron

A line in root's crontab keeps the file of the command line up to date between updates, for example for your own
monitoring:

```
41 5 * * * /usr/bin/channel-lists-update --self-test --json >/dev/null 2>&1
```
