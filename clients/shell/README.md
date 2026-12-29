# The script `channel-lists-update.sh`

This script keeps the lists of an enigma2 receiver up to date where the plugin does not run: VTi and other images with
Python 2, DreamOS, and older images. It is one shell script and needs no Python. It does not scan or contribute.

Does your image have Python 3.9 or newer? Then use [the plugin](../../docs/users/install.md).

## Install

Log in to the box with telnet or ssh, as root:

```
wget -O /usr/bin/channel-lists-update.sh https://github.com/kevinrossnl/dvb-tuning/releases/latest/download/channel-lists-update.sh
chmod 755 /usr/bin/channel-lists-update.sh
```

## Use

1. See what it would do. This changes nothing:

   ```
   channel-lists-update.sh status
   ```

2. Update the lists for the tuners of the box:

   ```
   channel-lists-update.sh
   ```

3. Restart the GUI. The last line of the script says how on your image.
4. Update every week by itself, if you like:

   ```
   channel-lists-update.sh cron
   ```

| Command | What it does |
| --- | --- |
| `update` | Download, check and install the lists. The same as no command |
| `status` | Show the image, the tuners, the installed lists and the weekly job. Changes nothing |
| `previous` | Back to the version of before the last update. Works once per update |
| `restore` | Back to the lists of before the first update |
| `cron`, `uncron` | Switch the weekly update on or off. Not on VTi, which has no cron |
| `suggest` | Show which countries and satellites the script proposes |
| `countries` | Show the countries you can choose |

The options you need most; [the reference](reference.md#options) has all of them:

| Option | What it does |
| --- | --- |
| `-n` | Only download and check |
| `-l satellites,cables` | Choose the lists yourself: `satellites`, `cables`, `terrestrial`, `atsc` or `all` |
| `-c nl,de` | Only these countries in the cable and terrestrial lists |
| `-p 19.2E,13.0E` | Only these satellites |

The log is `/tmp/channel-lists-update.log`.

## When it refuses

- **"can not check the certificate"**: your image only has BusyBox `wget`, which does not check who the server is. Install
  curl: `opkg install curl`. The option `-k` accepts the risk; that is not recommended. The script in
  [Channel Lists Update Lite](../enigma2-lite/README.md#an-image-without-curl-or-with-old-certificates) can do without curl.
- **"https does not work on this image"**: its certificates are missing or too old, as on the original Vu+ image. Use Channel Lists
  Update Lite, or [copy the lists from a PC](../../docs/users/supported-images.md#by-hand-from-a-pc).
- **"the clock of this receiver is wrong"**: tune a channel or set the time, and try again.
- **A list differs a lot** from the one the script installed before. This can be a mistake in the list of the project.
  Wait for the next version, or install it anyway with `-f`.
- **"another run is busy"**: the script and the plugin do not run at the same time. Wait until the other run is ready. A lock
  that a stopped run left behind is taken over.
- **The server gives an error**: the script names the status and changes nothing. 429 and 5xx pass: try again later. With 404 the
  list may have moved.
- **`index.json` can not be read**: the script installs nothing ("try again later").

When one list is refused, the others are still updated. What is checked: [What it checks](reference.md#what-it-checks).

## Settings file

`/etc/channel-lists-update.conf` has settings for every run, also for the weekly job. Each line is `KEY=value`. Nothing in
it is executed. An option on the command line wins.

| Key | Same as | Example |
| --- | --- | --- |
| `LISTS=` | `-l` | `LISTS=satellites,terrestrial` |
| `COUNTRIES=` | `-c` | `COUNTRIES=nl,de` |
| `CABLE_COUNTRIES=`, `TERRESTRIAL_COUNTRIES=` | `-C`, `-T` | `CABLE_COUNTRIES=nl` |
| `POSITIONS=` | `-p` | `POSITIONS=19.2E,13.0E` |
| `SEARCH_LISTS=` | `-e` is `extended` | `SEARCH_LISTS=short` |
| `URL=` | `-u` | `URL=https://example.org/lists` |
| `SOURCE=` | `-s` | `SOURCE=/tmp/lists` |
| `DIR=` | `-d` | `DIR=/etc/tuxbox` |

The plugin and the [lite plugin](../enigma2-lite/README.md) use the same file. `channel-lists-update.sh set KEY=VALUE`
writes one key.

## Where it writes, backup and restore

- **OpenATV, OpenPLi, OpenViX and related images (OE-A):** `/etc/enigma2/<file>`. The list of the image in `/etc/tuxbox` is
  never changed. `restore` removes our file. Was there a file of your own before? Then that comes back.
  The first one is kept as `<file>.orig`, one that you put there later as `<file>.orig-later`. `restore` gives the later one
  back; a second `restore` gives the first one.
- **VTi, DreamOS and unknown images:** `/etc/tuxbox/<file>`. The list of the image is kept as `<file>.orig`, and `restore`
  puts it back.
- **Before every update** the current file is copied to `<file>.channel-lists-update.bak`. `previous` puts it back.
- **Is the list from this project?** Then `<file>.channel-lists-update.sha1` is next to it.

A full flash or a power cut never leaves half a file. A list that only has a newer date is "unchanged", and nothing is
installed. The option `-d` chooses another folder.

Did the plugin install the list before the script did? Then the script takes over the copy of your own list that the plugin
kept.

## Per image

| | OE-A (OpenATV, OpenPLi, OpenViX, ...) | VTi | DreamOS | Other, older images |
| --- | --- | --- | --- | --- |
| Writes to | `/etc/enigma2/` | `/etc/tuxbox/` | `/etc/tuxbox/` | `/etc/tuxbox/` |
| Download with | curl or GNU wget | often only BusyBox wget: install curl | curl or wget of the image | curl or GNU wget |
| Weekly job | Yes | No | Yes, not tested | When the image has `crontab` |
| Tested on a box | OpenATV 8.0.1, 7.6, 6.4; OpenViX 6.9; OpenPLi 9.2 | VTi 16 | No | The original Vu+ image |

How the script knows the image, and where these facts come from: [Per image, in detail](reference.md#per-image-in-detail).

## Testing on a box

You can also use a local copy of the lists, for example on a box without internet or to test a change:

1. On a computer with a clone of this repository, make the script as one file and get the lists:

   ```
   sh clients/shell/bundle.sh > channel-lists-update.sh
   git fetch origin results
   mkdir lists && for f in satellites.xml cables.xml terrestrial.xml SHA256SUMS; do git show FETCH_HEAD:formats/enigma2/$f > lists/$f; done
   scp channel-lists-update.sh root@BOX:/tmp/ && scp -r lists root@BOX:/tmp/
   ```

2. On the box, look first, then install, then go back:

   ```
   sh /tmp/channel-lists-update.sh status              # the image, the tuners and the lists it would handle
   sh /tmp/channel-lists-update.sh -n -s /tmp/lists    # check the files, change nothing
   sh /tmp/channel-lists-update.sh -s /tmp/lists       # install
   sh /tmp/channel-lists-update.sh restore             # back to the lists of before
   ```

What to look at on each image: [Testing, in detail](reference.md#testing-in-detail).
