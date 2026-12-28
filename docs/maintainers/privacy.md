# Privacy check

No personal details in this repository: not in code, comments, documentation, tests, file names or commit messages.
This rule is for everyone who writes here, people and automated tools alike.

| Never write | Write instead |
|---|---|
| names of people, also not as an example account or author in a test | `alice/box`, `trusted/box`, "Test Author" |
| names of rooms, host names, home domains, places of residence, VPN providers | leave it out |
| LAN or other private IP addresses | 192.0.2.x, 198.51.100.x or 203.0.113.x |
| e-mail addresses | `name@example.org`; in commits the GitHub `users.noreply.github.com` address |
| who decided something, or when | how it works and the technical reason. The commits show what changed |
| the correspondence with a source: requests, answers, permissions, agreements, contact persons | that the source is used, and its terms and attribution as for every source. A technical limit such as "at most one request in 7 days", without the reason or the agreement behind it |
| how the maintainers make the feeds, and the names of their tools | that the workflow can not read a page and that the maintainers deliver its feed |
| purchases: whether hardware was bought or ordered, where, for how much, or when it arrives | "needed", until it is available and in use ([Recording a test](testing-register.md#what-the-test-farm-needs)) |

Two checks guard this:

- `scripts/checks/privacy.py` runs in CI: in the lint job of `tests.yml`, and with `tests/workflows/test_privacy.py` in the unit job. So it also runs for
  pull requests from forks. Locally: `python3 scripts/checks/privacy.py`.
- `tests/workflows/test_public_texts.py` checks the rows about decisions and about how the feeds are made.

## What it checks

`scripts/checks/privacy.py` looks for four things:

- **Forbidden words**, by their hash: [how](#forbidden-words).
- **Private IPv4 addresses**: 10/8, 172.16/12 and 192.168/16 (written out with four numbers).
- **E-mail addresses**, except `users.noreply.github.com`, `example.org`/`.com`/`.net`, the reserved test domains
  (`.invalid`, `.test`, `.example`, `.localhost`), bot addresses and `git@github.com`.
- **Purchases in the test overview**: a need in `docs/maintainers/testing-matrix.json` has the state `needed`, `waiting`
  or `available`, and its texts do not say that something was bought, ordered or is on its way.

### Forbidden words

`scripts/checks/privacy-hashes.txt` holds SHA-256 hashes, never the words themselves. A hash is made of a fixed salt (in the script) plus a word in
lower case.

- **What is compared.** Every token of every tracked file and file name is hashed the same way. A token is a run of letters and digits. A domain name
  also counts as a whole.
- **Whole tokens only.** A longer token that merely contains a word is no hit.
- **Phrases** of two or three words are matched in lower case on their runs of letters and digits, also across a line break or an underscore. `A_B` is
  the phrase "a b", and a name with hyphens, `a-b-c`, is the phrase "a b c".
- **Channel data** (`inputs/feeds/`, `inputs/receivers/`, lamedb and bouquet files) may contain real channel or place names. Words marked `text` in the
  list, and all phrases, are not checked there.

**A hit** is shown as `file:line: forbidden word no. N`, or `forbidden phrase no. N`, without the word. N is the line of the hash in the list. In a file
name the word is shown as `***`.

**No secret.** The salt is public. The hashes keep the words out of sight and out of search results, but anyone who guesses a word can confirm it. They
are a guard against mistakes.

## Adding a word or a phrase

    python3 scripts/checks/privacy.py --hash WORD >> scripts/checks/privacy-hashes.txt
    python3 scripts/checks/privacy.py --hash "TWO OR THREE WORDS" >> scripts/checks/privacy-hashes.txt

1. Run the command. It prints only the hash.
2. Add ` text` after the hash when the word may appear in channel names.
3. Run the check before the push: a place where the word is already used turns it red.
4. Do not write the word in the commit message, an issue or a log. "Add a word to the privacy check" is enough.

## Exceptions

`scripts/checks/privacy-allowlist.txt` has one line per exception: `path-glob rule value-glob reason`. The rule is `ip`, `email` or `word` (the number
N). Keep the file as short as possible. Rather change the text: a documentation address, a made-up name.

There are three now:

- The tests of the receiver code use made-up LAN addresses 10.20.30.x, because that code has to recognise and scrub private addresses.
- The login of an account may be the name of a receiver folder.
- That login may be in `curated/trusted-receivers.json`.

## Old commits

The check sees the current files only. Text that is already in the git history stays there until the history is
rewritten; all clones and forks then have to be made again.
