# Privacy check

No personal details in this repository: not in code, comments, documentation, tests, file names or commit messages.
This rule is for everyone who writes here, people and automated tools alike:

- no names of people (also not as an example account or author in a test: use `alice/box`, `trusted/box`,
  "Test Author"), no names of rooms, host names, home domains, places of residence or VPN providers;
- no LAN or other private IP addresses (examples use 192.0.2.x, 198.51.100.x or 203.0.113.x), no e-mail addresses
  (examples use `name@example.org`; commits use the GitHub `users.noreply.github.com` address);
- a text says how something works and the technical reason, not who decided it or when (the commits show what changed;
  `tests/workflows/test_public_texts.py` checks it);
- nothing of the correspondence with a source (requests, answers, permissions, agreements, contact persons): only that
  the source is used, its terms and attribution as for every source, and technical limits such as "at most one request
  in 7 days", without the reason or the agreement behind them;
- nothing about how the maintainers make the feeds, and no names of their tools: a text says that the workflow can not read
  a page and that the maintainers deliver its feed (`tests/workflows/test_public_texts.py` checks it);
- nothing about purchases: whether hardware was bought or ordered, where, for how much or when it arrives. Until it is
  available and in use, a need of the test farm is "needed" ([Recording a test](testing-register.md#what-the-test-farm-needs)).

`scripts/checks/privacy.py` checks this in CI (the lint job of `tests.yml`, and `tests/workflows/test_privacy.py` in
the unit job, so also for pull requests from forks). Locally: `python3 scripts/checks/privacy.py`.

## What it checks

- **Forbidden words.** `scripts/checks/privacy-hashes.txt` holds SHA-256 hashes of a fixed salt (in the script) plus a
  word in lower case, never the words themselves. Every token of every tracked file and file name (runs of letters and
  digits; a domain name also as a whole) is hashed the same way. A hit is shown as `file:line: forbidden word no. N`
  (N: the line of the hash in the list), without the word; a phrase of two or three words
  (also a name with hyphens, `a-b-c` is the phrase "a b c") likewise as `forbidden phrase no. N`; in a file name the word is shown as `***`. Whole tokens
  only: a longer token that merely contains a word is no hit. Words marked `text` in the list are not checked in
  channel data (`inputs/feeds/`, `inputs/receivers/`, lamedb and bouquet files), where real channel or place names may
  contain them.
- **Private IPv4 addresses**: 10/8, 172.16/12 and 192.168/16 (written out with four numbers).
- **E-mail addresses**, except `users.noreply.github.com`, `example.org`/`.com`/`.net`, the reserved test domains
  (`.invalid`, `.test`, `.example`, `.localhost`), bot addresses and `git@github.com`.
- **Purchases in the test overview**: a need in `docs/maintainers/testing-matrix.json` has the state `needed`, `waiting`
  or `available`, and its texts do not say that something was bought, ordered or is on its way.

The salt is public: the hashes keep the words out of sight and out of search results, but anyone who guesses a word
can confirm it. They are a guard against mistakes, not a secret.

## Adding a word or a phrase

    python3 scripts/checks/privacy.py --hash WORD >> scripts/checks/privacy-hashes.txt
    python3 scripts/checks/privacy.py --hash "TWO OR THREE WORDS" >> scripts/checks/privacy-hashes.txt

A phrase of two or three words is matched in lower case on its runs of letters and digits, also across a line break or
an underscore (`A_B` is the phrase "a b"); phrases are not checked in channel data. The command prints only the hash. Add ` text` after the hash when the word may appear in channel names. Do not write
the word in the commit message, an issue or a log ("add a word to the privacy check" is enough), and run the check
before the push: an existing occurrence turns it red.

## Exceptions

`scripts/checks/privacy-allowlist.txt`: one line per exception, `path-glob rule value-glob reason`, rule `ip`, `email`
or `word` (the number N). Keep it as short as possible; prefer changing the text (a documentation address, a made-up
name). There are three now. The tests of the receiver code use made-up LAN addresses 10.20.30.x, because that code has to recognise and
scrub private addresses. The login of an account may be the name of a receiver folder, and may be in `curated/trusted-receivers.json`.

## Old commits

The check sees the current files only. Text that is already in the git history stays there until the history is
rewritten; all clones and forks then have to be made again.
