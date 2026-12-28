# Configuration: variables and secrets

Every setting of this repository in one place: the repository variables and secrets (Settings > Secrets and variables
> Actions), the environment variables the scripts and the generator read, the ones the workflows set for themselves,
and those of the receiver side. `tests/workflows/test_configuration.py` collects the names from the code (the workflows,
`scripts/`, `dvbgen/` and `clients/`) and fails when one is missing here, or when a row names a variable that is no
longer used: add the row in the same commit as the variable.

The comment heads of `scripts/results/compare.sh` and of the workflows say how each value is used in detail; this page is the
overview.

## Repository variables and secrets

Set them in Settings > Secrets and variables > Actions. Without a value the default applies: a fresh fork or a moved
repository works without setting anything.

| Name | Kind | Where | Default | What it does |
|---|---|---|---|---|
| `SETTINGS_WEIGHT_OPENPLI_COMMUNITY` | variable | results.yml → compare.sh | `1.5` | Weight of the HansSettings channel list (CC BY-NC 4.0); 0 leaves it out. |
| `REMOVE_AFTER_DAYS` | variable | results.yml → compare.sh, satellites/keep_missing.py | `3` | A line no longer supported by enough sources leaves the output after this many different days in a row. |
| `RESULTS_SERVICES` | variable | results.yml → compare.sh | `auto` | `off` (or `0`, `false`, `no`) writes no `services/` folder; the transponder output stays the same. |
| `RESULTS_CABLE_TERRESTRIAL` | variable | results.yml (steps and compare.sh) | `auto` | `off` switches `cables.xml` and `terrestrial.xml` off; the satellite output stays the same. |
| `CABLES_TERRESTRIAL_FEEDS_VOTE` | variable | results.yml → dvbgen/official/vote.py | `off` | `on` lets the feeds of official cable and terrestrial sources vote; off they are only in `reports/sources.md`. |
| `COMPLETE_FEED_MAX_AGE_DAYS` | variable | results.yml, receiver-uploads.yml → dvbgen/official/complete.py | `45` | A complete official terrestrial list makes the lines that only the open lists give in its regions unconfirmed only while it was read at most this many days ago (45: the maintainers deliver some lists monthly). An older list removes nothing. |
| `RESULTS_VERSIONS` | variable | results.yml | off | `true` publishes one release `lists-<YYYY-MM-DD>` per week when a list changed. Switch it on at the launch, after the first release of the plugin ([docs/maintainers/releases.md](releases.md#weekly-releases-of-the-lists)). |
| `RUNNER` | variable | runs-on of every job without write rights or credentials, the pull_request runs of tests.yml included (those only while the repository is private) | empty: GitHub's runners (`ubuntu-latest`) | `self-hosted`: the jobs run on the maintainers' self-hosted runner (labels `self-hosted`, `linux`, `x64`: every self-hosted runner of the repository with these three can get the jobs; [docs/maintainers/self-hosted-runner.md](self-hosted-runner.md)). Jobs that read a fork (the pull_request runs of tests.yml, the receiver-uploads jobs) use it only while the repository is private; a public repository runs them on GitHub's runners. Never set `RUNNER` or `PUBLISH_RUNNER` in a public repository. |
| `PUBLISH_RUNNER` | variable | runs-on of the jobs that can write (a write permission of the workflow token) or hold a credential: `build` (holds `NBTC_API_TOKEN`) and `save` (cables-terrestrial-sources), `release`, `save-cache`, `publish`, `publish-dev` and `report-failure` (results), `pull-request` (satellites-operators), `sonar` (tests, holds `SONAR_TOKEN`), `deploy` (site, only with `PAGES_ENABLED`), `check` and `merge` (receiver-uploads, only while the repository is private) | empty: GitHub's runners (`ubuntu-latest`) | `self-hosted`: these jobs run on the maintainers' self-hosted runner as well, while GitHub's minutes are used up. Remove it as soon as there are minutes again: the jobs with write rights go back to GitHub's runners, the others stay on `RUNNER`. Never set `RUNNER` or `PUBLISH_RUNNER` in a public repository. |
| `TEST_WORKERS` | variable | tests.yml (`part`), results.yml (`fast-tests`), release.yml | `6` | The most pytest-xdist workers of one test job (`-n auto --maxprocesses`): one per core of the runner, never more than this. 6 fills a host of 24 cores shared by four self-hosted runners; GitHub's runners have fewer cores and get one worker per core. `1` runs the tests one after the other in one worker. |
| `PAGES_ENABLED` | variable | site.yml, job `deploy` | off | `true` publishes the website on GitHub Pages after every build on `main`, in a public repository only. First choose "GitHub Actions" in Settings > Pages ([website.md](website.md#website)). |
| `SITE_URL` | variable | site.yml → dvbgen/site.py | empty: `https://<owner>.github.io/<name>/` | The public address of the website, used only for the absolute links and ids of the Atom feeds; the pages link relatively and work at any address ([website.md](website.md)). |
| `SEC_USER_AGENT` | secret (not a variable: its value would show in the logs) | satellites-operators.yml → satellites/sec_fleets.py | the project's User-Agent with the URL of the run | `<name> <contact e-mail>` for the requests to the SEC, only needed when the SEC refuses the default. A secret, so the address is masked in the logs. |
| `NBTC_API_TOKEN` | secret | cables-terrestrial-sources.yml, step "Download the official lists" → dvbgen/official/feeds.py | empty: the source `th-nbtc` waits for its key, nothing fails | The key for the open data of the Thai regulator, from the [manual](../sources/cables-terrestrial-overseas.md#th-the-open-data-of-nbtc) of the interface. Only in the body of the one request a week, never in a URL or the log. |
| `SONAR_TOKEN` | secret | tests.yml, job `sonar` → the SonarQube Cloud analysis ([code-analysis.md](code-analysis.md)) | empty: no analysis, the run stays green | A token of SonarQube Cloud (My Account > Security) of an account of the organisation of the project. |

No other secrets are needed (`SONAR_TOKEN` only for the code analysis, `NBTC_API_TOKEN` only for Thailand): the workflows use the token GitHub gives every run (`github.token`, as `GH_TOKEN`), with
the permissions each job declares. That includes the tests of the weekly operators pull request: a push with this token
starts no workflows, so `satellites-operators.yml` starts `tests.yml` on its bot branch itself with `workflow_dispatch`
(`actions: write` in its job `pull-request` only); no personal or app token is stored for it. The maintainers push feeds and fleet lists with a deploy key of this repository, outside the
workflows ([runbook.md](runbook.md#tokens)).

## Environment of the scripts (by hand or in tests)

Read by the scripts, not set by a repository variable. Useful when running a step by hand.

| Name | Where | Default | What it does |
|---|---|---|---|
| `SETTINGS_WEIGHT_<MAKER>` | compare.sh | `0` | Weight of the channel list of another maker (name in capitals, `-` as `_`); only with a licence or the maker's permission. |
| `CACHE_BRANCH` | fetch_cache.sh, save_cache.sh | `cache` | The branch with the derived data of the runs (position reference, feeds, operators state); the downloaded files are in the GitHub Actions cache, not in a branch. |
| `LAUNCH_FILE` | checks/previous.py, results/approval.py | `curated/launch.json` | Another launch file (tests: the checks as after the launch). With `"pre_launch": true` a cables.xml or terrestrial.xml with many providers or regions gone is published with a warning instead of refused ([when-public.md](when-public.md)). |
| `HISTORY_FILES` | results.yml, job `publish` | the lists, `run.json` and the changes | The files of a run that the `history` branch keeps, by their path on `results`. The only list of them. |
| `DVBGEN_RUN_INFO` | compare.sh, `dvbgen/run_info.py` | set by compare.sh | The `run.json` of the run that is being made: every process takes the time and the commit from it. |
| `DVBGEN_CODE` | published_code.sh → `dvbgen/run_info.py` | empty: the commit of the checkout | The commit of the generator, when it is older than the data because newer code waits for an approval (`code` in `run.json`). |
| `DVBGEN_REPORT_PAGES` | compare.sh, `dvbgen/report_pages.py` | set by compare.sh | The folder where the rows of the report pages wait until every row is there. |
| `PUBLISH_REPLACE` | publish_branch.sh | empty | Folders of the branch replaced as a whole (the results workflow: every folder it publishes, such as `formats` and `metadata`). |
| `GH_TOKEN` | git_read_auth.sh, monitor.py, satellites/position_issues.py; every workflow that calls `gh` | empty | The token of the run (`github.token`). Scripts give it to git or the API in a header for one step only; without it they read what is public and open no issues. |

## Set by the workflows for their own steps

Workflow plumbing: values of the event passed to a script through the environment instead of being pasted into it
(`tests/workflows/test_workflows.py`). Not settings; listed so that a new one is a conscious choice.

| Name | Workflow | What it holds |
|---|---|---|
| `ONLY` | cables-terrestrial-sources.yml | The input *only*: the sources to ask now, also when they were asked this week ([How often a source is asked](../sources/cables-terrestrial-rules.md#how-often-a-source-is-asked)). |
| `FORCE` | results.yml, cables-terrestrial-sources.yml | `--force` when the run was started by hand with *force* (publish or keep a feed although the guard refuses). |
| `APPROVE` | results.yml | `--approve` when the run was started by hand with *approve* ([runbook.md](runbook.md#lists-of-new-code-wait-issue-results-approval)). |
| `PUBLISHED` | results.yml | The commit whose code made the published lists, when `main` has other code. |
| `RESTORE` | results.yml | The commit of the `history` branch, and the lists, of a run started by hand with *restore* ([runbook.md](runbook.md#put-a-list-of-before-back)). |
| `REPO` | receiver-uploads.yml, release.yml, results.yml, site.yml | `github.repository`. |
| `RUN_URL` | results.yml, receiver-uploads.yml | The URL of the run, for the `results-failed` and `results-approval` issues and for the comment on a scan that stops the generator. |
| `DOCS` | receiver-uploads.yml | The page that explains how scans count, for the comment after a merge. |
| `NUMBER`, `HEAD_SHA`, `BASE`, `AUTHOR`, `AUTHOR_ID` | receiver-uploads.yml | Number, head commit, base branch, author (login) and author's GitHub account id of the receiver pull request. |
| `NAME`, `WHAT` | receiver-uploads.yml | Receiver and kind of contribution, from the check job, for the commit subject of the merge. |
| `BASE_SHA` | receiver-uploads.yml | The commit of main the check compared with: the merge job does not merge when the receiver's files changed on main since. |
| `HEAD_OWNER`, `HEAD_BRANCH` | receiver-uploads.yml | Owner of the fork and branch whose tests ended: the job `start` finds the pull request with them. |
| `TRIES`, `PAUSE` | receiver-uploads.yml | How often and how many seconds apart the job `start` asks whether GitHub's auto-merge has merged the pull request after its tests ended (6 x 10 s); a scan that is merged later is published by the daily results run. |
| `NEEDS_EXTRA_MODULES` | tests.yml (`part`) | `1` in the Python 3.12 jobs, which install `requirements-tests-extra.txt` (twisted, opencv) and Lua 5.2: the tests that need them fail instead of skip when one is missing. |
| `PYTEST_ADDOPTS`, `COVERAGE_CORE`, `COVERAGE_DIR` | tests.yml (`part`) | The coverage options of pytest and the way coverage.py measures (`sysmon`, the fast one) in the Python 3.14 jobs (empty in the 3.9 and 3.12 jobs), and the folder where every process, also a subprocess of a test, writes its coverage data (`.coveragerc`). |
| `PART`, `RESULT` | tests.yml (`part`, `unit`), results.yml (`fast-tests`) | Which part of the tests a job runs (`tests/split_tests.py`), and how the jobs `part` ended, for the job `unit`. |
| `SONAR_CONFIGURED` | tests.yml (`sonar`) | Whether the secret `SONAR_TOKEN` is set (`true`/`false`, never the token; [code-analysis.md](code-analysis.md)). |
| `GIT_NO_LAZY_FETCH` | receiver-uploads.yml | `1`: git never fetches objects of the pull request on its own. |
| `BRANCH`, `RESULT` | satellites-operators.yml | The bot branch `operators-update` and the outcome of the proposal job. |
| `PLAYWRIGHT_VERSION` | satellites-operators.yml | Version of Playwright for the fleet pages that need a browser: the cache key of the browser, equal to the version in `requirements-playwright.txt` (installed from there with hashes). |
| `TAG`, `FEED_REPO` | release.yml | The tag of the release; the repository written into the opkg feed of the package. |
| `VERSION`, `SHA256` | tests.yml | Version and checksum of the actionlint download of the lint job. |

## Set by GitHub

| Name | Where | What it holds |
|---|---|---|
| `GITHUB_ACTIONS` | checks/previous.py, satellites/check_output.py, cables-terrestrial/check_output.py, satellites/sec_fleets.py | `true` in a workflow: annotations instead of plain lines. |
| `GITHUB_REPOSITORY`, `GITHUB_SERVER_URL`, `GITHUB_RUN_ID` | satellites/sec_fleets.py | The default User-Agent for the SEC (repository and URL of the run). |
| `GITHUB_REPOSITORY`, `GITHUB_SERVER_URL`, `GITHUB_RUN_ID`, `GITHUB_REF_NAME` | `dvbgen/run_info.py` | The links to the commit and the run on the pages of the `results` branch, and whether the run was on main. |
| `GITHUB_TOKEN`, `GITHUB_API_URL`, `GITHUB_REPOSITORY`, `GITHUB_RUN_ID` | checks/coverage_baseline.py (tests.yml, `unit`) | The token of the run (`actions: read`; set as `GITHUB_TOKEN` by the step), the API and the run itself: the artifact `coverage-total` of the newest passed main run, the baseline of the code coverage. |
| `GITHUB_SHA` | checks/coverage_summary.py (`--save-total`) | The commit of a main run, saved with its coverage total. |

## Receiver side

| Name | Where | Default | What it does |
|---|---|---|---|
| `CHANNELLISTSUPDATE_LOCK`, `CHANNELLISTSUPDATE_RUN` | clients/common/channel_lists_update.py | the lock file and run folder of the box | Tests only: put the lock and the run state in a temporary folder. |
| `SATUPD_ROOT` | clients/shell/channel-lists-update.sh | empty | Prefix of every path (tests: a fake file system). |
| `SATUPD_CONF` | clients/shell/channel-lists-update.sh | `/etc/channel-lists-update.conf` | The settings file of the update-only script (`URL=`, `LISTS=`, `DIR=`, the lists per country and position `POSITIONS=`, `COUNTRIES=`, ...; [clients/shell/README.md](../../clients/shell/README.md#settings-file)). |
| `SATUPD_LOG` | clients/shell/channel-lists-update.sh | `/tmp/channel-lists-update.log` | Its log (last 500 lines). |
| `SATUPD_TMP`, `TMPDIR` | clients/shell/channel-lists-update.sh | `/tmp` | Where the download lands first (RAM), never straight on the flash, and the lock of a run. |
| `SATUPD_DOWNLOADER` | clients/shell/channel-lists-update.sh | curl when installed | `curl` or `wget`. |
| `SATUPD_CA` | clients/shell/lists-common.sh (all shell clients) | the first of `/etc/ssl/certs/ca-certificates.crt`, `/etc/pki/tls/certs/ca-bundle.crt`, `/etc/ssl/cert.pem` | The CA bundle given to curl (`--cacert`) and GNU wget (`--ca-certificate`); `none`: the default store of the downloader only. NI and Tango's Neutrino have the bundle but no default store curl finds (curl error 60). |
| `SATUPD_DL_TIMEOUT` | clients/shell/lists-common.sh (all shell clients) | `150` | Upper bound in seconds on one download with wget, enforced with `timeout` where the image has it (GNU wget also tries once: `--tries=1`); curl has its own `--max-time 120`. |
| `SATUPD_CRONTAB` | clients/shell/channel-lists-update.sh | `crontab` | The crontab command (tests). |
| `SATUPD_NIM` | clients/shell/channel-lists-update.sh | `/proc/bus/nim_sockets` | Where it reads the tuners of the box (which lists `auto` handles). |
| `SATUPD_LIB` | clients/shell/channel-lists-update.sh | `lists-common.sh` next to the script | The shared shell functions (only from a clone: the release file has them inside). |
| `SATUPD_SETTINGS` | clients/shell/channel-lists-update.sh | `/etc/enigma2/settings` | enigma2's settings: the regions, providers and positions set in the tuners (the lists per country and position, `auto`). |
| `SATUPD_TUNERS` | clients/shell/channel-lists-update.sh | `/etc/enigma2/channellistsupdate/tuners` | The tuners file of the plugin and the lite plugin (the positions for `-p auto`). |
| `SATUPD_MEMINFO`, `SATUPD_ARCH` | clients/shell/channel-lists-update.sh | `/proc/meminfo`, `uname -m` | Tests only: the memory and the processor that decide the default of the satellite list (weak box). |
| `SATUPD_GUI` | clients/shell/channel-lists-update.sh | `pidof enigma2` | Tests only: `yes` or `no` instead of looking whether enigma2 runs (then its settings are left alone). |
| `SATUPD_ROOT`, `SATUPD_TMP`, `SATUPD_DOWNLOADER`, `SATUPD_CRONTAB` | clients/neutrino/channel-lists-update-neutrino.sh | as for `channel-lists-update.sh` | The same for the Neutrino client. |
| `SATUPD_CONF` | clients/neutrino/channel-lists-update-neutrino.sh | `/var/tuxbox/config/channel-lists-update-neutrino.conf` | Its settings file ([docs/users/neutrino.md](../users/neutrino.md#settings-file)). |
| `SATUPD_LOG` | clients/neutrino/channel-lists-update-neutrino.sh | `/tmp/channel-lists-update-neutrino.log` | Its log (last 500 lines). |
| `SATUPD_LIB` | clients/neutrino/channel-lists-update-neutrino.sh | `lists-common.sh` next to the script, else `../shell/` | The shared shell functions it sources. |
| `SATUPD_ROOT`, `SATUPD_TMP`, `SATUPD_DOWNLOADER`, `SATUPD_LIB` | clients/vdr/channel-lists-update-vdr.sh | as for `channel-lists-update.sh` | The same for the VDR client. |
| `TVH_URL` | clients/tvheadend/channel_lists_update_tvheadend.py | `http://localhost:9981` | TVHeadend's web address (option `--tvh`). |
| `TVH_USER` | clients/tvheadend/channel_lists_update_tvheadend.py | empty (no login) | The TVHeadend user with admin rights (option `--user`). |
| `TVH_PASSWORD` | clients/tvheadend/channel_lists_update_tvheadend.py | empty | Its password (or `--password-file`); never an option on the command line. |
| `SATUPD_LOG` | clients/vdr/channel-lists-update-vdr.sh | `/tmp/channel-lists-update-vdr.log` | Its log (last 500 lines). |
| `SATUPD_SYSTEMCTL` | clients/vdr/channel-lists-update-vdr.sh | `systemctl` | The command that stops and starts VDR's systemd unit (tests: a fake one). |

The plugin's own settings are in `/etc/enigma2/channellistsupdate.conf` ([docs/plugin/](../plugin/README.md)),
not in the environment.

## Registering the OAuth App (once, by the maintainer)

The device flow needs the client ID of a GitHub OAuth App. The project's app is registered and its client ID is built
in; these steps are for a fork of the project that wants its own app. Without any client ID, the setup screen and the
settings page say that Sign in with GitHub is not available and point to an access token.

1. On GitHub: Settings > Developer settings > OAuth Apps > New OAuth App.
2. Application name e.g. "Channel Lists Update", homepage URL the repository, authorization callback URL the
   repository as well (the device flow does not use it, but the field is required).
3. Register the application, then tick **Enable Device Flow** and save.
4. Copy the **Client ID**. A client secret is not needed (do not create one for this): the client ID is public and is
   meant to be built into the plugin.
5. Put the client ID in `GITHUB_CLIENT_ID` in `channel_lists_update.py` (the default for every receiver) and build a new
   package; or, for a single receiver, set `github_client_id = <client ID>` in the `[upload]` section of
   `/etc/enigma2/channellistsupdate.conf` (only in the file; the setup screens and the settings page keep it).

Command line:

```
channel-lists-update --test                 # token, upstream, fork or write access, branch; writes nothing
channel-lists-update --dry-run              # what would be uploaded
channel-lists-update [--file /etc/enigma2/channellistsupdate/scan.lamedb5]
```

From cron, see `clients/common/channellistsupdate.cron.example`.
