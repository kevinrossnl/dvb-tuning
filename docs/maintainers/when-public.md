# When the repository becomes public

Work through the checklist from top to bottom. The sections below it explain the steps.

## Checklist for the launch

### Before it is public

- [ ] A repository of its own or a transfer: [Setting up from scratch](runbook.md#setting-up-from-scratch-a-fork-or-a-new-owner)
  done (Actions settings, private vulnerability reporting, the first runs of every workflow).
- [ ] At least two maintainers with admin rights. One person alone can not cover the reviews, the feeds and the secrets.
- [ ] The labels exist (a new repository has none of them, and an issue form with a missing label opens issues without
  it): [Labels](#labels).
- [ ] No artifacts, caches or logs of runs from before the launch that hold more than the published files: Actions >
  the run > Delete workflow run, and Actions > Caches.
- [ ] [The `history` branch is empty](#the-history-starts-empty).
- [ ] `python3 scripts/checks/privacy.py` and the tests are green on the commit that goes public. When the public
  history begins with one new commit, run them in that repository too: the test overview keeps its state
  ([Recording a test](testing-register.md#a-history-that-begins-again)).

### The launch

- [ ] The first release of the plugin is made with the `release` workflow **before** the announcement
  ([Release of the plugin](runbook.md#release-of-the-plugin)): the install URL of the documentation works only then.
- [ ] A test installation from that release on a receiver, with the steps of [install.md](../users/install.md) and
  nothing else, then an update of the lists; and one uploaded scan from an account that is no maintainer, up to its
  merge.
- [ ] Set `"pre_launch": false` in `curated/launch.json` ([the pre-launch flag](#before-the-launch-the-pre-launch-flag)), in the same pull request
  that applies the rulesets, so the deviation check of `scripts/checks/previous.py` stops a big change of cables.xml
  or terrestrial.xml again.
- [ ] [The texts that say the project is not public yet](#the-texts-of-before-the-launch) are gone, in that same pull request.
- [ ] The first `results` run after that is started with *approve*, and it publishes: the code of this pull request is new code.
- [ ] [The rulesets](#rulesets) are applied.
- [ ] [The Actions policy](#the-actions-policy-for-receiver-uploads) for `receiver-uploads` is active.
- [ ] The settings at the end of this page (fork workflows, runner variables, website).
- [ ] A results run by hand publishes, and a pull request from a fork gets its checks.
- [ ] The links on the [front page of the results](https://github.com/kevinrossnl/dvb-tuning/tree/results) work without signing in: a
  country, a position, `CHANGES.md`, `history` and "open an issue".
- [ ] The project is registered with data.gv.at ("Anwendung einreichen"), as the terms of the [RTR data](../sources/terrestrial-notes.md#at-rtr-open-data) ask.
- [ ] [The weekly release of the lists](#the-weekly-release-of-the-lists) is on. Then the announcement.

## The history starts empty

The commits on `history` name commits of `main`. In a repository that begins with one new commit those do not exist. So `history` starts empty,
and the first public run is its first version.

1. **A new repository:** push `main` and `cache` (when each source was last asked), and not `results` and `history`.
   **The same repository:** delete the branch `history`. Do this before the rulesets are applied: they refuse it.
2. Start `results` by hand, with `force` when there is no `results` branch yet. It makes the branches again.
3. Look at `history`: one commit, with the four lists, `metadata/run.json`, `CHANGELOG.md` and `changelog/`.

The charts of the website begin on that day.

## The weekly release of the lists

Set the repository variable `RESULTS_VERSIONS` to `true`, after the first release of the plugin. The steps and the check are in
[Weekly releases of the lists](releases.md#weekly-releases-of-the-lists). Without a release of the plugin the run gives a warning and makes none.

## The texts of before the launch

While `pre_launch` is true, the user pages and the clients may say that the project is not public yet. After it, `test_public_texts.py` refuses
such a text in `docs/users/`, `docs/plugin/` and `clients/`, and names each line.

1. Set `"pre_launch": false` and run `python3 -m pytest tests/workflows/test_public_texts.py`.
2. Change every line it names: in the docs, and in the code of the plugin and the clients for Neutrino, TVHeadend and VDR.
3. Update the translations after a change of a text in the plugin ([languages.md](../plugin/languages.md)).
4. Make the pictures `link-github.png`, `self-test.png` and `report-qr.png` in `docs/users/images/` again: they show the screens of before.
5. Look in the maintainers' pages for sentences with "becomes public", such as those about `RUNNER`: the test does not read them.

## Labels

Every label the issue forms, the workflows and the scripts use (`tests/workflows/test_labels.py` keeps the list
complete). `--force` changes a label that exists already to this colour and description:

```sh
gh label create data --force -R <owner>/<repo> --color 1D76DB --description "A transponder, satellite, provider or network is missing or wrong"
gh label create monitoring --force -R <owner>/<repo> --color BFD4F2 --description "Load of the project past a threshold"
gh label create needs-review --force -R <owner>/<repo> --color FBCA04 --description "A maintainer reviews this pull request"
gh label create position-check --force -R <owner>/<repo> --color C5DEF5 --description "A position lost its active object"
gh label create receiver --force -R <owner>/<repo> --color 0E8A16 --description "A problem with the plugin on a receiver"
gh label create results-approval --force -R <owner>/<repo> --color FBCA04 --description "Lists of new code wait for an approval"
gh label create results-failed --force -R <owner>/<repo> --color D93F0B --description "A results run did not publish"
gh label create takedown --force -R <owner>/<repo> --color B60205 --description "A source asks for its data to be removed"
gh label create "test report" --force -R <owner>/<repo> --color C2E0C6 --description "A test on a receiver, image, tuner or program"
```

## Before the launch: the pre-launch flag

While nothing is live, `curated/launch.json` has
`"pre_launch": true`. `scripts/checks/previous.py` then publishes a cables.xml or terrestrial.xml with many providers
or regions gone (also per country) or far fewer transponders with a warning ("published anyway because the project is
not public yet") instead of refusing it, so an intended change of the regions needs no forced run. What receivers
refuse, mass value changes and every check of satellites.xml still stop a run. **At the launch it must be
switched off again** (`"pre_launch": false`): from then on boxes have chosen regions, and a run that loses regions
must be checked and forced by hand (`tests/generator/test_checks.py` keeps the flag and this note together).

The same flag lets the lists of new code through without an [approval](../how-it-works/results-and-branches.md#new-code-and-results-dev):
the comparison runs, and the summary of the run shows what differs. From the launch on such lists wait on `results-dev`.

## The Actions policy for receiver-uploads

GitHub blocks the event `pull_request_target` in public repositories, unless a policy allows it. `receiver-uploads` needs that event to check
and merge the scans. Without the policy every run of it ends with *Startup failure*, and no scan is checked.

Settings > Actions > Policies > New policy:

| Field | Value |
|---|---|
| Name | `receiver-uploads` |
| Enforcement status | Active |
| Target workflows | include by pattern: `.github/workflows/receiver-uploads.yml`, and nothing else |
| Restrict events | only `pull_request_target` and `workflow_run` |

The workflow runs no code of a pull request, so this is safe for this one workflow. Never allow the event for all workflows. **Rename the
workflow file, or give it another event?** Change the policy too.

## Rulesets

Three rulesets, kept as JSON in `.github/rulesets/` (`tests/workflows/test_rulesets.py` checks them). Apply them with the API
once the repository is public (rulesets are not available for a private repository on the free plan):

```sh
gh api -X POST repos/<owner>/<repo>/rulesets --input .github/rulesets/main.json
gh api -X POST repos/<owner>/<repo>/rulesets --input .github/rulesets/release-tags.json
gh api -X POST repos/<owner>/<repo>/rulesets --input .github/rulesets/data-branches.json
gh api repos/<owner>/<repo>/rulesets   # check: all three "active"; Settings > Rules shows the bypass list of each
gh workflow run results.yml -R <owner>/<repo>   # then check that this run publishes on results and history
```

To change one later: `gh api -X PUT repos/<owner>/<repo>/rulesets/<id> --input <file>` (the id is in the list of `gh api repos/<owner>/<repo>/rulesets`).

`.github/rulesets/main.json`, on the default branch:

- changes only through pull requests, with **0 approvals**;
- **required status checks**: the jobs `unit` (each Python version of its matrix: `unit (3.12, ubuntu-latest)`,
  `unit (3.9, ubuntu-24.04)`, `unit (3.14, ubuntu-latest)`) and `lint` (pyflakes, actionlint and the privacy check) of
  `tests.yml`, set by GitHub Actions only (`integration_id` 15368). **Not strict**: a pull request does not have to be
  up to date with `main` first ("require branches to be up to date" off), so receiver scans and other pull requests do
  not have to be rebased one after the other. Only checks that always run are required: `tests.yml` runs on every
  pull request, from a fork or from a branch of this repository, needs no secret, and skips none of its jobs on a pull
  request (a skipped job counts as a passed check). A push runs `tests.yml` on `main` only, so a branch with a pull
  request is tested once. `tests/workflows/test_rulesets.py` checks that the names in the ruleset are those of the
  matrix: when the matrix changes, change `main.json` and the applied ruleset with it, or the old name waits forever.
  The tests themselves run in the jobs `part`, which are not required: `unit` always runs after them and is red when a
  part is red or missing, so the number of parts can change without a change of the ruleset;
- no force pushes and no deletion of `main`;
- **signed commits are not required** (no `required_signatures`): a contributor's commit, the squash merge of a
  receiver scan by the workflow and a feed commit must all get in. The maintainers still sign their commits where
  they can;
- merge methods **squash** and **rebase** only, no merge commits: after a merge commit on `main` a receiver
  pull request could undo files of other people (the receiver check refuses such a head already); with a linear
  `main` it cannot arise. Also untick "Allow merge commits" in Settings > General > Pull Requests, so the button is
  not offered either;
- bypass: the role **Repository admin** only for pull requests (`bypass_mode` `pull_request`, "For pull requests
  only"), and **deploy keys** (always), so the feed commits, pushed with a deploy key with write access, go
  straight to `main`. Never use a personal token of an admin for that: such a token passes every ruleset, including
  the release tags and the data branches.

**The admins do not push to `main`**: also a maintainer works through a pull request, like every contributor. A
direct push is refused, also with an admin token, so a leaked token or a tool that runs with a maintainer's
credentials cannot change `main` unseen either. The bypass for pull requests is for an emergency only: an admin may
merge a pull request whose required check hangs or is wrong (GitHub offers "Merge without waiting for requirements to
be met"); it always leaves a pull request behind. Removing the admin bypass altogether would leave no way out when a
check can not pass (for instance a runner image that is gone) other than changing the ruleset. Automated tools that
work for a maintainer push a branch and open a pull request too, once the rulesets are applied.

No code analysis (SonarQube Cloud, CodeRabbit) is required: its findings are reviewed, they do not block a merge.
There is deliberately no required status check `receiver-uploads / check`: the receiver-uploads workflow runs on
`pull_request_target`, which hangs its check on the newest commit of `main`, not on the head of the pull request, and
it only runs for pull requests from forks. The check would never appear on the pull request and every other pull
request would wait forever. For a first-time contributor `tests.yml` waits for a maintainer's approval (Settings >
Actions > "Approval for running fork pull request workflows"); until then the required checks are "expected" and the
pull request can not be merged.

**Automatic merge of receiver scans:** the merge job of receiver-uploads does not merge itself: it turns on GitHub's
auto-merge for the pull request (squash, only the head commit the check passed), and GitHub merges it once `unit` and
`lint` passed (at once when the pull request is already mergeable). Turn on **"Allow auto-merge"** in Settings >
General > Pull Requests, or turning it on fails and nothing is merged. No job waits for the merge.
When the tests of the pull request end, the job `start` starts `tests` and `results` on `main`, also after a maintainer approved the
runs of a first-time contributor. Between turning on
auto-merge and the merge the receiver's files on `main` can change (a second pull request of the same receiver);
when they changed the same lines, GitHub reports a conflict and does not merge.

`.github/rulesets/release-tags.json`, on the tags `v*` (they start the `release` workflow, which publishes the
package the boxes install as root): only the role **Repository admin** may create, move or delete them. A
collaborator with write access can still push branches and open pull requests, but can not publish a release; the
deploy key of the feeds can not either (it is deliberately not a bypass actor here), and no release needs an approval
beyond that. The tags `lists-*` of the weekly releases are made by the results workflow itself (the workflow token)
and are not in this ruleset; protecting them as well needs the GitHub Actions app as an extra bypass actor.

`.github/rulesets/data-branches.json`, on the branches `results`, `results-dev`, `history` and `cache` (the boxes download
`satellites.xml` and `SHA256SUMS` from `results`): nobody may delete them, except the role **Repository admin**. Creating and pushing
stay open for everybody with write access. The workflows push there with the workflow token
(`scripts/common/publish_branch.sh` rebuilds `results`, `results-dev` and `cache` with a force push), and a repository of a
personal account can not name GitHub Actions as a bypass actor: the API answers "Actor GitHub Actions integration must be part of the
ruleset source or owner organization". So give write access to maintainers only: a collaborator, a leaked token of such an account or
the deploy key of the feeds can change the published files. `tests/workflows/test_rulesets.py` checks that every job that writes these
branches pushes with the workflow token only.

**Residual risk of the deploy key (accepted).** The deploy key may push to `main` without a pull request. Who has the
key can therefore change code and workflows on `main`, and through them reach the next release:
the next release tag an admin makes on `main` publishes that code. The key, and any workflow on `main`, can also write `results`,
`history` and `cache`. The rulesets keep the key from the release tags, not the code it brings in.
This is accepted: the key is used for the push of the feeds only, and only the maintainers can reach it.

Feed commits only change files under `inputs/feeds/`. Before making a release tag, look at what changed on `main`
since the previous tag outside pull requests, for instance with
`git log --no-merges --format='%h %cn %s' <previous tag>..origin/main` (squash merges of pull requests have the
committer `GitHub`), and check that every other commit is a feed commit that only touches `inputs/feeds/`
(`git show --stat <commit>`). Rotate the key at once
([Tokens](runbook.md#tokens)) if anything else turns up.

The role ID 5 in `bypass_actors` is Repository admin (2 is Maintain, 4 is Write); check it in the settings page after
applying. `DeployKey` has no ID (`null`); 15368, in the required checks of `main`, is the GitHub Actions app.

Then turn "Run workflows from fork pull requests" for private repositories off again; public repositories do not need it.
Delete the repository variables `RUNNER` and `PUBLISH_RUNNER` and remove the self-hosted runner of this repository
([Self-hosted runner](self-hosted-runner.md)). Switch the website on ([Website](website.md#website)).
