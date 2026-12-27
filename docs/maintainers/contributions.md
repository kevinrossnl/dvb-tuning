# Contributions

What a maintainer does with pull requests from contributors. How the check works and when a scan counts:
[Receiver scans](../how-it-works/receiver-scans.md).

## A receiver scan

| The pull request | What you do |
|---|---|
| passes the check | nothing: GitHub merges it by itself |
| is the first one of a new contributor | approve its workflow run (the button on the pull request); then it goes by itself |
| has the label `needs-review` | look at the scan and answer **within 7 days**: merge, close with a reason, or ask |
| failed the check | nothing: the comment tells the contributor what to do |
| conflicts with `main` | nothing: the contributor got a comment to sync the fork and upload again |

**Reviewing a scan.** The comment says why it waits. Do the transponders fit the region and the dish? Are the new ones on a satellite
that exists? For a new position, [approve it](by-hand.md#approving-a-position) first.

**Merging by hand.** Squash, with the subject `receiver: <account>/<receiver>: transponders (#N)` and an empty body.

**Too many reviews.** A contributor who waits longer than a week stops contributing. Raise the thresholds in
`scripts/checks/receiver_pr.py` rather than let pull requests wait.

**Too many pull requests.** Make the default schedule of the plugin monthly, or collect the scans of several receivers in one pull
request.

**A bad contributor:** [Blocking someone](../how-it-works/receiver-scans.md#blocking-someone).

## Files only maintainers write

The receiver check refuses a pull request that touches these:

- `inputs/feeds/`: the [satellite feeds](../sources/satellites.md) and the
  [cable and terrestrial feeds](../sources/cables-terrestrial-feeds.md#feeds-of-the-maintainers);
- `inputs/fleets/`: the [fleet lists](../sources/satellites.md#fleet-lists);
- `inputs/denylist.json` and `curated/`.

Feeds hold transponder values only, no other text of a site. Downloaded pages and files are never stored in this repository
(`tests/workflows/test_no_raw_sources.py`).

## Tokens of contributors

A contributor uses a token for the own fork, or "Sign in with GitHub" in the plugin. Which one to choose and what it may do:
[Tokens](../users/tokens.md). The app behind "Sign in with GitHub" is `GITHUB_CLIENT_ID` in
`clients/common/channel_lists_update.py`; see [Configuration](configuration.md).
