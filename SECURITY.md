# Security policy

## Reporting a vulnerability

Report a vulnerability **privately**: open the tab **Security** of this repository and choose **Report a vulnerability**.
Only the maintainers see the report, and you can discuss it with them there. Do not open a public issue or pull request.

Please write:

- what is affected: the file, the workflow, or the version of the plugin and the image;
- how to reproduce it;
- what an attacker could do with it.

Never send tokens, passwords or backups of a receiver. Did a token of yours leak? [Revoke it
first](docs/users/tokens.md#stop-or-after-a-leak).

The maintainers answer within 7 days and say what they will do. They name you in the fix, unless you prefer not. A fix of
the plugin is a new release. A fix of the generator or a workflow goes to `main`.

## In scope

- **The generator** (`dvbgen/`, `scripts/`): reading files of sources, feeds and receivers, the vote, and the checks before
  publishing. Also anything that lets one contributor decide the output alone.
- **The workflows** (`.github/workflows/`): code of a pull request that runs with write rights or secrets, and injection
  through names, titles or files.
- **The automatic merge of receiver scans**: a pull request that is merged while it changes more than its own receiver
  folder, gets past a limit, or changes the output more than the trust model allows.
- **The plugin and the scripts** (`clients/`): the settings page, the download and installation of the lists, the upload.
  Also anything that runs code or writes files it should not, as root on the box.
- **Tokens and releases**: a token that leaks through a log, report, URL or redirect, and the [update
  chain](docs/plugin/update-chain.md) of the package.

**Out of scope:**

- the security of the enigma2 images themselves, such as an open root login or OpenWebif without a password;
- flooding GitHub with requests;
- wrong transponder data: that is a normal issue or pull request, see [CONTRIBUTING.md](CONTRIBUTING.md).

**You want your data removed from the output?** You may use the same private form. Start the title with "Removal request".
See [removal requests](docs/sources/takedown.md).

## The trust model in short

The output must be right, also when some contributions are wrong or hostile.

- **No source decides its own weight.** Every source votes with a fixed weight that is set in this repository. See
  [Sources and weights](docs/how-it-works/sources-and-weights.md).
- **All receiver scans together are one vote.** Within it, every account has one value. One account that is not trusted
  changes nothing: its differences are only proposals. A transponder that only receivers report needs two accounts.
- **Only maintainers can make an account trusted**, by hand, in `curated/trusted-receivers.json`.
- **A receiver or feed never decides a position.** A new orbital position waits until there is evidence of a satellite.
- **A pull request with a scan is checked before the merge.** It may only change its own folder. The account must be at
  least 30 days old and have at most 5 receivers. Every value must be in range. A big change waits for a maintainer.
- **The checks run without rights.** Nothing of a pull request is pasted into a script, and every job has the least
  permissions it needs.
- **The lists are checked twice**: before publishing, and again on the box. A list that differs too much is not installed by
  itself.

The full rules: [Receiver scans](docs/how-it-works/receiver-scans.md) and [Checks before
publishing](docs/how-it-works/checks.md).

## Supported versions

| Part | Supported |
|---|---|
| The plugin "Channel Lists Update" | Only the newest release. An older one can be stopped from uploading |
| `channel-lists-update.sh` and the Neutrino client | Only the version of the newest release |
| The generator, scripts and workflows | The `main` branch |

Which images work: [Supported images](docs/users/supported-images.md).
