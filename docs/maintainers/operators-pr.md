# Weekly operators pull request

Every Monday at 05:17 UTC the workflow `satellites-operators` compares the fleet lists in `curated/satellites/operators.json`
with CelesTrak and the operators' own pages. It puts its proposals in one pull request: "Operators: weekly proposals from
CelesTrak". A maintainer reviews and merges it; it is never merged automatically.

## Weekly checklist

1. Wait until the `tests` run on the branch `operators-update` is green.
2. Go through every row. CelesTrak is not always right. Check against the operator's page, a Wikipedia fleet list, LyngSat or
   KingOfSat.
3. **Everything right:** squash and merge, with the subject `operators: <date>`.
4. **Some rows wrong:** apply the good rows in a commit of your own on `main`.
5. **Record what you rejected** in [`operators-ignore.json`](#rejecting-a-proposal), so it does not come back.
6. **After any change by hand** run `python3 scripts/satellites/operators_md.py` and commit `operators.md` too.

No proposals means no pull request; an open one is then closed. Without CelesTrak data the workflow does nothing that week.

**Do not push to `operators-update`.** The workflow rebuilds that branch from `main` on every run, so your commits disappear.

## When something is odd

- **A `tests` run says "action required"** (event `pull_request`): leave it. It skips its jobs for a branch of this repository.
  The run that counts is started by the workflow itself (event `workflow_dispatch`).
- **There is no `tests` run:** look at the step "Pull request" of the workflow. Start the tests by hand on `operators-update`.
- **The run fails because it may not open a pull request:** switch on Settings > Actions > General > "Allow GitHub Actions to
  create and approve pull requests". The proposals are already on the branch and in the summary of the run.

## What the workflow proposes

A satellite in the list is linked to a CelesTrak object by its name and its `aliases`. Only letters and digits count, so
"Intelsat 10-02" is "INTELSAT 10-02". "In place" means here: eccentricity at most 0.01 and a drift of at most 0.5 degree per day,
with any inclination.

| Section | When | Proposal |
|---|---|---|
| Probably renamed | no satellite with that name in place, but an unnamed one of the same operator within 0.3 degree | that name as an alias |
| Out of service | no satellite with that name in place | marked uncertain, not removed |
| Removed | already uncertain, and missing in two runs at least 6 days apart | removed from the list |
| Moved | the satellite is more than 0.3 degree from the listed position | the new position, rounded to 0.1 degree |
| New | an active satellite of a listed operator, with known TV within 0.5 degree | added as uncertain |
| Confirmed | uncertain, but on the fleet page and in place within 0.3 degree | no longer uncertain |
| Reason changed | the reason for uncertain is missing or no longer holds | the new reason, with the old one next to it |
| Inclined orbit | inclination above 1 degree | `inclination` and `inclination_date`; information only |
| No TV known at this position | a new satellite without known TV | nothing; a later run proposes it once a source has TV there |
| Fleet pages | a page answers differently than expected | nothing; see [Fleet pages](operators-fleet-pages.md) |

**Known TV** means a transponder in the last `satellites.xml`, the files per source, or the feeds. TV of a neighbouring satellite
counts too, so a proposed satellite can have no TV itself. Check that.

`operators/missing.json` on the branch `cache` remembers which satellites were missing.

## Rejecting a proposal

`curated/satellites/operators-ignore.json` has two lists:

- `keep`: a satellite of the list that is in service, although CelesTrak misses it;
- `objects`: a CelesTrak object with TV at its position that should not be added. For example a broadband satellite next to a TV
  satellite, one that is out of service, or another satellite's name.

Every entry has a `name`, a `reason` and a `note` with the date of your check first:

```json
{"name": "VIASAT-3 F1", "reason": "Ka-band broadband, no TV", "note": "2026-12-13: no TV transponders in any source"}
```

A satellite without TV at its position needs no entry.

## The fields you may edit

Each field is explained in `about` of `operators.json`. The ones that matter in a review:

- **`aliases`**: other names of the same satellite (`"Al Yah 1"` with `"Yahsat 1A"`). Never put them in brackets in the name.
- **`uncertain`** and **`uncertain_reason`** always go together. The reason is one short English sentence, such as `CelesTrak
  measures 20.4W, listed at 20.0W`. A reason you write by hand stays until the situation changes. Remove both once the position
  is confirmed.
- **`checked`**: the date a person compared the whole list of that operator with its page (`null`: not yet). The workflow never
  sets it, and merging the pull request is no check. `checked_source` says what you compared with.
- **`inclination`**: information only. An inclined orbit is never a reason for `uncertain`, because the longitude holds.
  Operators do this on purpose to save fuel. It changes only when the difference is more than 0.1 degree.

**Which operators are in the list:** only those with TV that enigma2 can tune. Leave out satellites that are retired, drifting or
not launched. An operator of broadband or mobile satellites, such as Viasat or Inmarsat, is not listed.

**The reasons the workflow writes** say what CelesTrak shows ("possibly out of service: missing from CelesTrak's active objects
(date)") or what the fleet page shows ("not on the operator's fleet page (date)"). "Not on the page" alone never removes a
satellite. In "Confirmed", check a few against the page: a page can name a satellite in a news item.

## Fleet lists from the SEC

EchoStar has no page with its fleet. The workflow reads its newest report at the SEC and puts the list in the same pull request.
How that works and what to do when it fails: [Reports at the SEC](operators-fleet-pages.md#reports-at-the-sec).
