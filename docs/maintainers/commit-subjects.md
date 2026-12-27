# Commit subjects

Commits made by bots and tools have a fixed subject: the kind first, then what, then when, separated by `: `. So
`git log --oneline` reads as a table and `git log --grep '^feeds: '` finds one kind. `scripts/common/commit_subject.py` writes
and checks them (`--check SUBJECT`); use it in every new workflow or tool that commits.

| Kind | Subject | Made by |
|---|---|---|
| feeds | `feeds: lyngsat: 2026-12-13` (feed name, date of the feed) | the maintainers, one commit per feed |
| fleets | `fleets: arabsat: 2026-12-13` (operator, date the fleet page was read) | the maintainers, one commit per fleet list |
| receiver | `receiver: <account>/<receiver>: transponders (#N)`, or `transponders and services (#N)` when the scan has `s:` lines | the squash merge of a receiver pull request (`receiver-uploads` workflow); use the same subject and an empty body (no `Co-authored-by` or other text from the contributor) when you merge a `needs-review` pull request by hand |
| results | `results: 2026-12-13 15:46 UTC` (time of the run) | the `results` workflow, on the `results` and `history` branches |
| cache | `cache: positions reference: 2026-12-17`, `cache: cables terrestrial feeds: 2026-12-17`, `cache: operators missing: 2026-12-14` | the `results` and `operators` workflows, on the `cache` branch |
| operators | `operators: 2026-12-14` (date of the run) | the `operators` workflow, on the bot branch `operators-update` of the weekly pull request |

Commits by people keep a normal English sentence as subject.
