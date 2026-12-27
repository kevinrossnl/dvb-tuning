# Cable and terrestrial: official lists, feeds and receivers

What the official frequency lists and the receiver scans do in `cables.xml` and `terrestrial.xml`. The start page is
[Cable and terrestrial](cables-terrestrial.md).

## Two uses of the official lists

| | The feeds | The check |
|---|---|---|
| What | every line of an official source, per region or provider | the channels per country, compared with `terrestrial.xml` |
| Sources | all in `dvbgen/official/registry.py` | Ofcom (GB), ČTÚ (CZ), Traficom (FI), MTDFP (ES) |
| Changes the output | only when the feeds vote | never |
| Where to see it | `reports/sources.md`: "Cable feeds of official sources", "Terrestrial feeds of official sources" | `reports/terrestrial.md`: "Official terrestrial frequencies"; each line on the page of its country, under "Check these lines" |

The check asks no source itself: it reads the feeds of the run. So `cables-terrestrial-sources` asks every source at most once a
week.

- **Where the feeds come from**, their terms and attribution: [Sources and attribution](../sources/attribution.md).
- **When they vote** and with which weight: [Voting](../sources/cables-terrestrial-official.md#voting). By default they do not
  vote; `CABLES_TERRESTRIAL_FEEDS_VOTE` = `on` switches it on.
- **The result as JSON**: [terrestrial-official.json](../sources/cables-terrestrial-official.md#terrestrial-officialjson).

A feed also protects its own lines: a line above the [band limit](cables-terrestrial-values.md#band-limits) stays when a feed of
that country has it, whether the feeds vote or not.

## Complete lists

Some official lists name every channel of a country. We call them **complete**. In the regions of a complete list, a line that
only the open lists give is old, so it leaves after `REMOVE_AFTER_DAYS` days.

This works only while the feeds vote, the list is at most 45 days old (`COMPLETE_FEED_MAX_AGE_DAYS`) and it passes the guard.
[Which lists are complete, and why](../sources/cables-terrestrial-feeds.md#terrestrial). All the rules: [Complete
lists](../sources/cables-terrestrial-official.md#complete-lists).

## Operators

Who runs the networks per country is kept by hand in `curated/cables/operators.json` and `curated/terrestrial/operators.json`.
The generator does not read them: [Cable and terrestrial operators](../sources/operators.md).

## Receiver scans

A provider or region shows roughly where someone lives. So the plugin sends cable and terrestrial scans only with
[an opt-in of their own](../plugin/what-is-uploaded.md#cable-and-terrestrial-opt-in). The pull request check and the generator
both look for it in the description of the scan. Without it only the satellite lines are read.

- **Network.** The country and the provider or region of the description give the key. A receiver in AT with "Beispielnetz" is
  `AT-beispielnetz`, the same network as `Beispielnetz (AT)` of a `cables.xml`. Another spelling gives a network of its own.
- **Name.** The one of the heaviest open list, else the one of the receivers.
- **Vote.** One group of weight 3, [as for satellite](receiver-scans.md#how-scans-count). A line that only receivers give needs 2
  accounts.
- **Inversion** is always read as auto. The tuner found it, and that says nothing about the network.
- **Services** go to `services/cables/<network>/` and `services/terrestrial/<network>/`, with the
  [rules of the satellite services](../data/services.md#how-the-generator-decides).

**Privacy:** the pages about cable and terrestrial never name a receiver or an account. They say "receivers (n)", or "receivers of 1
account only" as the reason a line was left out.
