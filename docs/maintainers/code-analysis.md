# Code analysis (SonarQube Cloud)

SonarQube Cloud looks for mistakes and weak spots in the code. The job `sonar` of `.github/workflows/tests.yml` runs it after the unit
tests. It is **advice**: a red `sonar` job is no reason to stop, and it is no required check.

## When it runs

| Run | Analysed |
|---|---|
| a push to `main`, or `tests` by hand on `main` | yes, as `main` |
| a pull request from a branch of this repository | yes, as that pull request |
| a pull request from a fork | no: its code never gets the secret |
| the weekly operators pull request | no: it changes only `curated/` and `inputs/` |
| any run without the secret `SONAR_TOKEN` | no; that is no failure |

The job has read rights only and uses the runner of `PUBLISH_RUNNER` ([Configuration](configuration.md)), because it holds a secret.

## What it analyses

`sonar-project.properties` in the root sets this:

- **Sources:** `dvbgen/`, `scripts/`, `clients/` and `.github/workflows/`.
- **Tests:** `tests/`, without `tests/data/`.
- **Never:** `inputs/` and `docs/`.
- **Coverage:** `coverage.xml` of the job `unit` with Python 3.14. `.coveragerc` says which code is measured. The shell clients and the
  Python 2.7 run are not.

The coverage steps in the unit job never make that job fail. Without the report the analysis runs without coverage.

While the repository is private, the plan of the organisation limits the lines of code (about 35,000 now). Leave a client folder out of
`sonar.sources` when that limit comes near.

## By design

Record a finding that is no problem in git, never only in SonarQube Cloud: a status there is lost when the project moves.

- **Data from outside** (feeds, uploads, pull requests, downloads) that reaches a path or a request is always a real finding. Check the
  data in the code.
- **One line:** end it with `# NOSONAR - <reason>`. For example a path that never comes from a feed or an upload, or a checksum that is
  not for security.
- **A rule for a folder:** `sonar.issue.ignore.multicriteria` in `sonar-project.properties`, with a `# reason:` comment. Only for a
  place where no external data comes in, never for all of `dvbgen/` or `clients/`.

`tests/workflows/test_sonar_exclusions.py` checks that every exception has a reason. It also counts the NOSONAR lines. Raise
`MAX_NOSONAR` in the same change when you add one.

## Setting it up

Once, for a new owner or a moved repository:

1. Give the SonarQube Cloud GitHub App access to the repository and import the project.
2. Set `sonar.organization` and `sonar.projectKey` (`<organisation>_<repository>`) in `sonar-project.properties`.
3. Add the secret `SONAR_TOKEN` (Settings > Secrets and variables > Actions).
4. Turn automatic analysis off (project > Administration > Analysis Method). With both on, the scan fails.
