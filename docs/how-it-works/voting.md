# Matching and voting

Several sources list the same transponder, and they do not always agree. This page says when a transponder comes into `satellites.xml`, and
which values it gets. Cable and terrestrial use the same vote with a few other rules:
[Cable and terrestrial](cables-terrestrial.md#matching-and-vote).

## An example

Three sources list one transponder. They agree on everything except the FEC:

| Source | Weight | FEC it gives |
|---|---:|---|
| LyngSat | 1.5 | 3/4 |
| KingOfSat | 1 | 5/6 |
| a channel list | 1.5 | 5/6 |

- **It is in the list**, because LyngSat has it.
- **The FEC is 5/6**: 1 + 1.5 = 2.5 for 5/6, against 1.5 for 3/4.

Without LyngSat it would also be in: the other two weigh 2.5 together, and 2 is enough. With only KingOfSat it would stay out.

## The two rules

1. **Is the transponder in the list?** Yes, when LyngSat lists it, or when its sources weigh 2 or more together.
2. **Which value wins?** Per field, the value with the most weight.

**The weights** are in [Sources and weights](sources-and-weights.md). An old line weighs less: half for every year since the source last
changed it, when the source gives that date. An old line of LyngSat stays in the list, but its values lose sooner.

**Where another rule comes in:**

| Case | In short |
|---|---|
| [Two values weigh the same](#ties) | the value of LyngSat wins |
| [Receiver scans](#receiver-scans) | all scans together weigh at most 3; one unknown account changes nothing |
| [Texts from the signal](#confirming-sources) | they only support another source |
| [The same frequency with H and V](#polarization-conflicts) | how many sources list each side decides which one stays, or both |
| [A position written in another way](#positions) | it moves to the nearest known position |

The rest of this page has the details.

## The steps of a run

1. **Read.** One adapter per source type (`dvbgen/sources/`) turns a source into observations (`dvbgen/model.py`).
2. **Match.** Lines of the same transponder come together in one group ([Matching](#matching)).
3. **Vote.** Every group gets its values and is in or out (the two rules).
4. **Align the positions** ([Positions](#positions)).
5. **Check new positions.** The [position gate](position-check.md#the-position-gate) holds back a new position without a
   known satellite.
6. **Report.** `reports/` of the `results` branch for people, and [`provenance/`](../data/metadata.md#provenance) with the source of
   every value.

## Matching

Two lines are the same transponder (`dvbgen/combine.py`) when all of this is true:

- the position, polarization, MIS and PLP are equal;
- the frequencies are at most 1 MHz (C band) or 2 MHz (Ku and Ka band) apart;
- the frequencies are at most half the bandwidth of the wider carrier apart (symbol rate x 1.35 / 2);
- one symbol rate is at most 1.5 times the other. A narrow carrier next to a wide transponder is another carrier.

A source can list several lines near one frequency, with another symbol rate, FEC or system. Those stay apart. Every line
joins the closest group that has no line of its own source yet, the heaviest lines first.

Two groups can end with exactly the same values. They become one line, with the sources of both. This happens when a source
lists an old and a new line near one frequency.

**Small differences are no disagreement:** symbol rates within 0.5 % and frequencies within 1 MHz count as equal.

**PLS is written one way.** A root code becomes its gold code. Gold code 0 is the default and is left out, as in enigma2
(`normalize_pls` in `dvbgen/model.py`). So no PLS is also a value: gold code 0.

## Ties

Two values can have exactly the same weight, for example LyngSat 1.5 against a channel list 1.5. Then LyngSat's
value wins.

- This decides only an exact tie. It is no higher weight, and it does not change which transponders are in.
- It does not count when a receiver scan or a correction is in the tie.
- A field that LyngSat leaves empty, such as a missing T2MI PID, wins nothing. No PLS is a value and can win.
- Without LyngSat in the tie, the first value as text wins.

The page of the position says "tie: lyngsat decides", and `provenance/satellites/<position>.json` has it under `tie_break`. The setting is
`dvbgen combine --tie-break` (default `lyngsat`).

## Receiver scans

All scans together are one source of at most weight 3, and one unknown account changes nothing:
[How scans count](receiver-scans.md#how-scans-count).

Some tuners find the modulation and system themselves. In the vote on these two fields their lock has a quarter of its weight:
[The tuner of a lock](signal-values.md#the-tuner-of-a-lock).

## Confirming sources

`sat-si` and `receiver-si` are texts from the signal itself. They only support what another source says: a transponder or a
value that only they give has weight 0. See [The operators' lists only confirm](sources-and-weights.md#the-operators-lists-only-confirm).

## Polarization conflicts

Matching keeps H and V (and L and R) apart. So a source with the wrong polarization would give a second transponder. The
generator looks at every two transponders with the same position, frequency and symbol rate, and another polarization:

| Case | Result |
|---|---|
| at least two independent sources each list both | a real pair: both stay |
| one side has only one independent source | that side is left out |
| both sides have one source | the lighter side is left out; with equal weight both stay |
| both sides have several sources | both stay |

Except for a real pair, the page of the position has them in `reports/`. A side that was left out is under "Not in the list". Two sides
that both stay are under "Check these lines". Receiver scans count as one source here.

## Positions

Sources round positions in their own way (4.8E or 4.9E). A position the reference does not have moves to the nearest
reference position within 0.3 degrees. `reports/satellites.md` lists it under "Positions aligned". The reference is, in this order:

1. the previous output;
2. for a new position: the position of the sources that is nearest to an active satellite, else to an ITU filing.

A receiver scan or a feed is never the reference, so no single contribution can move the positions of all sources. Without
the CelesTrak data step 2 is skipped.

An enigma2 receiver stores the position of its own `satellites.xml` entry, also for a transponder it found through the NIT.
The C band of a position is stored one step further out: 37.5W as -376.

## The report

The report (`dvbgen/report.py`) shows per source the totals, and per satellite which sources gave its transponders. It lists
what needs a look:

- fields the sources disagree on, with every value and who said it;
- polarization conflicts, and satellite names that differ;
- positions a source does not have, and transponders of one source only;
- **lines of LyngSat that no receiver sees**.

The last one is a line of LyngSat that the vote replaced, on a position a scan covers, and that no receiver
reports. For example 11595 V 30000 on 28.2E, where the receivers report 11597 V 23000. A quick scan only tunes known lines, so
no receiver locked it. It is a candidate to check, no proof that the transponder is gone.
