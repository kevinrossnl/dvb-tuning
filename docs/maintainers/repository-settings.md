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

The role ID 5 in `bypass_actors` is Repository admin (2 is Maintain, 4 is Write). Check it in the settings page after applying. `DeployKey` has no
ID (`null`). 15368, in the required checks of `main`, is the GitHub Actions app.

### The default branch

`.github/rulesets/main.json`:

| Rule | Setting |
|---|---|
| Changes | only through pull requests, with **0 approvals** |
| **Required status checks** | the jobs `unit` and `lint` of `tests.yml`: [more](#required-checks) |
| Force pushes, and deletion of `main` | not allowed |
| Signatures | **signed commits are not required** (no `required_signatures`): a contributor's commit, the squash merge of a receiver scan by the workflow and a feed commit must all get in. The maintainers still sign their commits where they can |
| Merge methods | **squash** and **rebase** only, no merge commits |
| Bypass | the role **Repository admin** only for pull requests, and **deploy keys** always: [more](#who-may-bypass) |

**No merge commits.** After a merge commit on `main` a receiver pull request could undo files of other people. The receiver check refuses such a
head already; with a linear `main` it can not arise. Also untick "Allow merge commits" in Settings > General > Pull Requests, so that the button
is not offered either.

#### Required checks

- **`unit`**, once for each Python version of its matrix: `unit (3.12, ubuntu-latest)`, `unit (3.9, ubuntu-24.04)` and
  `unit (3.14, ubuntu-latest)`.
- **`lint`**: pyflakes, actionlint and the privacy check.

Only GitHub Actions can set them (`integration_id` 15368).

**Not strict.** "Require branches to be up to date" is off: a pull request does not have to be up to date with `main` first. So receiver scans and
other pull requests do not have to be rebased one after the other.

**Only checks that always run are required.** `tests.yml` runs on every pull request, from a fork or from a branch of this repository. It needs no
secret, and skips none of its jobs on a pull request: a skipped job counts as a passed check. A push runs `tests.yml` on `main` only, so a branch
with a pull request is tested once.

**When the matrix changes**, change `main.json` and the applied ruleset with it, or the old name waits forever.
`tests/workflows/test_rulesets.py` checks that the names in the ruleset are those of the matrix.

**The jobs `part`** run the tests themselves and are not required. `unit` always runs after them, and is red when a part is red or missing. So the
number of parts can change without a change of the ruleset.

**First-time contributors.** `tests.yml` waits for the approval of a maintainer (Settings > Actions > "Approval for running fork pull request
workflows"). Until then the required checks are "expected" and the pull request can not be merged.

**What is not required:**

- Code analysis (SonarQube Cloud, CodeRabbit): its findings are reviewed, they do not block a merge.
- There is deliberately no required status check `receiver-uploads / check`. That workflow runs on `pull_request_target`, which hangs its check on the
  newest commit of `main` and not on the head of the pull request. It also only runs for pull requests from forks. The check would never appear
  on the pull request, and every other pull request would wait forever.

#### Who may bypass

| Who | When | For |
|---|---|---|
| The role **Repository admin** | only for pull requests: `bypass_mode` `pull_request`, "For pull requests only" | an emergency |
| **Deploy keys** | always | the feed commits, pushed with a deploy key with write access, go straight to `main` |

Never use a personal token of an admin for the feeds. Such a token passes every ruleset, including the release tags and the data branches.

**The admins do not push to `main`**: a maintainer works through a pull request too, like every contributor. A direct push is refused, also with an
admin token. So a leaked token, or a tool that runs with the credentials of a maintainer, can not change `main` unseen either.

**The emergency.** An admin may merge a pull request whose required check hangs or is wrong: GitHub offers "Merge without waiting for
requirements to be met". It always leaves a pull request behind. Without this bypass the only way out would be to change the ruleset, for instance
when a runner image is gone and a check can not pass.

**Automated tools** that work for a maintainer push a branch and open a pull request too, once the rulesets are applied.

#### Automatic merge of receiver scans

Turn on **"Allow auto-merge"** in Settings > General > Pull Requests. Without it the merge job can not turn on the auto-merge of a scan, and nothing is merged.

1. The merge job of `receiver-uploads` does not merge itself. It turns on the auto-merge of GitHub for the pull request: squash, and only the head
   commit the check passed.
2. GitHub merges it once `unit` and `lint` passed, or at once when the pull request is already mergeable. No job waits for the merge.
3. When the tests of the pull request end, the job `start` starts `tests` and `results` on `main`. It also does that after a maintainer approved the
   runs of a first-time contributor.

Between step 1 and the merge the files of the receiver on `main` can change, by a second pull request of the same receiver. When both changed the
same lines, GitHub reports a conflict and does not merge.

### The release tags

`.github/rulesets/release-tags.json`, on the tags `v*`. They start the `release` workflow, which publishes the package the boxes install as root.

- Only the role **Repository admin** may create, move or delete them. No release needs an approval beyond that.
- A collaborator with write access can still push branches and open pull requests, but can not publish a release.
- The deploy key of the feeds can not publish one either: it is deliberately not a bypass actor here.
- The tags `lists-*` of the weekly releases are not in this ruleset. The results workflow makes them itself, with the workflow token. To protect them
  as well, the GitHub Actions app has to be an extra bypass actor.

### The data branches

`.github/rulesets/data-branches.json`, on the branches `results`, `results-dev`, `history` and `cache`. The boxes download `satellites.xml` and
`SHA256SUMS` from `results`.

- Nobody may delete them, except the role **Repository admin**.
- Creating and pushing stay open for everybody with write access. The workflows push there with the workflow token, and
  `scripts/common/publish_branch.sh` rebuilds `results`, `results-dev` and `cache` with a force push.
- A stricter rule is not possible: a repository of a personal account can not name GitHub Actions as a bypass actor. The API answers "Actor GitHub
  Actions integration must be part of the ruleset source or owner organization".

**So give write access to maintainers only.** A collaborator, a leaked token of such an account or the deploy key of the feeds can change the published
files. `tests/workflows/test_rulesets.py` checks that every job that writes these branches pushes with the workflow token only.

### The deploy key

**Residual risk of the deploy key (accepted).** The deploy key may push to `main` without a pull request. Who has the key can therefore change code and
workflows on `main`, and through them reach the next release: the next release tag an admin makes on `main` publishes that code. The key, and any
workflow on `main`, can also write `results`, `history` and `cache`. The rulesets keep the key from the release tags, not the code it brings in.

This is accepted: the key is used for the push of the feeds only, and only the maintainers can reach it.

Feed commits only change files under `inputs/feeds/`. So before you make a release tag, look at what came on `main` outside pull requests:

1. List the commits since the previous tag. Squash merges of pull requests have the committer `GitHub`:
   `git log --no-merges --format='%h %cn %s' <previous tag>..origin/main`
2. Check that every other commit is a feed commit that only touches `inputs/feeds/`: `git show --stat <commit>`
3. Does anything else turn up? Rotate the key at once ([Tokens](runbook.md#tokens)).
