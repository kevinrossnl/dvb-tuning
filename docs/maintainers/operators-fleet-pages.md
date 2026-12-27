# Fleet pages of the satellite operators

The [weekly operators pull request](operators-pr.md) also looks at the fleet page of every operator, with one request per page.
It checks whether the page still answers as expected, and compares the satellite names on it with
`curated/satellites/operators.json`. Nothing on a page changes the list by itself.

## What to do

| You see | Do this |
|---|---|
| a page answers differently, and that stays | set `fleet_access` in `operators.json` to the new state |
| FAIL (no answer, or an HTTP error) | correct `fleet_url`. If the page works in a browser but never answers here, set `timeout` |
| "blocked in the action" | set `cloudflare` or `waf`, and read the page by hand into a [fleet list](../sources/satellites.md#fleet-lists) |
| "fleet page shows no satellite names" | look for a page that lists the satellites as text, or keep a fleet list |
| a fleet list is outdated | read the page again (older than 30 days; 120 days for `sec`) |
| names on the page that are not listed, or the reverse | information; a name can be written differently |

Never work around a bot protection or a robots.txt.

## The states of `fleet_access`

| State | Meaning | How the page is read |
|---|---|---|
| `ok` | the page answers | by the workflow |
| `script` | the page is built by scripts; its HTML has no names | by the workflow, with a headless browser |
| `cloudflare`, `waf` | a bot protection answers (HTTP 403 or 503) | by a maintainer, into a fleet list |
| `robots` | robots.txt does not allow automated requests | by a maintainer; no workflow requests the page |
| `timeout` | the page never answers automated requests in time | by hand; a warning |
| `bad-certificate` | the certificate is not trusted | not used; by hand |
| `legacy-tls` | the server only speaks old TLS | by the workflow, with old TLS allowed for this one request |
| `sec` | the fleet comes from [reports at the SEC](#reports-at-the-sec) | by the workflow |

Only a difference with the recorded state is a finding. All pages are in a folded list of the pull request.

**Certificates.** The certificate is always checked, also with old TLS. A server that only leaves out its intermediate certificate
stays `ok`: the workflow gets that certificate from the address in the server's own certificate (`dvbgen/aia.py`).

**The headless browser** (`scripts/satellites/fetch_script_pages.py`, Playwright with Chromium) opens one page at a time with a
pause. It uses the User-Agent of the project, follows robots.txt, keeps no cookies and takes only the visible text.

To raise Playwright, change the versions and hashes in `requirements-playwright.txt` and `PLAYWRIGHT_VERSION` in
`.github/workflows/satellites-operators.yml` to the same version. `tests/workflows/test_workflows.py` checks that they are equal.

## Fleet lists instead of a page

For a blocked page the maintainers keep a list in `inputs/fleets/`, in the format of [Fleet lists](../sources/satellites.md#fleet-lists). The pull
request then compares that list ("Fleet lists of the blocked pages"): the names both ways, and positions more than 0.3 degree
apart.

A name that is only in the fleet list is proposed when an active CelesTrak object or an ITU filing has that name. The others are
folded under "Names on the fleet page without a known object".

## Pages that need a note

- **SES** links files with its centre-of-box data. They are marked confidential and are not read.
- **Intelsat** uses names such as "IS-37E" and "G-30". The aliases `IS-1002`, `SKYB-1` and `H-3E` link names that differ.

## Reports at the SEC

EchoStar lists its satellites in its quarterly (10-Q) and annual (10-K) reports. `scripts/satellites/sec_fleets.py` asks the EDGAR
API of the SEC once a week for the newest report. Only when that report is new, it reads the table into
`inputs/fleets/echostar.json`. The list then counts like a fleet page.

**Review it:** compare the list with the table in the report (`source.url`) before you merge. A satellite of our list that is not in
the report is shown under "Listed, not in the fleet list" and is not removed.

**What it reads:** in the notes to the financial statements, "Property and Equipment and Intangible Assets", the table under
"Satellites – Pay-TV Segment". Only the owned satellites count, also those of the deconsolidated subsidiaries. Leased satellites,
satellites that are not launched and the broadband segment are left out. Roman numbers become digits. A position without a letter is
read as west.

**When nothing is overwritten:** the table is not found, a satellite has no position, or the list would shrink to less than half.
The pull request says why.

### Doing it by hand

1. Open the newest report from `fleet_url` in `operators.json` and find the table.
2. Run `SEC_USER_AGENT="<name> <address>" python3 scripts/satellites/sec_fleets.py`. It reads the report only when it is newer.
3. Or write `inputs/fleets/echostar.json` by hand, with `source` of that report.
4. Commit it as `fleets: echostar: <filing date>`.

### When the SEC refuses the request

The SEC wants to know who sends an automated request. By default the workflow names the project and the address of the run. When the
SEC refuses that, the run says "SEC refused the User-Agent" and keeps the list it has.

Then set the repository secret `SEC_USER_AGENT` to `<name> <contact e-mail>` (Settings > Secrets and variables > Actions). A secret
keeps the address out of the public logs.
