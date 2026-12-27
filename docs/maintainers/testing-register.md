# Recording a test

How this project is tested, and how a result gets into the tables. The outcome is on [What is tested](testing.md).

## The register

`testing-matrix.json` is the register: every function of every part, per image, tuner, shell and receiver. All tables are made
from it.

| Made from it | Where | When |
|---|---|---|
| The short tables | [testing.md](testing.md) | `python3 scripts/docs/testing_matrix.py`, by hand |
| The full tables | [`reports/testing-matrix.md`](https://github.com/kevinrossnl/dvb-tuning/blob/results/reports/testing-matrix.md) and the pages it links, on the branch `results` | every run of the results workflow |
| `testing-matrix-versions.json`: which tests still count | next to the register | together with the short tables |

To see the full tables before they are published: `mkdir -p /tmp/t/reports && python3 scripts/docs/testing_matrix.py --reports /tmp/t`.

## Adding a result

1. Add the evidence `B<n>` to [testing-matrix.json](testing-matrix.json): `{"commit": "<full hash of the tested version>", "text": "..."}`.
   The text starts with the date, then the box model, the image and what was done. Never the owner or the place of the box.
2. Set the cell to `box:<id>`, or to `issue:<id>` for a known problem. It may stay next to an older test: `box:B5,B90`.
3. Run `python3 scripts/docs/testing_matrix.py` and commit what it changes. `tests/workflows/test_testing_matrix.py` checks it.

Is the version not known? Then `"commit": ""`: the test counts as "version unknown". Is only the day known? Take the newest commit of
`main` on that day, and say so in `"commit_note"`. Did a second round repeat only a part? Take the older version.

## The levels

There are four levels, from cheap and complete to slow and real:

1. **Automated tests (CI).** `python3 -m pytest -q tests` on every pull request and every push to `main` ([tests/README.md](../../tests/README.md)).
   enigma2, Neutrino, GitHub and the box's programs are replaced by stand-ins: a fake enigma2 module for the plugin, a
   fake GitHub API for uploads and the sign-in, a fake file system (`SATUPD_ROOT`) with the marker files of each
   image for the shell scripts, fake `wget`, `curl`, `pzapit` and `crontab` in `PATH`. The shell scripts run with
   `sh`, `dash` and BusyBox `sh`. This covers the logic of every route, but not the real image, tuner or GUI.
2. **Fixtures and checks with real programs, without a tuner.** Real files of the images (`/proc/bus/nim_sockets`,
   version files, the oe-alliance and OpenPLi satellites.xml, dtv-scan-tables) in `tests/data/`, and the published
   files read by the program that uses them (for example all dvbv5 files read by libdvbv5). The results workflow reads
   every list the way enigma2 and Neutrino read it before it publishes.
   Performance has budgets of its own (the check of a list on a fixed basis, a regression limit of 20% on counts
   that do not depend on the machine, the size limit of the published lists): [performance.md](performance.md).
3. **Containers of the image rootfs.** The root file system of a receiver image (`rootfs.tar.bz2` of its zip) as a
   container on an x86 machine, ARM through QEMU user emulation: `channel-lists-update.sh`, the lists per country and
   position, the lite plugin, the command line of the plugin (installed with the image's opkg) and the Neutrino client
   run with **the image's own** shell, BusyBox, Python, opkg and OpenSSL, with `/proc/bus/nim_sockets` and settings
   of real boxes as fixtures. No enigma2 screens, no tuner, no standby, no kernel drivers. This is the 📦 level; the
   containers live in the test farm (`containers/rootfs/`, `suites/rootfs/`).
4. **Real receivers.** A release of the plugin goes through the [box checklist](../users/box-checklist.md) on a real
   box. Images other than the box's own are tried in the slots of a multiboot (kexec multiboot of OE-Alliance on a
   VU+ Solo4K), so one box can run OpenATV, OpenPLi, OpenViX, Neutrino and VTi side by side. Every box test is
   written down with its date, box model, image and reception (dish positions, tuner type), never the owner or the
   place of the box.

## The signs

| Sign | In the JSON | Meaning |
|---|---|---|
| ✅ | `box:B5` | Ran on a real receiver, or in a real run on GitHub, with the code of today |
| ❔ | `box:B2` | The same, but the version was not written down |
| 🕓 | `box:B5` | The same, with older code: needs a retest |
| 📦 | `rootfs:R3` | Ran in a container of the image |
| 📦🕓 | `rootfs:R3` | The same, with an older or unknown version |
| 🧪 | `ci:C3` | Only automated tests, or a check without a tuner |
| ⚠️ | `issue:K1` | Tested, with a known problem |
| 🧰 | `needs:N1` | Can not be tested with the test farm as it is |
| ❌ | `untested`, or nothing | Not tested |
| n/a | `na` | Does not apply |

## The age of a test

You never write 🕓, ❔ or 📦🕓 yourself. The script works them out from git:

- Every table has `sources`: the paths its rows depend on. A row can have its own `sources`, and `column_sources` gives them per
  column. Markdown files in those paths do not count.
- The script takes the last commit that changed those paths. Is that commit not in the history of the tested version? Then the
  test is older than the code. A change that is not committed yet counts as newer than every test.

So a commit that changes the code of a ✅ row also changes the short tables: run the script before you commit, or the tests fail.
It needs the full history and refuses a shallow clone; the jobs that run all tests check out with `fetch-depth: 0`. `--no-git`
gives a preview without ages.

`python3 scripts/docs/testing_matrix.py --stale` prints the cells to test again as JSON, and the cells whose tests have no version.
`--stale --text` prints one line per cell.

### A history that begins again

A repository that starts with one new commit does not have the commits of the earlier tests. The pages stay the same
there. `testing-matrix-versions.json`, written together with the pages, keeps per tested commit the sources that did
not change since that test. For a commit that is not in the history the generator uses that file, as long as the
sources are still those of the first commit; a later change gives 🕓 as usual. A commit that is in neither is a mistake
and stops the generator. Never edit this file by hand.

## Runs in the image rootfs

A rootfs run `R<n>` is one image version in a container of its root file system, with the date, the checks and the commit. It is
weaker than a test on a receiver and stronger than the automated tests. A failed check in a container is a lead, not proof: it
becomes ⚠️ only when it is understood.

- A cell becomes `rootfs:` when every check for it passed. A `box:`, `issue:` or `na` cell is never replaced by one.
- A `box:` cell can name a rootfs run too (`box:B5,R3`). The table shows it only when the box test is older than the code and the
  rootfs run is not: `🕓 B5 · 📦 R3`.

## What the test farm needs

A need `N<n>` is in `needs` of the JSON, with what it is, why, and its state: needed, waiting for a decision or available. A cell
that can not be tested without it is `needs:N1`. A cell that waits for it may also name it: `untested:N7`, `ci:C3,N7`. A need without
a cell says in `scope` what it is for.

Whether something was bought or ordered, where, for how much or when it arrives is never written in this public repository. Until
it is in use, a need is "needed".

## Which images to test

Testing every image is not possible and not needed: images of one family share the enigma2 code, the paths and the
packages, so we test **one image per family and version line**, in the multiboot slots of the VU+ Solo4K. What makes
a family or version line different:

- **OE-Alliance images** (OpenATV, OpenBH, Egami, ...) share enigma2 and the build system; OpenATV 8 is the reference.
  OpenATV 7.x is an older version line (older Python 3 and libraries), where a renamed function or setting would show.
- **The OpenPLi branch** (OpenPLi, OpenViX) has its own enigma2 fork: other names of settings (the tuner settings
  without `dvbs.`), `nav.PowerTimer` instead of OpenATV's scheduler, HDMI-CEC handling, and BusyBox wget without curl.
- **Closed images** (VTi, DreamOS) can only be tested as a black box: their enigma2 is not public, so where they read
  the lists is derived, not read in the code. DreamOS also uses dpkg instead of opkg.
- **Python 3 against Python 2:** the plugin needs Python 3.9; a Python 2 image can only use `channel-lists-update.sh`.
- **Version jumps** change APIs (enigma2 functions the start-up check looks for), paths (`/etc/enigma2` read before
  `/etc/tuxbox`) and the downloader (GNU wget, curl or only BusyBox wget).

| Priority | Image | Why |
| --- | --- | --- |
| 1 | OpenATV 8 | Reference; tested, required before a release |
| 1 | OpenATV 7.x | Older version line of the reference family |
| 1 | OpenPLi 9.2 | Own enigma2 branch, BusyBox wget, no curl |
| 1 | OpenViX 6.9 | OpenPLi branch, newest Python (3.14), power timers |
| 2 | OpenBH, Egami | Widely used OE-Alliance images with their own additions |
| 2 | VTi 15/16 | Closed, Python 2: only `channel-lists-update.sh` |
| 3 | One Python 2 image (OpenATV 6.4 or OpenPLi 8) | Older images that only get the script |
| - | DreamOS | Not testable: needs a Dreambox |
