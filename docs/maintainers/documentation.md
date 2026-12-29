# Documentation

How the documentation is organised, and how to write it, so that a reader finds one clear answer.

## How to write

1. **Answer first.** The first lines of a page or section say what the reader wants to know. The reason comes after it.
2. **One fact in one place.** Choose the page where it belongs and link to it from the others. Never copy a rule, a default or a list.
3. **Short sentences.** At most about 25 words, with one idea. An exception gets its own sentence.
4. **Short paragraphs.** At most 100 words, also for a point of a list, and at most 80 in `docs/users/`, `docs/data/` and
   `docs/plugin/`. A test checks this.
5. **The right form.** Steps in order: a numbered list. The same facts of several things: a table. Cells of a few words.
6. **Shorten first.** Cut what a reader does not need: what is no longer true, what the code already says. Split a page only when it is
   still too long after that. Git keeps the old text.
7. **Simple words.** Explain a term at its first use, or link to the [glossary](../glossary.md).

Describe how it is now. Leave out what it was before, what was measured on one day, and steps that were needed once.

## No codes and no records of decisions

A text (a page, a comment, a test, a commit) says what a rule does and the technical reason. It does not say:

- who chose something, or when;
- a code or number of a review, a plan or a tracker the reader can not open.

A date stays when it dates a fact, such as when a source was read. Write it as YYYY-MM-DD, or as "December 2026". `G-33` and the like
in the satellite tables are names of Galaxy satellites. `#33` is an issue or pull request of this repository.
`tests/workflows/test_public_texts.py` checks this.

## Where a page goes

Every folder of `docs/` has one kind of reader. The entry point is [docs/README.md](../README.md).

| Folder | For | What |
|---|---|---|
| `users/` | owners of a box | the user guide; screenshots in `users/images/` |
| `data/` | who uses the published files | a page per format in `data/formats/` |
| `how-it-works/` | who wants to understand or change the lists | how the generator works |
| `sources/` | maintainers, and who owns a source | the sources, their terms, the feeds, removal requests |
| `plugin/` | developers of the clients | how the plugin works |
| `maintainers/` | who runs the project | what to do, and the rules |

The README of `curated/`, `inputs/`, `clients/`, `scripts/` and `tests/` stays in that folder. The root has only `README.md`,
`CONTRIBUTING.md`, `SECURITY.md`, `MAINTAINING.md`, `LICENSE` and `DATA-LICENSE`.

**Rules for a page:**

- One subject. At most 25 KB; aim for much less.
- No heading twice on a page: a link to the second one breaks easily.
- It is in the `README.md` of its folder, with one line.
- Links between files of this repository are relative. A link to the branch `results` or `history` is a full address.
- A path in backticks that starts with a folder of this repository must exist.
- English, like the code.

**Generated pages: never edit them.**

| Page | Edit | Then run |
|---|---|---|
| `sources/attribution*.md` | the modules in `dvbgen/official/` and `dvbgen/attribution.py` | `python3 -m dvbgen attribution docs` |
| the tables in `maintainers/testing.md` | `maintainers/testing-matrix.json` | `python3 scripts/docs/testing_matrix.py` |
| `curated/satellites/operators.md` | `curated/satellites/operators.json` | `python3 scripts/satellites/operators_md.py` |
| the other pages in `curated/` ([which](readable-data.md#which-pages-there-are)) | the JSON next to it | `python3 scripts/docs/curated_md.py` |

## One word per thing

The [glossary](../glossary.md) says what each word means. Use that word, and not another one for the same thing:

| Write | Not |
|---|---|
| orbital position | satellite position |
| polarization | polarisation |
| T2MI (as enigma2 shows it) | T2-MI |
| open list | open source (that is about software) |
| cable provider | cable operator |
| network operator | multiplex operator (only the value of `role` in `operators.json`) |
| multiplex | mux (only for what TVHeadend calls so) |
| quick scan, full scan | transponder check, thorough scan |
| opkg feed, Atom feed | feed alone (that is a data file in `inputs/feeds/`) |
| provider (`cables.xml`), region (`terrestrial.xml`) | network, unless it is the JSON key or the one in the signal |

Names of files, keys, settings and options are not changed for this. A new term gets an entry in the glossary.
`tests/workflows/test_glossary.py` checks this.

## Screenshots of the user guide

Screenshots are in `users/images/`. They have no metadata, no personal data, no room names and no real token, key or address.

14 TV screens and `phone-page.png` are drawn without a receiver. When something about the plugin changed, compare them with the ones in
the guide.

**Taking a new picture over:**

1. Look at the picture first. A broken screen would otherwise become the new screenshot.
2. Copy it to `users/images/` under the same name.
3. Update its texts in `tests/workflows/test_screenshot_texts.py`.
4. Check that the text of the page around it still fits.

Do this in the commit that changes the screen when you can.

**Made by hand:** `self-test.png` and `report-qr.png` (they need a real receiver), `link-github.png` and `plugin-browser-tile.png`.

## Tests

| Test | Checks |
|---|---|
| `tests/workflows/test_docs.py` | links and anchors; a link that leaves the branch ends in this repository; paths in backticks; the index of every folder; the size of a page; no heading twice on a page; at most 100 words per paragraph, 80 in `docs/users/`, `docs/data/` and `docs/plugin/` |
| `tests/results/test_readmes.py` | the READMEs outside `docs/` |
| `tests/results/test_attribution.py` | `sources/attribution*.md` is current |
| `tests/results/test_curated_md.py` | the pages in `curated/` are current |
| `tests/generator/test_images.py` | no image has metadata |
