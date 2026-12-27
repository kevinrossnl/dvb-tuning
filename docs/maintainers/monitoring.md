# Monitoring and failed results runs

Every results run measures the load of the project. A value past its limit opens one issue with the label `monitoring`.

| Measured | Limit | What to do |
|---|---|---|
| Receiver pull requests in 24 hours | more than 200 | Batch the merges: a label, and one merge every quarter of an hour |
| Failed automatic merges in 24 hours | more than 5 | Look at the runs of `receiver-uploads` |
| API requests left this hour | less than 20% | Look for a workflow that loops, or spread the runs |
| Longest wait of a job for a runner | more than 30 minutes | Look which jobs keep the runners busy; is the self-hosted runner on? |
| Size of the repository | more than 1000 MB | Decide whether the receiver data moves to a repository of its own |
| Median time of a results run | more than 15 minutes | See [performance.md](performance.md#size-of-the-results-branch) |
| Last answer of a source that the workflow `cables-terrestrial-sources` asks every week | more than 14 days ago | Look at the newest runs of that workflow: does the site refuse, or did the page change? Until then its last feed stays in the lists |
| Files and bytes per folder of the `results` branch | more than 1.5 times the recorded size | See [performance.md](performance.md#size-of-the-results-branch) |

- **The values** are in the section "Monitoring" of `reports/run.md` on the `results` branch, and in `state/monitor.json`.
- **The limits** are in `scripts/results/monitor.py` (`THRESHOLDS`) and `scripts/checks/perf-budgets.json` (`results`).
- **The issue stays open** until you close it. A later run comments only when another value goes past its limit. Close the
  issue when it is handled: a value that is still past its limit then opens a new one.
- **The wait for a runner** comes from the jobs of the newest 40 runs. Jobs of a run that was started again do not count.

## A results run that did not publish

It opens an issue with the label `results-failed`, or comments on the open one. This also happens when a job ran into its
time limit. The steps are in the [runbook](runbook.md#a-results-run-did-not-publish-issue-results-failed).

## Reading and writing are separate jobs

The workflows `results` and `satellites-operators` read data of third parties: the open lists, ITU, CelesTrak, the SEC and
the fleet pages. The job that reads has read rights only and no stored credentials. A second job has write rights. It
takes only the artifacts of the first job and writes the branches. `tests/workflows/test_workflows.py` checks this.
