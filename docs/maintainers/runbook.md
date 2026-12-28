# Runbook for the maintainers

What to do, and when, to keep the project running.

| You want to | Go to |
|---|---|
| know what to do this week | [Every week](#every-week) |
| take back a list that is wrong | [A wrong list is already published](#a-wrong-list-is-already-published) |
| handle a red run or an issue of a workflow | [When something turns red](#when-something-turns-red) |
| review a scan, a correction or code | [Reviewing proposals](#reviewing-proposals) |
| answer a request to remove data | [Takedown](#takedown) |
| publish a new version of the plugin | [Release of the plugin](#release-of-the-plugin) |
| replace a key or a token | [Tokens](#tokens) |
| start in a new repository | [Setting up from scratch](#setting-up-from-scratch-a-fork-or-a-new-owner) |
| know what happens while nobody is there | [When nobody is there for a while](#when-nobody-is-there-for-a-while) |

The rules behind it are in [docs/maintainers/](README.md). Every variable and secret is in [configuration.md](configuration.md).

Nothing here needs one particular person: everything is done with admin rights on the repository and the deploy key of the feeds. Keep at least two
maintainers with admin rights, both with two-factor authentication.

## Every week

| When | What | Where |
|---|---|---|
| Monday | Review the pull request "Operators: weekly proposals from CelesTrak": [how](#the-monday-pull-request) | [Weekly operators pull request](operators-pr.md) |
| Tuesday | Check that the `cables-terrestrial-sources` run is green. Red? [A feed was refused](#a-feed-was-refused) | [Official sources](../sources/cables-terrestrial-official.md) |
| Weekly | Deliver the feeds: [which, and what to check](#the-feeds) | [Feeds](../sources/satellites.md) |
| After the results run | Read "Needs attention" on the front page of the `results` branch, then the points below | `results` branch |
| Within 7 days | Answer every pull request labelled `needs-review`: merge, close with a reason, or ask | [Contributions](contributions.md) |
| Open issues | `results-failed`, `results-approval`, `monitoring`, `position-check`: [when something turns red](#when-something-turns-red). `receiver`: answer it | Issues |
| Monthly | Fleet lists older than 30 days (marked outdated in the operators pull request): read the page again. The [feeds of the maintainers](../sources/cables-terrestrial-feeds.md#feeds-of-the-maintainers) that are due monthly. | `inputs/fleets/` |

### The Monday pull request

- **All rows are good:** merge it (squash, subject `operators: <date>`).
- **Some are not:** apply the good rows by hand, and record the rejected ones in `curated/satellites/operators-ignore.json`.

### A feed was refused

The guard refused a feed, so the `cables-terrestrial-sources` run is red.

1. Look at the source.
2. Is the change real? Run the workflow by hand with *force*, and with the source in *only*. Without *only* the source is not asked again within the week.

### The feeds

These are LyngSat, KingOfSat, the fleet lists of blocked pages, and the official sources a workflow can not read. After the delivery, check that:

- the commits `feeds: <name>: <date>` arrived on `main`;
- the `results` run they start is green.

### After the results run

The front page names what was not delivered, what is older than 14 days, what does not vote, and how many lines wait to be removed.
Then look at:

- **Proposals from receivers** (`reports/satellites.md`): a difference that one account reports, and that account is not trusted. Is it right, for example a
  transponder that moved? Do one of these:
  - wait for a second account;
  - check it at the operator, LyngSat or KingOfSat, and scan it with a trusted receiver;
  - add a correction.
- **Positions to review** (`reports/satellites.md`): [approve a real position](by-hand.md#approving-a-position).
- **Maintainers' corrections** (`reports/<kind>.md`): a correction with "no line matched", or one that all sources now agree with, can go
  ([by hand](by-hand.md#corrections)).
- **Names that are not in `names.json` yet** (`reports/<kind>.md`): add the new position or network with [the name it should have](by-hand.md#names).
- **Official terrestrial frequencies** (`reports/terrestrial.md`): information; a difference that is a mistake
  of ours becomes a correction or an issue.

## A wrong list is already published

The boxes download a wrong list until the next good run. Repair the cause, not the `results` branch: the next run would
publish the mistake again.

1. **Find the cause.** `CHANGES.md` on the `results` branch says what changed, and why every removed line left. The commits
   on `main` just before that run, and the files in `provenance/` (which source gave which value), say the rest.
   `metadata/run.json` of that run has its commit and the version of every source.
2. **Undo the cause on `main`.** Revert the commit of the scan, the feed or the code. An open list: stop reading it
   ([how, per source](../sources/takedown.md#1-stop-reading-the-source)).
3. **[Put the last good list back](#put-a-list-of-before-back).** Without it a wrong line that lost its sources stays three
   more days ([retention.md](../how-it-works/retention.md)), and the check against the previous version compares with the
   wrong list.
4. **Check `CHANGES.md` again.** The wrong lines are gone and the lost ones are back.

### Put a list of before back

The `history` branch has all four lists of every run.

1. **Find the commit.** Open [the commits of `history`](https://github.com/kevinrossnl/dvb-tuning/commits/history) and choose the last run with a good list.
   `CHANGELOG.md` on that branch says in one line what every run changed. Copy the first digits of the commit, at least 7.
2. **Start `results` by hand** with that commit in *restore*. Behind it the lists to put back: `a1b2c3d terrestrial`, or
   `a1b2c3d cables atsc`. Without a name all four go back.
3. **Look at the run.** The step "Put lists of before back" names every list.

What the run does: it makes the lists as always, but starts from the list of that commit instead of the published one.

- A line the published list had lost is back. When no source has it any more, it leaves after three days, as any line.
- A line that is only in the published list leaves at once. **Not when its sources still have it**, so repair the cause first.
- *Force* is not needed: the run compares with the list you put back.
- `CHANGES.md` compares with the list the users have. A line that left says "The maintainers put a list of before back".

You only want to look at an old file? Open the commit, then the file in `formats/enigma2/`. Do not copy it to `results` by hand:
the lists per country, the checksums and the other formats would not fit it.

## When something turns red

### A results run did not publish (issue results-failed)

Nothing was published, so the boxes keep the lists of before. Open the run named in the issue and look for the red
step:

| Red step or job | Cause | What to do | Does *force* help? |
|---|---|---|---|
| `fast-tests` | The code on `main` breaks a test. Every later run tests that code again, also after a new feed or scan | Fix or revert the code on `main` | no |
| `satellites.xml files and channel lists` | An open list could not be downloaded | Start the run again later. It stays away: weight 0 | no |
| `Feeds of official sources` | A feed in the zip file of the `cache` branch can not be read. Without it lines would leave | Start `cables-terrestrial-sources` by hand with the source in *only*, then `results` again | no |
| `Previous output` | The `results` or `history` branch can not be read, or `results` is gone | Can not be read: start the run again later. `results` is gone: publish without a previous version | yes, when `results` is gone |
| `Put lists of before back` | *restore* has no commit of the `history` branch, or a list that commit does not have | Copy the commit again ([how](#put-a-list-of-before-back)). Nothing was changed | no |
| `Combine and report` | A mistake in the generator, or an input it can not read | Revert the commit just before the run, or fix it with a test | no |
| `Is there other code than the lists on results` | The commit of the code published last is gone, for example after a rewritten history | Look at the lists of an artifact, then start the run with *approve* | no |
| `Check that enigma2 reads satellites.xml as meant` | The generator wrote a line enigma2 reads in another way | Fix the generator with a test | no |
| `Check the output` | A value that can not exist, or a satellite without transponders | [Find the source of the line](#a-list-was-refused) | no |
| `Check it as the receivers do` | A list differs too much from the previous version, or a receiver would refuse a value | [A list was refused](#a-list-was-refused) | yes for a difference, no for a value |
| `Check the files of the other formats` | A mistake in the export of a format. The experimental [Satlink file](satlink-format.md) is left out when it fails, so it stops here only when it is damaged | Fix the export with a test | no |
| `Check the published files` | A file is missing, empty or too large | Read the error in the log, fix the cause | no |
| `Check the lists of the code published last` | Never red: a warning. Its lists do not pass the checks, so `results` stays as it is | [Approve or repair the new code](#lists-of-new-code-wait-issue-results-approval) | yes for a difference, no for a value |
| `Publish on the results and history branches` | GitHub refused the push, or had an outage | Start the run again | no |

A job that is **cancelled** ran into its time limit, or somebody stopped it. Start the run again. When it happens
twice, look why the job takes longer than before.

#### A list was refused

The error in the log names the list and the reason. Download the artifact `results` of the run
(kept 30 days) and compare it with the lists of before. The files in `provenance/` in it name the sources of every line.

- A scan is the cause: revert its commit on `main`, or put the account or the receiver in `inputs/denylist.json`
  ([Blocking someone](../how-it-works/receiver-scans.md#blocking-someone)).
- A source is broken: set its weight to 0 with a repository variable ([configuration.md](configuration.md)) until it is
  repaired.
- The change is real, for example a satellite that left: start `results` by hand with *force*. Do this only when you can
  name the reason, and write it in the issue.

*Force* skips only the comparison with the previous version. It never publishes a value that can not exist, or code
with a red test.

A source GitHub can not reach has `maintainers=True` in its module: the maintainers deliver its feed. A refusal is never worked around.

Write in the issue what you did. The next run that publishes closes it.

### Lists of new code wait (issue results-approval)

New code on `main` makes other lists than the code published last ([how it works](../how-it-works/results-and-branches.md#new-code-and-results-dev)).
Nothing is broken: the boxes get the lists of the code published last.

1. **Look at the differences.** The issue has the number of lines per list. The artifact `results-dev` of the run has them line by line, in
   `approval/`. The branch `results-dev` has the whole output.
2. **They are right:** start `results` by hand on `main` with *approve*. It publishes the code of `results-dev`.
   - Did other code come on `main` since? Then it is compared again, and you look again.
   - Does the run stop because a list differs too much from the previous version? Then start it with *approve* and *force*.
3. **They are wrong:** repair or revert the code on `main`. The next run compares again.

The issue closes by itself when nothing waits any more. **The issue says that `results` stays as it is?** Then do not leave it: the
boxes get no new data until you did one of the two.

### A monitoring issue

A value of the load of the project is past its limit. [monitoring.md](monitoring.md) says per value what to do. Close the
issue when it is handled.

### A position-check issue

A position lost its active object at CelesTrak. Look at `satellites-positions.md` on the `results` branch, update
`curated/satellites/operators.json` when a satellite moved or retired (the Monday pull request often proposes it already),
and close the issue.

### Other workflows

#### receiver-uploads

- **Red on a scan:** the comment on the pull request says why. Nothing to do, unless the check itself is wrong.
- **Red on a pull request that is no scan:** expected. Review it by hand.
- **The run ends with *Startup failure*:** the policy that lets it start is gone, or names another file
  ([the Actions policy](repository-settings.md#the-actions-policy-for-receiver-uploads)).
- **"a problem on main":** the generator stops without the scan too. Every scan waits then. Repair `main`, then close and reopen the pull request of the
  scan: the check runs again.

#### satellites-operators

- **Red:** the summary of the run says which page or step. A bot protection is recorded (`fleet_access`), never worked around.
- **Its pull request has no tests:** the run of `satellites-operators` starts `tests` on the branch `operators-update` (event `workflow_dispatch`, shown
  in the checks of the pull request). Look at the step "Pull request" of that run. Start the tests by hand with Actions > tests > Run workflow on
  `operators-update`.
- **A `tests` run with event `pull_request` and "action required"** can be left alone: it skips its jobs for a branch of this repository.

#### tests on main

- **A test job is red** (`unit`, `py2`, `lint`): fix it first. Nothing else is pushed until it is green.
- **Only the `sonar` job is red** (the SonarQube Cloud analysis, [code-analysis.md](code-analysis.md)): it is advisory, no reason to stop pushing. Look
  at its log and run it again. It can be an outage of SonarQube Cloud, the token, or the settings of the project.

#### A bot protection that stays

Cloudflare or similar: never work around it. Read the page by hand into a fleet list, or ask the site for permission.

## Reviewing proposals

**A receiver pull request with `needs-review`.** The label comment says why: a big change, a new opt-in name, a position without a known satellite, or
a sixth scan in a day.

1. Look at the scan. Does it fit the region and the dish of the receiver? Are the new transponders on known satellites?
2. A new position: approve it first in `positions-allowlist.json`.
3. Merge by hand with the subject `receiver: <account>/<receiver>: transponders (#N)` and an empty body, or close it with a reason.

**The others:**

- **A correction by pull request** (`curated/<type>/corrections.json`): check the `evidence` yourself before merging; a
  correction outweighs every source.
- **A code pull request**: look for tests for the change and the conventions of [CONTRIBUTING.md](../../CONTRIBUTING.md). Look especially at changes to
  `.github/`, `scripts/checks/receiver_pr.py`, the weights in `scripts/results/compare.sh` and `curated/trusted-receivers.json`. Never run a
  workflow on a pull request with more rights than `tests.yml` has.
- **A new trusted account**: only an account of a maintainer, by hand in `curated/trusted-receivers.json`.

## Takedown

A site or a rights holder can ask that its data is no longer used or published. Follow [../sources/takedown.md](../sources/takedown.md):

1. Stop delivering its feed.
2. Take its data out of the next results run. The steps per source of the official cable and terrestrial lists are
   [there too](../sources/takedown.md#when-a-source-asks-to-stop-takedown).
3. Answer the request where it was made.
4. Say what was removed in the commit message, without the requester's details when the request was private.

Requests come only through GitHub: a public issue with the template "Removal request" (label `takedown`), or a private report (Security > Report a
vulnerability) whose title starts with "Removal request".

## Release of the plugin

1. Raise `VERSION` in `clients/common/channel_lists_update.py` and add the entry under [Changes](../plugin/releases.md#changes): it becomes
   the text of the release.
2. Run the [box checklist](../users/box-checklist.md) on OpenATV (and OpenPLi or OpenViX when at hand).
3. Commit to `main`; wait until the `tests` workflow is green on that commit.
4. Tag that commit, not simply the newest one: feeds and scans arrive on `main` all the time.
   ```
   git fetch origin main && git tag v<version> <commit> && git push origin v<version>
   ```
   The tag is `VERSION` with a `v` before it, for example `v1.0`. The `release` workflow does
   [the rest](../plugin/releases.md#what-the-workflow-does). A tag on a commit that is not on `main` publishes nothing.
5. Check the release:
   - the assets are there, and it is marked latest;
   - `sha256sum -c SHA256SUMS` passes on the downloaded assets ([../plugin/update-chain.md](../plugin/update-chain.md#checking-by-hand));
   - it installs on a box with `opkg update && opkg upgrade`.

**Never delete or replace a published release or tag**: every box takes the latest release as its feed. A fix is a new version.

**Raise `clients/common/minimum-version.json`** only when older versions write something the check or the generator can no longer use.

Whoever can push a tag can publish code that runs as root on every box ([../plugin/update-chain.md](../plugin/update-chain.md#the-code)):
keep the tag protection and two-factor authentication on, and never give the release workflow another trigger.

## Tokens

| Token | Owner | Rights | Expires | Rotate |
|---|---|---|---|---|
| The token of each workflow run (`github.token`) | GitHub | Per job, as declared in the workflow | End of the run | Nothing to do |
| The deploy key of the feeds | The maintainers | An SSH deploy key of this repository with write access (Settings > Deploy keys). The `main` ruleset lets deploy keys push to `main`; the release tags `v*` stay closed to it | Never | Once a year, and at once after a suspected leak: [how](#rotating-the-deploy-key-of-the-feeds) |
| The maintainers' own receivers | Each maintainer | Fine-grained, own fork only ([../users/tokens.md](../users/tokens.md)) | As chosen | As for any contributor |
| OAuth App "Channel Lists Update" | The repository owner | Client ID only, no client secret | Never | Only when the app is replaced: new client ID in `GITHUB_CLIENT_ID` and a plugin release |
| `SEC_USER_AGENT` (secret) | The maintainers | No token: a name and contact address | Never | When the contact changes |

**Why a deploy key for the feeds, and not a personal token of a maintainer?** A personal token of an admin passes every ruleset. It could push a release tag
`v*`, which publishes code that runs as root on the boxes. It could also overwrite the `results` branch the boxes download. A deploy key belongs to
this repository only and has no role: the rulesets let it push to `main` and nothing more.

### Rotating the deploy key of the feeds

1. Make a new key pair on a computer of a maintainer: `ssh-keygen -t ed25519 -N "" -C "feeds deploy key" -f feeds-key`.
2. Settings > Deploy keys > Add deploy key: the public half (`feeds-key.pub`), title with the date, **Allow write
   access** on.
3. Keep the private half only where the feeds are pushed from (never in a file of a repository, a log or a chat), and
   delete both files.
4. Deliver one feed and check that its commit arrived on `main`.
5. Delete the old deploy key.

### After a suspected leak

This is for any token:

1. Revoke it at once.
2. Look at the recent commits and workflow runs it could have made: Insights > the commits of `main`, and the security log of the account.
3. Revert what is not yours.
4. Make a new one.

## Setting up from scratch (a fork or a new owner)

1. Fork or transfer the repository. What names the owner: [Moving the project](moving-the-project.md).
2. Settings > Actions > General: allow actions; "Allow GitHub Actions to create and approve pull requests" on (for the
   Monday operators pull request).
3. Settings > Code security: turn on **private vulnerability reporting** ([SECURITY.md](../../SECURITY.md)).
4. Repository variables: none needed; set only what [configuration.md](configuration.md) says you want different.
5. Run the `tests` workflow by hand: green.
6. Push `main` and `cache` only: `history` names commits of `main`, so in a new repository it starts empty. Then run the `results` workflow by hand, with
   `force` while there is no `results` branch. It creates the `cache`, `results` and `history` branches. Check that `results` has the four lists in
   `formats/enigma2/`, `SHA256SUMS` and a front page without errors.
7. Run `satellites-operators` and `cables-terrestrial-sources` by hand once.
8. Put the maintainers' accounts in `curated/trusted-receivers.json`.
9. Make [the deploy key of the feeds](#rotating-the-deploy-key-of-the-feeds) and deliver the feeds.
10. Make the [labels](repository-settings.md#labels).
11. In Settings > General: untick "Allow merge commits" (squash and rebase only), and tick "Allow auto-merge", which the automatic merge of receiver scans
    uses.
12. Apply the three [rulesets](repository-settings.md#rulesets) of `.github/rulesets/` with the API: `main`, the release tags `v*` and the data branches.
    The required checks are `unit` and `lint` of `tests.yml`. Then start a `results` run by hand and check that it publishes.
13. Make [the Actions policy for `receiver-uploads`](repository-settings.md#the-actions-policy-for-receiver-uploads), or GitHub refuses to start it.
14. Have at least two maintainers.

**From then on the admins do not push to `main` directly.** A maintainer works through a pull request too: the `main` ruleset lets an admin bypass its
rules only when merging a pull request. Tools that work with a maintainer's credentials also push a branch and open a pull request.

## When nobody is there for a while

**What goes on:** the results, on the open lists and the receiver scans that pass the check. `results` runs once a day on its own, besides every push and
merged scan.

**What waits:** the feeds (the front page names them after 14 days), the `needs-review` pull requests, the Monday operators pull request, and any red run.

A second maintainer takes over with this runbook. Hand over by giving admin rights, not by sharing an account or a token.

### The 60-day rule of GitHub

In a public repository GitHub turns a scheduled workflow off when the repository had no activity for 60 days. Then the daily `results` run stops, and
with it the weekly `satellites-operators` and `cables-terrestrial-sources` runs. The published files stay, but go stale.

Do not count on the commits of the workflows themselves to prevent this. The weekly feed commits of the maintainers and merged pull requests are what keep
the repository active.

How to see that the last run is too old:

- Actions > `results`: the newest run is more than a day old, or GitHub shows "This scheduled workflow is disabled
  because there hasn't been activity in this repository for at least 60 days";
- `gh run list --workflow results.yml --limit 1 --json createdAt,conclusion` gives a date older than a day;
- the time on the front page of the `results` branch is older than a day.

To turn it on again: Actions > the workflow > **Enable workflow**, or `gh workflow enable results.yml` (the same for
`satellites-operators.yml` and `cables-terrestrial-sources.yml`), then start `results` by hand once.
