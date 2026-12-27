# Self-hosted runner

While the repository is private, its Actions minutes count against the owner's plan. With the repository variable
`RUNNER` set to `self-hosted`, the jobs run on a self-hosted runner of the maintainers instead. The workflows
ask only for the labels `self-hosted`, `linux` and `x64`, so register no other runner with these labels here. It needs Ubuntu 24.04;
`actions/setup-python` downloads a Python that is not in its tool cache. `tests/workflows/test_workflows.py` checks every `runs-on`.

- Code or data of a fork only while this repository is private: both jobs of `receiver-uploads.yml`
  (`pull_request_target`; they read the files of a fork's pull request without running them, and hold a token that
  can comment and merge) follow `PUBLISH_RUNNER`, and the `pull_request` runs of `tests.yml` (only for forks; they run
  the fork's code) follow `RUNNER`, each with the extra condition `github.event.repository.private`: only
  people with access to a private repository can open pull requests there. A public repository runs these jobs on GitHub's runners
  whatever the variables say, because a fork could otherwise run its code on the maintainer's machine, and a runner
  that is not ephemeral keeps state between jobs (the clean-up before every job covers the work folder, `/tmp` and the tool
  cache, not the runner's own files).
- **Never set `RUNNER` or `PUBLISH_RUNNER` in a public repository.** The move to a new public repository does not
  copy them, so all its jobs stay on GitHub's runners.
- The test jobs (`unit` of tests.yml, `fast-tests` of results.yml) run pytest with one worker per core, at most the
  repository variable `TEST_WORKERS` (default 6). Set it to the number of cores divided by the number of runners when the host or the runners change.
- The runner is not ephemeral; it cleans its work folder, `/tmp` and the tool cache before every job, so each job starts
  from a clean state like on a GitHub runner.
- Jobs that can write (a write permission of the workflow token) or hold a credential follow a second variable,
  `PUBLISH_RUNNER`, with the same values: `build` and `save` of cables-terrestrial-sources, `release`, `save-cache`, `publish`
  and `report-failure` of results, `pull-request` of satellites-operators, `sonar` of tests, and every job of receiver-uploads,
  while the repository is private (`tests/workflows/test_workflows.py` finds them
  from their permissions and secrets). Write rights belong on GitHub's fresh runners, tests
  and builds without them may stay on the self-hosted runner. So set `PUBLISH_RUNNER` only when GitHub's minutes are used up.
- When the repository becomes public: delete the variables `RUNNER` and `PUBLISH_RUNNER` (or leave them empty) and
  remove the runner of this repository (Settings > Actions > Runners): public repositories have free minutes on
  GitHub's runners, and a self-hosted runner must not serve a public repository.
