# Contributing

Thanks for helping. You can send scans, report or correct data, or change the code.

## Send scans from your receiver

This helps most, and you need no git. Install the plugin on your enigma2 box and switch on *Contribute scans*: see the
[user guide](docs/users/contribute-scans.md). In standby your box then checks which transponders it receives and sends
them as a pull request. It is checked and merged automatically.

- What becomes public: [What is uploaded](docs/plugin/what-is-uploaded.md).
- How to link your receiver: [GitHub access for your receiver](docs/users/tokens.md).

Do not edit the files in `inputs/receivers/` by hand. The check refuses that.

## Report a problem

- **A transponder, name or provider is wrong or missing:** open an issue. Give the position or network, the right values,
  and where you saw them. That can be the page of the operator, a scan, or a screenshot of the signal information.
- **The plugin does not work on your box:** use [Test and report a problem](docs/users/test-and-report.md) on the box. It
  fills in the issue for you, without personal data.
- **A security problem:** never in an issue. See [SECURITY.md](SECURITY.md).

## Correct the data with a pull request

1. Add an entry to `curated/satellites/corrections.json`, `curated/cables/corrections.json` or
   `curated/terrestrial/corrections.json`. The format is in `schemas/corrections.schema.json`.
2. Fill in `reason`: what is wrong and what is right, in a few words.
3. Fill in `evidence`: a link to the page of the operator, or what was seen where.

A correction outweighs every source. So a maintainer always checks the evidence first. Names, order and flags go in
`curated/<type>/names.json`. More: [Sources and weights](docs/how-it-works/sources-and-weights.md).

## Change code or documentation

1. Fork the repository and make a branch.
2. Make your change with a test. A bug fix needs a test that fails without the fix.
3. Run the tests with Python 3.9 or newer:

   ```
   pip install -r requirements-dev.txt
   python3 -m pytest -q tests
   ```

   `-m "not slow"` leaves out the slow tests, `-n auto` runs them in parallel. More: [tests/README.md](tests/README.md).
4. Open a pull request against `main`. Say what it changes and why.

The check `receiver-uploads` comments that your pull request is no receiver scan. That is normal. A maintainer reviews and merges it by hand.

### Always

- Write code, comments, documentation and commits in English. Indent with tabs.
- Put no personal data in code, tests, documentation or screenshots. That includes addresses, host names, e-mail addresses,
  names of rooms, and the provider or region of a real household.
- One change per commit. The subject is a short sentence that starts with the part: `Docs: ...`, `combine: ...`,
  `Feed <name>: ...`.
- A test that you commit before its fix ends in `(failing)`.

### Only when you change that part

- **A source:** it is an adapter in `dvbgen/sources/` that returns observations. Nothing about one source goes in
  `combine.py`. Raw pages of websites never go into the repository. Respect robots.txt, and never work around a bot
  protection.
- **The output:** it keeps the layout of the `satellites.xml` of the enigma2 images byte for byte. The feed format only changes
  with a new version.
- **Weights or checks:** no single contribution may decide the output. A change needs a test that shows the effect.
- **A workflow:** pin an action with write rights to a full commit SHA. A job that reads data of others only has read
  rights.
- **A new variable:** add it to [configuration.md](docs/maintainers/configuration.md).
- **Names of files and scripts:** see [names.md](docs/maintainers/names.md). Commit subjects of bots:
  [commit-subjects.md](docs/maintainers/commit-subjects.md).
- **A translation of the plugin:** improve the `.po` file of your language. See
  [Languages](docs/plugin/languages.md).

## Licence

By contributing you agree that your contribution is published under the licences of this repository: the code under
[LICENSE](LICENSE), the data under [DATA-LICENSE](DATA-LICENSE).

## Behaviour

Be kind and patient, assume good intent, and keep discussions about the work. No harassment, insults or personal
attacks, and do not post other people's personal data. The maintainers may edit or remove comments, close issues and
pull requests and block accounts that break this.
