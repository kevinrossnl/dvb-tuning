# Transponder lists in the signal

Operators broadcast, in the clear, which transponders they use: the NIT (network information table), and for M7 Group also
FastScan. This page says who reads them, how, and which rows to believe. There are two readers:

- **The plugin**, during a scan: `clients/enigma2/plugin/ChannelListsUpdate/si.py`. It gives the source `receiver-si`.
- **The maintainers' test receiver**, which makes the feed `sat-si`. Its program is not in this repository.

## What the plugin reads

Only the PAT (for the TSID) and the NIT actual of the transponder a tuner is locked on; no services and no FastScan. It needs no
enigma2: it opens filters on a demux of the box and never waits. It stops when it has the own row, 10.5 seconds after the start
when the network was heard without that row, and after 20 seconds at the latest.

The own row is the one with the TSID of the PAT that also fits what the tuner is locked on:

- satellite: the same polarization, a position within 0.5°, the same stream, and a frequency within half the symbol rate (at least
  3 MHz);
- cable: a frequency within 1 MHz;
- terrestrial: the same system. A network often names no frequency or that of another transmitter; then the row goes without it.

Without such a row there is no result. The receiver sends the rows with its scan
([what is uploaded](../plugin/what-is-uploaded.md)), and `dvbgen/receiver_si.py` checks them again.

## What the test receiver reads

| Table | PID | Table ID | Wait |
|---|---|---|---|
| PAT: the TSID of this transponder | 0 | 0x00 | about 1 second |
| SDT actual: its ONID, TSID and services | 17 | 0x42 | 2 to 3 seconds |
| NIT actual: the list of its network | 16 | 0x40 | 10 seconds is the rule, 28.2E takes 17: wait up to 22 seconds, stop when every section came in |
| FastScan of M7 Group | 900 to 960, 30, 31 | 0xBC, 0xBD | only on 12515 H (19.2E) or 12070 H (23.5E) |

Only these tables: nothing about encryption, no scrambled content.

## Which rows the feed `sat-si` takes

A list of many transponders gets old: in December 2026 a tenth of the transponders on 19.2E still sent an old list, and the
lists on 13.0E contradict each other. The row with which a transponder describes **itself** is about the signal it is sent
on, and is right far more often. So, for every transponder a tuner is locked on:

1. **Own IDs**: the TSID of the PAT and the ONID and TSID of the SDT actual. Missing, or the two name different
   transport streams: no result.
2. **Own row**: in the NIT actual, the row with exactly these IDs. No such row: no result.
3. **It must fit** what the tuner is locked on: position, polarization, frequency within 2 MHz (and half the bandwidth),
   symbol rate. A row that does not fit is part of a list copied from another transponder: no result.

Measured on 2026-12-22 on 13.0E, 19.2E, 23.5E and 28.2E: 211 of 238 locked transponders had an own row that fits, all with the symbol rate, FEC,
system and modulation of the lock. Step 3 caught the three rows that do not fit, all on 13.0E.

## What a row is worth

- It is **what the operator says**, not a measurement. Keep it apart from what the tuner reports.
- Every receiver on the same transponder reads the same text, so all of them together are one voice, however many send it.
- It confirms a transponder that another source has; it adds nothing by itself and its absence removes nothing
  ([sources and weights](../how-it-works/sources-and-weights.md)).
- A transponder that a list names and `satellites.xml` does not have is only a hint. It counts after an own measurement: a lock
  with the values of the row, on a tuner that does not find them itself ([the tuner of a lock](../how-it-works/signal-values.md#the-tuner-of-a-lock)),
  and the same ONID and TSID in its PAT and SDT. No lock proves nothing.
- It is no new transponder when it is one of the list with its frequency rounded differently, or overlaps one.
- The feed also says what a transponder is for by its own service list: `data` (no television or radio), `test` (every service says
  so in its name) or `unknown`. Such a transponder is kept with a [status](satellites.md) and does not go into the lists.
