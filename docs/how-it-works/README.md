# How it works

No single source is the truth. The generator reads what every source says about a transponder, takes every value by a
weighted vote, and reports where the sources disagree. The `satellites.xml` it writes has exactly the layout of the
files of the enigma2 images, so nothing changes for enigma2.

```mermaid
flowchart LR
    scans["Receiver scans<br/>(contributed by pull request)"] --> vote["Weighted vote<br/>per transponder"]
    open["Open lists<br/>channel lists (HansSettings);<br/>dtv-scan-tables"] --> vote
    feeds["Feeds<br/>processed LyngSat and KingOfSat data"] --> vote
    vote --> checks["Checks"]
    checks --> xml["satellites.xml"]
    vote --> report["Report of the differences"]
```

## Read this first

1. [Matching and voting](voting.md): when a transponder is in the list, and which value wins
2. [Sources and weights](sources-and-weights.md): which sources count and how much
3. [Checks before publishing](checks.md): what stops a run
4. [When a transponder leaves](retention.md): how long a line stays after its sources drop it
5. [Results and branches](results-and-branches.md): when the workflow runs and where the files are

## Satellite

- [Receiver scans and the pull request check](receiver-scans.md): how a contributed scan is checked and counted
- [Signal values of receiver scans](signal-values.md): SNR, margin and the reception report
- [Position check](position-check.md): orbital positions against ITU, CelesTrak and the operators

## Cable, terrestrial and ATSC

- [Cable and terrestrial](cables-terrestrial.md): what is in `cables.xml` and `terrestrial.xml`, the sources and the vote
- [Regions and their names](cables-terrestrial-regions.md): regions per country, stable IDs, old and new names
- [Values and band limits](cables-terrestrial-values.md): DVB-T or DVB-T2, PLP, cable FEC, channels no longer in use
- [Official lists, feeds and receivers](cables-terrestrial-inputs.md): what the official lists and receiver scans do
- [What our lists have more than the image's](list-format.md): the ID, the old names and the channel plan of a region
- [Channel plans](channel-plans.md): which TV channel has which frequency, per country
- [Lists to search every channel](scan-lists.md): the scan lists per country and for any country
- [ATSC](atsc.md): atsc.xml, the channels per country and the cable rasters of North America

## Reference

- [Lists per country and per position](lists-per-country.md): the parts of the lists, `index.json` and the choice on the receiver
- [One file per source](per-source-files.md): a `satellites.xml` per source in the results
- [Command line](command-line.md): running the generator by hand
