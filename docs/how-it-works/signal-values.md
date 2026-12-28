# Signal values of receiver scans

A quick scan can carry what the tuner measured for every transponder it tuned, and how big each dish is. The generator uses these values
to weigh a poor lock less, to judge a transponder that was not seen, and to publish what receivers can receive. They never give a scan more
weight than it has without them.

The values are in a scan from description format 2 on. A scan without them is read exactly as before: format 1, the channel list of the
box, and the full scan. Code: `dvbgen/signal.py`.

## What a scan gives

```json
"dishes": [{"size": "75-80", "positions": [130, 192, 235, 282]}, {"size": "unknown", "positions": [-50], "motor": true}],
"signal": [{"pos": 192, "freq": 11229000, "pol": 1, "sr": 22000000, "lock": 1, "snr": 13.4, "sig": 71, "ber": 0},
           {"pos": 192, "freq": 11244000, "pol": 0, "sr": 27500000, "lock": 0, "sig": 18}]
```

| Key | Required | What |
|---|---|---|
| `dishes` | in format 2 | every dish, with its size and the positions it receives |
| `signal` | no | every tuned transponder, locked or not |
| `tuner` | no | the name the driver gives the tuner that made the lock: [the tuner of a lock](#the-tuner-of-a-lock) |

### Dishes

The size is the one chosen in the plugin: `45`, `60`, `65-70`, `75-80`, `85-90`, `100`, `120`, `>120` cm, or `unknown` ("Don't know").

By default the plugin derives the dishes from the tuner configuration:

- a motor is one dish;
- positions of one tuner within 16 degrees are one multifeed dish;
- tuners that share positions share their dishes, such as loop-through, "equal to" or unicable.

The user can put each satellite on another dish, with "Satellites per dish" on the TV and the phone page. Every position must be on exactly
one dish.

### Signal

| Key | Value | Published in steps of | From `getFrontendStatus` of enigma2 |
|---|---|---|---|
| `pos`, `freq`, `pol`, `sr` | position, frequency (kHz), polarization, symbol rate | | |
| `isid`, `plp` | the stream | | |
| `lock` | 1 or 0 | | |
| `snr` | the SNR in dB | 0.5 dB | `tuner_signal_quality_db` |
| `sig` | the signal strength in % | 5 % | `tuner_signal_power` |
| `ber` | the bit error rate | 0 or a power of ten | `tuner_bit_error_rate` |

- The steps are coarse because the file is public. The plugin rounds before the upload, and the check refuses finer values.
- A value the tuner does not report is left out.
- A locked entry must be a `t:` line of the `.lamedb5`. The check of the pull request refuses anything else.

## The margin

The margin of a lock is its SNR minus the SNR that its modulation and code rate need. The SNR needed comes from the standards:

| System | Standard | Examples |
|---|---|---|
| DVB-S2 | ETSI EN 302 307-1, table 13: ideal Es/N0 for quasi error free reception, normal frames | QPSK 3/4 4.03 dB, 8PSK 2/3 6.62 dB, 16APSK 3/4 10.21 dB |
| DVB-S | ETSI EN 300 421, table 2: Eb/N0 after Viterbi, converted to Es/N0 | QPSK 3/4 6.91 dB |

- **Ideal values.** Real demodulators need a few tenths of a dB more. The [edge of 1 dB](#a-poor-lock-weighs-less) covers that.
- **DVB-S2X.** The modes it adds have no value in the tuning parameters of enigma2, so a receiver can not report them. Their margin is
  unknown, which changes nothing.
- **Readings that do not fit.** Some tuners report no real dB. When more than a quarter of the locks of a scan are below the SNR they need,
  the scan is read as if it had no signal values.

## What the generator does with it

### "Not seen" needs a good lock next to it

The page of a position has the line "No receiver sees the line an open list has here", under "Check these lines". It is only a report.

A scan with signal values counts for it only when it locked another transponder with at least 3 dB margin (`--absence-margin-db`). That
transponder must have the same position, polarization and LNB band (C, Ku low, Ku high or Ka). Otherwise the dish or that LNB band may simply
not receive the line, and its absence says nothing.

A scan without signal values counts as before.

### A poor lock weighs less

| Margin of the lock | What it counts |
|---|---|
| good, or unknown | its full weight |
| less than 1 dB (`--signal-edge-db`) | half its weight (`--signal-edge-factor 0.5`) |
| below 0: less SNR than the carrier needs | no vote and no confirmation, only a proposal in the report |

Why half at the edge, and not nothing? It is still a lock: the demodulator decoded the carrier and reported its parameters. But it is the
first to go in rain or with another LNB. So two such scans should not outvote a source that is sure.

The section "Signal values of receiver scans" of `reports/satellites.md` lists:

- the locks below the SNR needed;
- the margins that do not fit the dish size. The margin is normalised to an 80 cm dish (20 log10 of the diameter ratio). It does not fit
  when it is more than 8 dB away from the other accounts on the same transponder. This needs 3 accounts or more, and is information only.

A dish of unknown size is never compared with other receivers. Its values only count within its own scan.

### Reception per country and dish size

Every run writes `satellites-reception.json`, and a short `satellites-reception.md`, on the `results` branch. A cell is one transponder of
`satellites.xml`, one country and one band of dish sizes: up to 60 cm, 65-80 cm, 85-100 cm, or 120 cm and more. It has:

- the number of accounts and receivers that tried it;
- how many receivers locked it;
- the median margin of the locks, rounded to 0.5 dB. Each account first gives the median of its own receivers.

**Privacy.** A cell is only published with receivers of at least 3 different accounts (`--reception-min-accounts`, never less than 3). The
file has nothing per receiver, no account names and no scan dates. It only has the band of the dish and the country, which the receiver
already gives.

**Left out** are scans with an unknown dish, without signal values, or with SNR readings that do not fit.

The file is there also while no cell has receivers of 3 accounts yet. Then `cells` is empty, and `satellites-reception.md` says "No cell has
receivers of 3 accounts yet." The plugin may use the file later, for example for "most receivers in your country with your dish size receive
this transponder".

This is format 1 of the file. All its keys are always there:

```json
{"format": 1, "generated": "2026-12-18", "min_accounts": 3, "scan_max_age_days": 90,
 "dish_bands": ["up to 60 cm", "65-80 cm", "85-100 cm", "120 cm and more"],
 "cells": [{"position": 192, "frequency": 10744, "polarization": "H", "symbol_rate": 22000, "country": "NL",
   "dish": "65-80 cm", "accounts": 3, "boxes": 4, "locked": 4, "median_margin_db": 6.5}]}
```

A cell also has `is_id` and `t2mi_plp_id` when the transponder has them. `median_margin_db` is null without a lock with a margin.

## What signal values can not do

The trust in an account stays what it is. Signal values only lower the weight of a lock, or keep a missing line from counting as gone. They
never raise a weight above what the scan has without them.

- **An account that is not trusted** still changes nothing on its own, whatever its values say. An excellent SNR is no vote.
- **A trusted account** with poor margins weighs less, never more.
- **"Not seen"** is only a line in a report. Nothing is removed because receivers do not see it. A fake scan with good locks next to a line can
  at most put that line on the list of candidates to check.
- **Faked values that do not fit** are listed in the report: a lock far below the SNR needed, or margins that do not fit the dish. A scan
  whose SNR readings do not fit is read without them.
- **The reception file** is information only: nothing in the output depends on it. Someone with three accounts older than 30 days could
  shift a cell. The cells say how many accounts they rest on, and a maintainer can block accounts (`inputs/denylist.json`), as for any scan.

**What becomes public.** The scan files are public. They hold the coarse values per transponder, the dish sizes and the country. About the
place of a receiver they say nothing more precise than the country and the satellites it receives. The reception file adds only totals of
3 accounts or more, without dates.

## The tuner of a lock

Most demodulators only lock with the right system, modulation and FEC in the request, so their lock confirms these values.

Some search for them: they also lock with wrong ones, and may report the requested values back. Their lock proves that the transponder is
there, not the values they repeat. `dvbgen/tuners.py` lists the tuner types that do this, by chip and never as one receiver by name, with
the values they repeat. Each is there after a measurement on known transponders.

| Listed now | Repeats | Measures itself, so it counts in full |
|---|---|---|
| `AVL6222` | `system` and `modulation` | the FEC |

**In a scan** the tuner is for example `"tuner": "Vuplus DVB-S NIM(AVL6222)"`: at most 40 letters, digits, spaces and `( ) . / _ + -`. It is
in an entry of `signal` for that lock, or in the description for the whole scan, also without `signal`. The entry goes first.

**For a lock of a listed type:**

- The vote on the listed fields counts a quarter of the weight (`Config.searched_factor`). With weight 3 that is 0.75, less than any other
  source. So it decides only when no other source gives a value.
- Within one account a lock of another tuner decides these fields.
- The margin is unknown, because the SNR the carrier needs depends on the modulation too.
- The frequency, the symbol rate and the confirmation of the transponder count as before.

A scan without `tuner`, or with a type that is not listed, is read as before.
