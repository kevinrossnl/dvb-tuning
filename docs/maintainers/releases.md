# Releases, formats and versions

How versions of the plugin, the scan format and the results fit together.

## The plugin release

- **How to make one:** the [runbook](runbook.md#release-of-the-plugin).
- **What the workflow does, and which files a release has:** [Releases](../plugin/releases.md#what-the-workflow-does).

Boxes use the newest release as their opkg feed (`https://github.com/<owner>/<repo>/releases/latest/download`). So never delete or
replace the files of a release. A fix is a new version.

## Changing the scan format

A scan has a `format` in its description. Now the plugin writes format 2, and the check accepts 1 and 2. To make a new format N:

1. Let the generator read it next to the old ones (`dvbgen/sources/lamedb.py`, `scripts/results/compare.sh`).
2. Add N to `FORMATS` in `scripts/checks/receiver_pr.py`.
3. Release a plugin that writes it (`FORMAT` in `clients/common/channel_lists_update.py`).
4. To stop an old format: remove it from `FORMATS`, and raise `clients/common/minimum-version.json` to the first version that writes
   the new one. Older plugins then stop uploading and ask for an update.

Every plugin reads `minimum-version.json` before it uploads. Raise it only when an older version writes something the check or the
generator can no longer use. A test keeps it at or below the plugin version.

## Weekly releases of the lists

An image can then build with a fixed version of the lists instead of the newest. It is **off** until the repository is public and the plugin has its
first release.

When it is on, the first results run of a week (Monday to Sunday, UTC) makes the release `lists-<YYYY-MM-DD>`, normally on Monday
(`scripts/results/weekly_release.py`). Was Monday missed, did it fail, or did no list change yet? Then the next run of that week with
a change makes it. There is never a second one in a week, and none in a week without a change. It holds:

- the lists for enigma2, with their `SHA256SUMS` (the one of `formats/enigma2/`);
- the changes per list of the last run that changed something;
- one archive per other format:

| Folder on `results` | Archive |
|---|---|
| `formats/dvbv5/` | `dvbv5.tar.gz` |
| `formats/neutrino/` | `neutrino.tar.gz` |
| `formats/vdr/` | `vdr.tar.gz` |
| `formats/dvbviewer/` | `dvbviewer.tar.gz` |
| `formats/kaffeine/` | `kaffeine.tar.gz` |
| `formats/satlink/` (experimental) | `satlink.tar.gz` |
| `formats/satlook/` (experimental) | `satlook.tar.gz` |

Its text says how many lines changed since the last one, and the commit and run it was made from. Together it is about 3.3 MB.

Every run, also between two releases, is on the [history branch](../data/results-layout.md#the-history-branch).

These releases are never "latest": the latest release stays the feed of the plugin. Without a release of the plugin none is made.

**Turning it on**, at the launch, after the first release of the plugin:

1. Add the repository variable `RESULTS_VERSIONS` with the value `true` (Settings > Secrets and variables > Actions > Variables).
2. Start the `results` workflow by hand. It makes the release `lists-<today>`. Check that it is not marked latest and
   that `releases/latest` still points at the plugin.
3. Tell the image builders the address: `https://github.com/<owner>/<repo>/releases/download/lists-2026-12-28/satellites.xml`. They
   check it with `sha256sum -c --ignore-missing SHA256SUMS`.

Never delete or replace such a release; a correction comes with the next one. To turn it off, remove the variable. Existing releases stay.
