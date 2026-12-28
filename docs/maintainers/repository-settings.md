# Settings of the repository

What is set in the settings of the repository on GitHub, and why. A new repository needs all of it:
[Setting up from scratch](runbook.md#setting-up-from-scratch-a-fork-or-a-new-owner).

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

Three rulesets, kept as JSON in `.github/rulesets/` (`tests/workflows/test_rulesets.py` checks them). Apply them with the API:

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
