# Contribute scans from TVHeadend

Do you use TVHeadend? Then you can send the transponders it found to this project. You need a free GitHub account, Python 3.9 or
newer and git. It was tested with a made-up TVHeadend, not with a real one yet. So look at the dry run first, and tell us when
something is wrong.

- **It helps to confirm transponders.** TVHeadend keeps the FEC, modulation, roll-off and pilot you gave it, whatever it received. So
  such a scan only shows that a transponder is there, and which TSID and ONID it has. No other value counts:
  [Scans from TVHeadend](../how-it-works/receiver-scans.md#scans-from-tvheadend).
- **TVHeadend is only read.** Nothing in it changes.
- **Public:** your GitHub name and account number, the name and country you fill in, the date of the oldest scan, the transponders,
  and the channels on them.
- **Never sent:** the address of TVHeadend, its password, the names of your networks, recordings, or what you watch.

## Prepare

1. Get the project: `git clone --depth 1 https://github.com/kevinrossnl/dvb-tuning`, and go to the folder `dvb-tuning`.
2. Make a token for your fork: steps 1 to 4 of [GitHub access](tokens.md#recommended-a-fine-grained-token-for-your-fork-only).
3. Make a folder for the settings, for example `~/dvb-tuning-scan`, with two files that only you can read (`chmod 600`):
   - `channellistsupdate.token`: the token, on one line;
   - `scan.conf`:

   ```ini
   [upload]
   name = tvheadend
   region = NL
   ```

`name` is public, so use no name of a person or a room. `region` is your country, as a two-letter code. The other settings are in
[channellistsupdate.conf.example](../../clients/common/channellistsupdate.conf.example).

In TVHeadend, every satellite network needs its orbital position. Its muxes need a scan of the last 90 days with the result *OK*.
A user with admin rights is needed to read them.

## Look first, then send

```sh
export TVH_PASSWORD=...
python3 clients/common/scan_import.py --from-tvheadend http://localhost:9981 --user admin \
	--config ~/dvb-tuning-scan/scan.conf --dry-run --save scan.lamedb5
```

This sends nothing. It shows how many transponders and channels would go, and the description. The file `scan.lamedb5` has every
line.

Without `--dry-run` it shows the same, and asks `Send this?`. Only `yes` sends it. With a token for your fork only, you then open the
pull request once on github.com; the output gives the link.

| Option | |
|---|---|
| `--from-tvheadend URL` | The web address of TVHeadend |
| `--config FILE` | Your settings file |
| `--name NAME` | Another name than in the settings file |
| `--user NAME` | A TVHeadend user with admin rights (or `TVH_USER`). Without it there is no login |
| `--password-file FILE` | A file with the password on its first line. Without it the password comes from `TVH_PASSWORD` |
| `--dry-run` | Show what would go, send nothing |
| `--save FILE` | Also write the transponders and channels that go to this file |
| `--yes` | Send without the question, for cron |

**The password** is never saved or shown. An address with a password in it is refused. Is TVHeadend on another computer? Then use
`https://`, or a network you trust.

## What goes

- Only muxes with the scan result *OK* and a last scan of at most 90 days ago. The scan gets the date of the oldest of them,
  and counts for 90 days from then.
- FEC, modulation, roll-off and pilot go as "auto".
- DVB-S and DVB-S2. DVB-C, DVB-T and DVB-T2 only as below.
- At most one upload a day, and nothing when nothing changed.

## Cable and terrestrial (opt-in)

This is off until you switch it on. The rules and the warning are those of the
[plugin](contribute-scans.md#cable-and-terrestrial-opt-in): others can see roughly where you live, and it stays in the history.

Add this to `scan.conf`, and only the parts that you want to share:

```ini
only_satellite = no
share_cable = yes
cable_provider = Example Cable
share_terrestrial = yes
terrestrial_region = Example Region
```

Never fill in a town or a street. The next run without `--dry-run` shows the warning and asks you to type `yes`. Without that
answer only satellite goes. A dry run before it does not show the cable and terrestrial part.
