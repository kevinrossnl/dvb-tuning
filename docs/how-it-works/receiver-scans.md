# Receiver scans and the pull request check

A receiver scan reaches the lists in three steps. The plugin opens a pull request with the scan. The `receiver-uploads`
workflow checks it, and GitHub merges it when it passes. The next results run counts it as a vote.

## What is in the pull request

The plugin "Channel Lists Update" ([documentation](../plugin/README.md)) tests in standby which transponders the box locks on.
It uploads two files in `inputs/receivers/<account>/`; `<account>` is the GitHub user name:

- `<receiver>.lamedb5`: the transponders (`t:`) and their services (`s:`), without data of the box. `services = no` leaves the
  services out;
- `<receiver>.json`: the description, such as name, country, positions, scan date and plugin version.

The first scan of an account also has `account.json`, with the GitHub account id. Never uploaded: the channel list of the box
or an address. Every field: [What is uploaded](../plugin/what-is-uploaded.md).

**Description format.** Format 2 adds the dish sizes and the [signal values](signal-values.md). Formats 1 and 2 are accepted.
The plugin version must be at least the one in `clients/common/minimum-version.json`.

**How often.** A receiver uploads only when its transponders really changed, and at most once a day. A newer scan updates the
open pull request.

## Pass, review or fail

`scripts/checks/receiver_pr.py` reads the two files with `git show`. No code of the pull request is run.

| Outcome | When | What happens |
|---|---|---|
| **pass** | no rule is broken, and nothing needs a review | merged automatically, once the required checks `unit` and `lint` passed |
| **review** | the files are valid, but one of these is true: | label `needs-review` and a comment; a maintainer decides |
| | the scan drops more than half of the transponders of its previous version, or has more than twice as many | |
| | more than half of the lines are new or changed (at least 20) | |
| | it is the sixth scan of the account in 24 hours; its open pull requests count too | |
| | a channel name has a link or markup | |
| | the generator could not try the scan, because the cached open lists are missing | |
| | an opt-in names a new cable provider or region, or a frequency no list of that country has | |
| | a position has no active satellite or ITU filing nearby and is not approved | |
| | the account would get more than 5 receivers with its other open pull requests | |
| | the account id already has another folder (a renamed account) | |
| **fail** | [a rule is broken](#when-a-scan-is-refused), or the generator stops with this scan | a comment with at most 20 problems and what you can do about them |

The first scan of an account needs no review, because one unknown account changes nothing. Without CelesTrak data the
positions are not checked.

After the merge one comment says that the next run uses the scan, and whether the account alone only makes proposals.

### When a scan is refused

- it touches another file, another folder or more than one receiver;
- a file is larger than 640 KB, or a value is impossible;
- the files of this receiver changed on `main` since the pull request was made: close it and upload again;
- it has a comment line other than the one the plugin writes;
- `contributor` or the account id is not the author of the pull request;
- the account is younger than 30 days, has 5 other receivers, or is in `inputs/denylist.json`;
- it has cable or terrestrial lines without the opt-in for them;
- a service has data of the box, or a namespace that does not fit its transponder ([Services](../data/services.md#from-receivers)).

### The generator runs with the scan

This happens before a pass or review (`scripts/checks/receiver_generate.sh`). It uses the code and data
of `main`, the cached open lists and the feeds of the official sources, as a results run does. Without the cached open lists the pull
request goes to review. When the generator also stops without the
scan, the problem is on `main` and the pull request goes to review. When the scan is the cause, the comment has the last error line and the
link to the run.

## How scans count

All scans together are one source of at most weight 3 (`combine.Config.groups` and `trusted`). First the receivers of one
account agree among themselves: the value most of them report is the value of the account. A tie gives no value. Then the
accounts vote:

| Who reports the value | Weight |
|---|---|
| a trusted account (`curated/trusted-receivers.json`), also alone | 3 |
| 3 or more other accounts | 3 |
| 2 other accounts | 2 |
| 1 other account | 0: only a proposal |

- The heaviest value is the vote of the group. A tie gives no vote.
- A transponder that only receivers report needs 2 accounts: trusted ones, or two others.
- A receiver that does not report a transponder does not vote against it.
- A lock with a poor signal weighs less: [Signal values](signal-values.md).
- A scan from TVHeadend only shows that a transponder is there: [Scans from TVHeadend](#scans-from-tvheadend).

**A proposal** changes nothing. `reports/satellites.md` lists it under "Proposals from receivers", for example "11597 V 23000 where the
output has 11595 V 30000". A second account, a trusted account or a maintainer can confirm it.

So one account with five receivers changes nothing, and many fake accounts can not outvote the other sources.

**A scan counts for 90 days** from `scanned` in its description. An older scan, or one without a readable date, is left out and
named in `reports/satellites.md`.

**A box that keeps scanning keeps its scan fresh.** A scan that found the same as the last one is not sent, unless the last one is 60 days
old: then only the new date goes. Version 1.0 of the plugin does not do that yet.

### Scans from TVHeadend

TVHeadend keeps the FEC, modulation, roll-off and pilot it was given, also after a successful scan. Someone who put our list
into TVHeadend would send our own values back, and they would look like a measurement. So a scan with `"tool": "tvheadend"`
counts for two things only:

- **The transponder is there.** It confirms a transponder that a source outside the receivers has, with the weights above. It never
  adds one that only receivers have.
- **Its TSID and ONID.** They help one of the IDs that the other sources give for the channels.

It has no vote on any value: not on the frequency, symbol rate, system, FEC, modulation or stream. Its channels are not used yet.
The check refuses signal values, a tuner name and `si` in such a scan.

The code: `PRESENCE_TOOLS` in `dvbgen/sources/lamedb.py` and `Observation.presence`.

## Accounts

Accounts go by their GitHub account id, not by their name. A name can change, and someone else can take a name that became
free. The id is in `account.json` of every folder, and the check compares it with the author. Folders of one id are one
account. When someone renames an account, a maintainer moves the scans into one folder.

`curated/trusted-receivers.json` and `inputs/denylist.json` hold ids. The login next to it only shows who it is.

## Blocking someone

1. Close the open pull requests of the account. A block does not stop an auto-merge that is already on.
2. Block the account on GitHub (profile > Block user, or Settings > Moderation > Blocked users). It can no longer open pull
   requests or comment here.
3. Add it to `inputs/denylist.json` in a commit on `main`:

   ```json
   {"accounts": {"<account id>": {"login": "login", "since": "2026-12-12", "reason": "fake scans"}},
    "receivers": {"<account id>/receiver": {"login": "login", "since": "2026-12-12", "reason": "broken dish, wrong positions"}}}
   ```

   The account id is in `inputs/receivers/<folder>/account.json`, or use `gh api users/<login> --jq .id`.

The scans of a blocked account or receiver no longer count. The report says how many, without names. The files stay in the
repository: remove the line and they count again.
