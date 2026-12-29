# What is uploaded

A contribution is two files per receiver, in `inputs/receivers/<account>/` of the `main` branch:

- `<name>.lamedb5`: the transponders, and the channels on them;
- `<name>.json`: a short description of the receiver and the scan.

The first upload of an account also writes `account.json`. The plugin never writes anything outside this folder.

`<account>` is the GitHub user of the token, and `<name>` the name of the receiver. **Everything in these files is
public.** How they get there: [GitHub: sign-in, uploads and pull requests](github.md).

Never in these files: an IP address, a host name, the serial number, a token, what you watch, recordings, bouquets, or
anything about a subscription or a card.

## The files

### account.json

`id` and `login`: the number and the name of the GitHub account. With the number, an account stays the same after it gets
another name. See [Receiver scans](../how-it-works/receiver-scans.md).

### name.json

| Key | Meaning |
|---|---|
| `name` | The name of the receiver: 2-32 characters `a-z`, `0-9` and `-` |
| `contributor` | The GitHub user of the token |
| `region` | The country as an ISO 3166-1 code, for example `NL` |
| `positions` | The positions of the transponders, in tenths of a degree; west is negative |
| `scanned` | The date of the scan |
| `tool` | `plugin` or `cron`; `tvheadend` for a [scan from TVHeadend](../how-it-works/receiver-scans.md#scans-from-tvheadend) |
| `format`, `version` | The format of this file, and the version of the plugin |
| `dishes` | Format 2: every dish with its size and positions |
| `signal` | Format 2, after a quick scan: the signal values per transponder |
| `tuner` | The name the driver gives the tuner, for example `Vuplus DVB-S NIM(AVL6222)`; at most 40 characters |
| `si` | [What the provider broadcasts](#what-the-provider-broadcasts) about the transponders, when the scan could read it |
| `dish` | Format 1 only: the dish as free text |
| `opt_in`, `cable`, `terrestrial` | Only with the [opt-in](#cable-and-terrestrial-opt-in): the country, and the provider or region |

`signal` has the position, frequency, polarization, symbol rate, stream, lock, SNR, signal strength and bit error rate.
The values are rounded before the upload: SNR to 0.5 dB, strength to 5 %, and the bit error rate to a power of ten. See
[Signal values of receiver scans](../how-it-works/signal-values.md).

Without a chosen name the plugin uses the model of the box, for example `vusolo4k`. When your account already has a box
with that name, it becomes `vusolo4k-2`. Never use the name of a room or a person.

### name.lamedb5

- A `t:` line per satellite transponder, sorted, so that a new upload only changes the lines that changed.
- The `s:` lines of the [channels](#services-channels) on them, and their channel numbers (`l:` lines).
- Cable and terrestrial transponders, only with their opt-in.

The generator reads it with `dvbgen/sources/lamedb.py`. The file may be at most 640 KB. A satellite channel list of about
4000 channels takes some 200 KB.

`scripts/checks/receiver_pr.py` checks both files in every pull request.

## When nothing is uploaded

- **Nothing really changed.** A transponder within 1 MHz and 0.5 % symbol rate, with otherwise the same values, keeps its
  old line. A new scan date or new signal values alone are no change.
- **Already uploaded today.** A receiver uploads at most once a day.
- **Another run is busy.** One update, upload or restore runs at a time.

`upload-state.json` keeps the last upload and an ID of the box. The ID is a hash of the MAC address and a random salt, and
is never uploaded. So a copy of `/etc/enigma2` on another box counts as another box.

## What the provider broadcasts

Every transponder carries a network information table (NIT, EN 300 468) that is not encrypted. Receivers use it to find
the transponders of a network. The scan reads it (`si.py`) and keeps one row per transponder: the one in which the
transponder describes itself. The row must fit the lock: the same TSID, ONID, polarization and frequency.

| `type` | Keys |
|---|---|
| `s` satellite | `tsid`, `onid`, `nid` (network), `pos` (tenths of a degree, west negative), `freq` (kHz), `pol`, `sr`, `fec`, `sys`, `mod`; optional `isid`, `pls` |
| `c` cable | `tsid`, `onid`, `nid`, `freq` (kHz), `sr`, `fec`, `mod` |
| `t` terrestrial | `tsid`, `onid`, `nid`, `sys` (0 DVB-T, 1 DVB-T2); optional `freq` (Hz), `bw`, `con`, `hp`, `lp`, `gi`, `tm`, `hi`, `plp`, `t2id` |

- **Not in it:** names, channels, cell IDs of transmitters, times, and anything about encryption, a subscription or a card.
- Cable and terrestrial rows only go along with their opt-in.
- A terrestrial network often names no frequency, or that of another transmitter. The row then has no `freq`.
- A new or changed row is a reason to upload. A row that was not heard this time is not.

How these rows count: [sources and weights](../how-it-works/sources-and-weights.md).

## Services (channels)

An entry of a bouquet only works with the exact IDs and namespace that enigma2 stored. So the upload has the channels of
the uploaded transponders too. They come from the channel list of the box, `/etc/enigma2/lamedb5`. The project publishes
them per position, provider or region: [Services](../data/services.md).

**Sent per channel:**

```
s:SID:NAMESPACE:TSID:ONID:TYPE:0:0,"name"[,p:provider]
l:SID:NAMESPACE:TSID:ONID:NUMBER
```

The `l:` line is the channel number that the network broadcasts. Only OpenATV keeps it (`/etc/enigma2/lcndb`).

**Never sent:**

- cached PIDs (`c:`), CA IDs (`C:`) and flags (`f:`);
- the channel numbers you chose yourself;
- channels without a name, and channels of transponders that are not uploaded.

**Checks.** The plugin applies the rules of the pull request check first, and leaves out what does not pass. `--dry-run`
lists it. See [From receivers](../data/services.md#from-receivers) for the rules.

**The switch.** "Send the channels too" is on by default. It is on the consent screen and on Contribute scans on the TV
(switching it on there asks first), and on the phone page. In
the settings file it is `services` in `[upload]`, on the command line `--no-services`.

## Cable and terrestrial: opt-in

A satellite scan says nothing about where a receiver is. **A cable or terrestrial scan does:** the provider, the region
and the frequencies point at a region, sometimes a town. So this is off by default. It is sent only when all of this is
true:

1. The opt-in is on: `share_cable = yes` or `share_terrestrial = yes`.
2. `only_satellite = no`. The screens set this together with the opt-in. In the settings file and on the command line you
   need both: `--share-cable --no-only-satellite`.
3. The box has a tuner for it (`/proc/bus/nim_sockets`). A channel list copied from another box is not a scan of this one.
4. The scan type is the quick scan or the channel list of the box. The full scan only scans satellites.
5. Somebody agreed to [the warning](#the-warning) on this box.

### The warning

It says: "This becomes public on GitHub: your account, your country and your cable provider or transmitter region. From
that, others can see roughly where you live. It stays in the history, also when you stop later." The TV shows it with No as the default. The
phone page wants a tick, and without a login also a Yes on the TV. The command line shows it and wants the word `yes`.

### The settings alone share nothing

The Yes is not in the settings file but in `share-agreed.json`, next to `state_file`, with the ID
of the box. So a copied or imported settings file switches nothing on: the TV asks when Contribute scans opens. Without a terminal, for
example in cron, the command line sends only the satellites and says why. Switching off takes the Yes back.

The description then has the country, and the provider or region. The name comes from `cable_provider` or
`terrestrial_region`. When that is empty, it is the provider that more than half of the channels name. Never a town: 1-40
letters, digits, spaces and `. & + ' ( ) -`. A maintainer reads a new or changed name before the merge.

After the merge the lines go into `cables.xml` or `terrestrial.xml`, and the channels into `services/`. Receivers alone
need two accounts. See [From receivers](../data/services.md#from-receivers).

**A lock without proof does not count.** A cable or terrestrial line with TSID and ONID 0 and without channels only shows
that the driver reported a lock. Some drivers do that where there is no signal. Such a line is not refused, but the
generator does not use it.

## How a scan is contributed

See [GitHub: sign-in, uploads and pull requests](github.md#how-a-scan-is-contributed).
