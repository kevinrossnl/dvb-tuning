# The update chain: from the sources to the box

Two things reach your box: the **data** (the lists) and the **code** (the plugin). This page says which steps they take,
what is checked at each step, and what that does and does not protect against.

- **Data:** checked before publishing, and again on the box. A wrong list is refused, or replaced by an earlier one.
- **Code:** opkg does not check signatures. Whoever can publish a release here can run code as root on every box with the
  plugin. The protection is on the side of GitHub.

## The data

```mermaid
flowchart LR
    open["Open lists (channel lists, dtv-scan-tables)<br/>and official lists"] --> run
    feeds["Feeds of the maintainers<br/>(commits to main)"] --> run
    scans["Receiver scans<br/>(pull requests, checked)"] --> run
    run["results workflow<br/>job without write rights"] --> checks["Checks before publishing"]
    checks --> branch["results branch<br/>files + SHA256SUMS"]
    branch --> plugin["Plugin on the box<br/>checks again, installs"]
```

1. **Sources.** The `results` workflow downloads the open and official lists. That job can only read, has no stored
   credentials, and has limits on size, time and redirects. The feeds arrive as commits of the maintainers. Receiver scans
   arrive as pull requests, which are checked before the merge.
2. **The vote.** The generator combines all sources by a [weighted vote](../how-it-works/voting.md). No single receiver
   scan decides. LyngSat is enough alone for a satellite line, and most of those lines have no other source. See
   [the trust model](../../SECURITY.md#the-trust-model-in-short).
3. **Checks before publishing.** Every file is read back as enigma2 reads it. The values must be in range. A file that
   differs too much from the previous version is stopped. See [Checks before
   publishing](../how-it-works/checks.md).
4. **Publishing.** A second job writes the checked files and `SHA256SUMS` to the `results` branch. Only this job has write
   rights. A run that fails a check publishes nothing and opens an issue. A maintainer can publish anyway, by hand.
5. **On the box.** The plugin downloads over HTTPS, checks the file again, and keeps the previous one. See [Updating the
   lists on the box](updating-the-lists.md).

The script `channel-lists-update.sh` makes its own checks in shell. It reads line by line and does not check everything the
plugin checks. See [What it checks](../../clients/shell/reference.md#what-it-checks).

## The code

1. A maintainer raises `VERSION`, adds the release notes and pushes the tag `v<version>`.
2. The `release` workflow only starts on a pushed tag. It runs all tests, builds the package and publishes the release. See
   [Releases](releases.md).
3. The package installs an opkg feed, `/etc/opkg/channellistsupdate-feed.conf`:

   ```
   src/gz channellistsupdate-feed https://github.com/kevinrossnl/dvb-tuning/releases/latest/download
   ```

4. The box gets a new version with the software update of the image, or with `opkg update && opkg upgrade`.

**What protects this step:** only a maintainer can push a release tag, tags are protected, and the maintainers use
two-factor authentication. A release is never replaced or deleted; a fix is a new version. See the
[runbook](../maintainers/runbook.md#release-of-the-plugin).

### The certificate of the feed

opkg does not check the HTTPS certificate itself. It runs `/usr/bin/wget`, so the check depends on that program.

| Image | What happens with a bad certificate |
|---|---|
| OpenATV 8.0.1 (GNU Wget 1.25.0) | `opkg update` fails, as it should. Measured in December 2026 with the test hosts of badssl.com |
| An image with BusyBox `wget` | Depends on how BusyBox was built; not measured |
| OpenPLi and others | Not measured |

The self-test shows which wget the box has. It warns when that is BusyBox wget, or when wget does not say what it is.

To measure an image yourself:

1. Copy `/etc/opkg/opkg.conf`, and give the copy one `src` line on `https://self-signed.badssl.com/`.
2. Run `opkg -f <the copy> update`. This must fail.

### Switching the feed off

Put a `#` before the line in `/etc/opkg/channellistsupdate-feed.conf`. The plugin then only changes when you install a new
`.ipk` yourself. An upgrade keeps your change. opkg may put its own version next to it, as
`channellistsupdate-feed.conf-opkg`.

When GitHub can not be reached, `opkg update` reports an error for this feed and still reads the other feeds. Whether the
software update of an image goes on after such an error is not tested on every image. If it is in the way, switch the feed
off.

## SHA256SUMS: what it does and does not do

`SHA256SUMS` has the SHA-256 of every published file and is next to the files.

- **It protects the download.** A download that was cut off is refused. So is a file and a checksum of two different runs.
- **It does not prove who made the file.** It comes from the same place as the file. Whoever can change the file can change
  the checksum too. Against a wrong list the checks of the content are the real protection.

For the default source the plugin and the script refuse a list without a checksum. A source of your own may come without
`SHA256SUMS`. It then only gets the content checks, and the plugin says so.

## Checking by hand

On a computer, or a box with `sha256sum`, in an empty folder:

```
base=https://raw.githubusercontent.com/kevinrossnl/dvb-tuning/results/formats/enigma2
curl -fsSLO "$base/satellites.xml" -O "$base/SHA256SUMS"
sha256sum -c --ignore-missing SHA256SUMS
```

`satellites.xml: OK` means that this is the published file. Download both right after each other, because a new run changes
both.

For a plugin release, download the `.ipk` and `SHA256SUMS` of the same release and run the last line. To see who published
a file, look at the commit on the `results` branch, or at the release and its tag.
