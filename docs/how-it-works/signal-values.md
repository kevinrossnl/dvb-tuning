# Signal values of receiver scans

From description format 2 on, a quick scan carries what the tuner measured for every
transponder it tuned, and the receiver says how big each dish is. The generator uses these values for three things, in
`dvbgen/signal.py`; a scan without them (format 1, the channel list of the box, the full scan) is read exactly as before.

```json
"dishes": [{"size": "75-80", "positions": [130, 192, 235, 282]}, {"size": "unknown", "positions": [-50], "motor": true}],
"signal": [{"pos": 192, "freq": 11229000, "pol": 1, "sr": 22000000, "lock": 1, "snr": 13.4, "sig": 71, "ber": 0},
           {"pos": 192, "freq": 11244000, "pol": 0, "sr": 27500000, "lock": 0, "sig": 18}]
```

- `dishes` (required in format 2): every dish with its size as chosen in the plugin: `45`, `60`, `65-70`, `75-80`,
  `85-90`, `100`, `120`, `>120` cm or `unknown` ("Don't know"), and the positions it receives. The plugin derives the
  dishes from the tuner configuration (a motor is one dish; positions of one tuner within 16 degrees are one
  multifeed dish; tuners that share positions, such as loop-through, "equal to" or unicable, share their dishes). That is
  the default; the user can put each satellite on another dish ("Satellites per dish", on the TV and the phone page),
  as long as every position is on exactly one dish.
- `signal` (optional): every tuned transponder, locked or not, with position, frequency (kHz), polarization, symbol
  rate and stream (`isid`, `plp`), `lock` (1/0), the SNR in dB (`snr`), the signal strength in % (`sig`) and the bit
  error rate (`ber`) as enigma2 reports them, coarse because the file is public: the SNR in steps of 0.5 dB, the
  strength in steps of 5 % and the bit error rate as 0 or a power of ten (the plugin rounds before the upload; the
  check refuses finer values) (`getFrontendStatus`: `tuner_signal_quality_db`, `tuner_signal_power`,
  `tuner_bit_error_rate`); a value the tuner does not report is left out. A locked entry must be a `t:` line of the
  `.lamedb5`; the pull request check refuses anything else.

- `tuner` (optional, also as one key of the description for the whole scan): the name the driver gives the tuner that made
  the lock, see [The tuner of a lock](#the-tuner-of-a-lock).

**The margin.** The margin of a lock is its SNR minus the SNR its modulation and code rate need: DVB-S2 from
ETSI EN 302 307-1, table 13 (ideal Es/N0 for quasi error free reception, normal frames: for example QPSK 3/4 4.03 dB,
8PSK 2/3 6.62 dB, 16APSK 3/4 10.21 dB); DVB-S from ETSI EN 300 421, table 2 (Eb/N0 after Viterbi, converted to Es/N0:
QPSK 3/4 6.91 dB). The modes DVB-S2X adds have no value in enigma2's tuning parameters, so a receiver can not report
them; their margin is unknown, which changes nothing. Real demodulators need a few tenths of a dB more than these ideal
values, which the edge below covers. A scan whose SNR readings do not fit at all (more than a quarter of its locks below
the SNR they need, a tuner that reports no real dB) is read as if it had no signal values.

1. **"Not seen" needs a good lock next to it.** "No receiver sees the line an open list has here" (on the page of a
   position under "Check these lines", report only) counts a
   scan with signal values only when it locked another transponder of the same position, polarization and LNB band
   (C, Ku low, Ku high, Ka) with at least 3 dB margin (`--absence-margin-db`). Otherwise the dish or that LNB band may
   simply not receive the line, and its absence says nothing. A scan without signal values counts as before.
2. **Weight by margin.** A lock with less than 1 dB margin (`--signal-edge-db`) keeps half its weight
   (`--signal-edge-factor 0.5`); a lock below the SNR its carrier needs is no vote and no confirmation, only a proposal
   in the report. A lock with a good margin, or with an unknown margin, keeps its full weight. Half rather than nothing
   for the edge: a lock on the edge is still a lock (the demodulator decoded the carrier and reported its parameters),
   but it is the first to go in rain or with another LNB, so two such scans should not outvote a source that is sure.
   The section "Signal values of receiver scans" of `reports/satellites.md` lists the locks below the SNR needed, and margins that do not
   fit the dish size: normalised to an 80 cm dish (20 log10 of the diameter ratio), more than 8 dB away from the other
   accounts on the same transponder (only with 3 accounts or more; information only). A dish of unknown size is never
   compared with other receivers: its values only count within its own scan (points 1 and 2).
3. **Reception per country and dish size.** `satellites-reception.json` (and a short `satellites-reception.md`) on the
   `results` branch: per transponder of `satellites.xml`, country and dish band (up to 60 cm, 65-80 cm, 85-100 cm,
   120 cm and more) the number of accounts and receivers that tried it, how many locked it and the median margin of the
   locks (rounded to 0.5 dB; each account first gives the median of its own receivers). A cell is only published with
   receivers of at least 3 different accounts (`--reception-min-accounts`, never less than 3). Nothing per receiver,
   no account names and no scan dates; only the country the receiver already gives and the dish band. Scans with an
   unknown dish, without signal values or with SNR readings that do not fit are left out. The plugin may use it later
   (for example "most receivers in your country with your dish size receive this transponder"). The file is published
   on every run, also while no cell has receivers of 3 accounts yet: then `cells` is empty and `satellites-reception.md`
   says "No cell has receivers of 3 accounts yet." (kept with that explanation). Format 1, all keys always there:

   ```json
   {"format": 1, "generated": "2026-12-18", "min_accounts": 3, "scan_max_age_days": 90,
    "dish_bands": ["up to 60 cm", "65-80 cm", "85-100 cm", "120 cm and more"],
    "cells": [{"position": 192, "frequency": 10744, "polarization": "H", "symbol_rate": 22000, "country": "NL",
      "dish": "65-80 cm", "accounts": 3, "boxes": 4, "locked": 4, "median_margin_db": 6.5}]}
   ```

   A cell also has `is_id` and `t2mi_plp_id` when the transponder has them; `median_margin_db` is null without a lock
   with a margin.

**What signal values can not do (the trust model stays).** Signal values only ever lower the weight of a lock or keep
a missing line from counting as gone; they never raise a weight above what the scan has without them. So:

- an account that is not trusted still changes nothing on its own, whatever its values say (an excellent SNR is no
  vote); a trusted account with poor margins weighs less, never more;
- "not seen" is only a report line; nothing is removed because receivers do not see it. A fake scan with good locks
  next to a line can at most put that line on the list of candidates to check;
- faked values that do not fit (a lock far below the SNR needed, margins that do not fit the dish) are listed in the
  report; a scan whose SNR readings do not fit is read without them;
- the reception file is information only (nothing in the output depends on it). Someone with three accounts older
  than 30 days could shift a cell; the cells name how many accounts they rest on, and a maintainer can block accounts
  (`inputs/denylist.json`) as for any scan;
- privacy: the scan files themselves are public, as before, and now hold the measured values per transponder (coarse:
  0.5 dB, 5 %, the bit error rate as a power of ten), the dish sizes and the country. They say nothing more precise about where a receiver is than the country and the satellites
  it receives; the reception file adds only aggregates of 3 accounts or more, without dates.

## The tuner of a lock

Most demodulators only lock with the right system, modulation and FEC in the request, so their lock confirms these values.
Some search them: they also lock with wrong ones, and may report the requested values back. Their lock proves that
the transponder is there, not the values they repeat. `dvbgen/tuners.py` lists the tuner types that do this with those values,
by chip, each after a measurement on known transponders; never a receiver by name. Now: `AVL6222`, which reports the FEC
it measured but repeats the system and modulation, so its FEC counts in full.

A scan gives the tuner with `"tuner": "Vuplus DVB-S NIM(AVL6222)"` (at most 40 letters, digits, spaces and `( ) . / _ + -`): in an
entry of `signal` for that lock, or in the description for the whole scan (also without `signal`); the entry goes first.
For a lock of a listed type:

- the vote on the listed fields (`AVL6222`: `system` and `modulation`) counts a quarter of the weight (`Config.searched_factor`): with weight 3 that is
  0.75, less than any other source, so it decides only when no other source gives a value;
- within one account a lock of another tuner decides these fields;
- the margin is unknown, because the SNR the carrier needs depends on the modulation too;
- the frequency, symbol rate and the confirmation of the transponder count as before.

A scan without `tuner`, or with a type that is not listed, is read as before.
