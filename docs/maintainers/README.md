# Maintaining

For who runs this repository. Start with the [runbook](runbook.md): what to do every week, and what to do when something turns red.

For contributors: [CONTRIBUTING.md](../../CONTRIBUTING.md). For vulnerabilities: [SECURITY.md](../../SECURITY.md).

## What you do

- [Runbook](runbook.md): every week, when something turns red, releases, tokens
- [Corrections, names and positions by hand](by-hand.md): every file in `curated/` you may change, and how
- [Readable pages and schemas of the data](readable-data.md): the pages next to the JSON of `curated/`, and a new channel plan
- [Contributions](contributions.md): pull requests with scans, and the files only maintainers write
- [Weekly operators pull request](operators-pr.md): how to review it
- [Fleet pages of the satellite operators](operators-fleet-pages.md): blocked pages, and the reports at the SEC
- [Monitoring and failed results runs](monitoring.md): the load of the project and failed runs

## Settings and releases

- [Configuration](configuration.md): every repository variable, secret and environment variable
- [Releases, formats and versions](releases.md): the plugin, the scan format, weekly releases of the lists
- [Self-hosted runner](self-hosted-runner.md): running the workflows on your own computer
- [When the repository becomes public](when-public.md): what changes then
- [Moving the project](moving-the-project.md): to another owner

## Changing the code

- [Adding an output format](adding-a-format.md): the format register and the licence filter
- [The Satlink file](satlink-format.md): an experimental format, and what to do when it breaks
- [The Satlook lists](satlook-format.md): the same for the meters Satlook Micro
- [Adding a kind of list](adding-a-kind.md): next to satellite, cable, terrestrial and atsc
- [Performance](performance.md): sizes and budgets
- [Code analysis](code-analysis.md): SonarQube Cloud
- [Names](names.md): of files, folders and things
- [Commit subjects](commit-subjects.md): how they are written
- [Documentation](documentation.md): how to write a page, and where it goes
- [Privacy check](privacy.md): no personal details in the repository
- [Website, change feeds and history](website.md): how the website is made

## Testing on receivers

- [What is tested](testing.md): on which image and receiver, how old each test is, and where help is welcome
- [Recording a test](testing-register.md): how we test, and how a result gets into the tables
- [Box tests: lists per country and per position](box-tests-lists-per-country.md): what to test on a receiver

## Rules for every change

- **Language:** code, comments, README and commits in English.
- **Tests:** every feature and every fix has one. All tests pass before a push.
- **Settings:** a new variable or secret gets a row in [configuration.md](configuration.md) in the same commit.
- **Privacy:** no names, host names, addresses, places or purchases of people, in any file or commit message. This also holds for
  automated tools. `scripts/checks/privacy.py` checks it.
- **No bypass:** a bot protection or a robots.txt is never worked around.

**Rules of the generator:**

- Every source has an adapter in `dvbgen/sources/` that returns observations. `combine.py` knows no source by its own rules.
- LyngSat and KingOfSat are never read here. They arrive as [feeds](../sources/satellites.md). Their format is a contract: change it only
  with a new version, and keep reading the old one.
- The output has exactly the layout of the file of the enigma2 images (`test_roundtrip_is_byte_for_byte`).
- No single contribution decides the output ([how scans count](../how-it-works/receiver-scans.md#how-scans-count)).

**Actions in a workflow** with write rights are pinned to a full commit SHA, with the version behind it
(`uses: actions/checkout@<sha> # v7`). To update one, look up the commit of the new tag and change both:
`gh api repos/<owner>/<action>/git/ref/tags/<tag>`. An annotated tag points to a tag object; follow that to its commit.
