# Glossary

The words of this project in plain language, in alphabetical order, each with the page that says more. Names of files, JSON
keys and settings keep their own spelling, also where that is another word than the one used here; the entry then says so.

### Account

The GitHub account a receiver scan comes from; however many receivers it has, it counts once in the vote. See [Receiver
scans](how-it-works/receiver-scans.md).

### ATSC

The digital television standard of North America, the Bahamas, the Dominican Republic and South Korea, used instead of DVB. Its lists are in `atsc.xml`. See
[ATSC](how-it-works/atsc.md).

### Band

A range of frequencies: C, Ku and Ka for satellites, VHF and UHF for terrestrial television. An LNB receives only the
band it is made for. See [Checks before publishing](how-it-works/checks.md#output-check).

### Baseline

A recorded normal size, such as the number of sites and lines of a source. A new version that is much smaller is
refused. See [Guard](#guard) and [Rules for every source](sources/cables-terrestrial-rules.md#the-guard).

### Blind scan

A search over all frequencies without a list, done by some tuners. It finds everything there is, but takes long. See
[the introduction](../README.md#why).

### Bouquet

A list of favourite channels on the box. This project never changes your bouquets. See [The automatic
scan](plugin/automatic-scan.md).

### Box

A set-top box with enigma2, Neutrino or similar software; the same as *receiver*. See [Supported images and
tuners](users/supported-images.md).

### Broadcaster

A company that makes television or radio programmes, such as a public broadcaster. It often does not run the satellite,
cable network or transmitters itself: compare [operator](#operator).

### Channel

A television or radio programme you can choose with the remote control, called a *service* in the files. In terrestrial
television and ATSC also a numbered piece of the band, such as channel 21 (474 MHz). See [Services](data/services.md).

### Complete list

An official list that has every multiplex at the sites it names, so an old line that is not in it may leave. See
[Complete lists](sources/cables-terrestrial-official.md#complete-lists).

### DVB

The family of digital television standards used in most of the world: DVB-S and DVB-S2 (satellite), DVB-C (cable), DVB-T
and DVB-T2 (terrestrial). See [the data](data/README.md).

### DVB-T or T2

A line of `terrestrial.xml` for a channel of which no source says whether it is DVB-T or DVB-T2. The box tries both. See
[The automatic scan](plugin/automatic-scan.md#cable-and-terrestrial).

### enigma2

The software of many set-top boxes that shows the menus and tunes the channels. It reads the lists of this project. See
[enigma2's lists](data/formats/enigma2.md).

### FastScan

A table in the signal with which a satellite provider sends its channel list, so that a box needs no long scan. See
[Transponder lists in the signal](sources/signal-tables.md).

### FEC

Forward error correction, the share of the signal that is real data; with 3/4, one of every four bits repairs errors.
Also called code rate. See [Matching and voting](how-it-works/voting.md).

### Feed

A data file with the lines of one source, made for this project and kept in `inputs/feeds/`. The *opkg feed* and the
*Atom feed* are something else and are always written with that word in front. See [Feeds](sources/satellites.md).

### Fleet

All satellites of one satellite operator. A *fleet list* gives the name and the position of each, to check the names and
positions in `satellites.xml`. See [Fleet lists](sources/satellites.md#fleet-lists).

### Full scan

A search by the box that also finds the channels on every transponder and new transponders, in the plugin "Thorough:
full scan". Your channel list is put back afterwards. See [When and what](users/contribute-scans.md#when-and-what).

### Guard

The check that compares a new version of a source with the one before or with its baseline, and keeps the old one when
too much is gone or different. See [Rules for every source](sources/cables-terrestrial-rules.md#the-guard).

### Image

The complete software of a box, such as OpenATV, OpenPLi or OpenViX. See [Supported images and
tuners](users/supported-images.md).

### Input stream

One of several programme streams that share one satellite transponder (multistream); its number is the ISI, `is_id` in
the files. See [Matching and voting](how-it-works/voting.md).

### lamedb

The file in which enigma2 keeps the transponders and channels the box has found; *lamedb5* is its newer form. See [What
is uploaded](plugin/what-is-uploaded.md#what-is-uploaded).

### LNB

The part in front of the dish that receives the signal and passes it on to the box. One LNB sees one orbital position at
a time. See [Signal values of receiver scans](how-it-works/signal-values.md).

### Lock

The tuner has found a signal with the values it was given. A lock proves that the transponder exists and can be received
at that place. See [Signal values of receiver scans](how-it-works/signal-values.md).

### Main station

A large transmitter site that keeps a region of its own in `terrestrial.xml`; small ones (*relay stations*) are only in
the list of their area and country. See [Cable and terrestrial](how-it-works/cables-terrestrial.md).

### Maintainer

A person who looks after this project: reviews contributions, delivers feeds and keeps the lists in `curated/`. See
[Maintaining](maintainers/README.md).

### Modulation

How the data is put on the signal, such as QPSK, 8PSK or 64-QAM. More complex forms carry more data but need a better
signal. See [Matching and voting](how-it-works/voting.md).

### Multiplex

Several channels sent together on one frequency, mostly said of terrestrial television; programs such as TVHeadend call
it a *mux*. For satellites it is called a *transponder*. See [Cable and
terrestrial](how-it-works/cables-terrestrial.md).

### Multistream

See [Input stream](#input-stream).

### Network

In the files the word for one entry of `cables.xml` (a *provider*) or `terrestrial.xml` (a *region*). In the NIT it is
what the operator calls its own network. See [Which network belongs to which
country](how-it-works/lists-per-country.md#which-network-belongs-to-which-country).

### NIT

The network information table, in which a transponder describes itself and others: frequency, symbol rate and so on. See
[Transponder lists in the signal](sources/signal-tables.md).

### Official source

A list published by the regulator, the network operator or the cable provider itself. See [Official
sources](sources/cables-terrestrial-official.md).

### ONID

The original network ID, a number in the signal for the network a transponder belongs to. With the *TSID* it identifies
a transponder. See [Services](data/services.md).

### Open list

A public list that anyone can download: dtv-scan-tables (cable, terrestrial and ATSC) and the channel list
HansSettings. The scripts call them "open sources"; it says nothing about software. See [Sources and
attribution](sources/attribution.md#open-lists).

### Operator

A company that runs the technical side: a satellite operator has satellites, a network operator has transmitters (in the
files `multiplex operator`). For cable we say *provider*. See [Cable and terrestrial operators](sources/operators.md).

### opkg feed

The address from which the box gets new versions of the plugin, as from an app store. See
[Install](users/install.md#new-versions).

### Orbital position

Where a satellite stands, seen from the earth, in degrees east or west, such as 19.2E. Several satellites can share one
position. See [Position check](how-it-works/position-check.md).

### PLP

A physical layer pipe, one of several separate streams in one DVB-T2 multiplex. See [Cable and
terrestrial](how-it-works/cables-terrestrial.md).

### PLS

Physical layer scrambling, a code number a few satellite transponders need before a tuner can lock. See [Matching and
voting](how-it-works/voting.md).

### Polarization

The direction in which the signal swings: horizontal, vertical, left or right. Two transponders can use one frequency
with different polarizations. See [Matching and voting](how-it-works/voting.md).

### Position gate

The check that holds a new orbital position back until there is evidence of a satellite there: an active satellite or a
filing at the ITU. See [Position check](how-it-works/position-check.md).

### Positioner

A motor that turns the dish to another satellite. See [Supported images and tuners](users/supported-images.md).

### Provenance

The record of which source gave which value of a line. See [Metadata](data/metadata.md).

### Provider

The cable company you choose in the tuner settings, one entry of `cables.xml`. For satellite channels enigma2 also shows
a provider: the company named with the channel in the signal. See [Cable and terrestrial
receivers](users/update-lists.md#cable-and-terrestrial-receivers).

### Quick scan

A check by the box of the transponders that are already in the list: does each one lock, and with which values. Your
channel list does not change; the code calls it "transponder check". See [When and
what](users/contribute-scans.md#when-and-what).

### Receiver

A set-top box; the same as *box*. See [Supported images and tuners](users/supported-images.md).

### Receiver scan

The result of a scan that a box contributed, one of the sources of the lists. See [Contribute
scans](users/contribute-scans.md).

### Region

The part of a country you choose in the settings of a terrestrial tuner, one entry of `terrestrial.xml`. It can be a
whole country, an area or one site. See [Cable and terrestrial](how-it-works/cables-terrestrial.md).

### Regulator

The public body that gives out the frequencies in a country, such as Ofcom in the United Kingdom. See [Official
sources](sources/cables-terrestrial-official.md).

### Results branch

The branch `results` of the repository on GitHub, with the newest version of every list. See [Results and
branches](how-it-works/results-and-branches.md).

### Retention

A line that its sources no longer give stays in the list for a few days, so that one failed download removes nothing.
See [When a transponder leaves](how-it-works/retention.md).

### Scan list

A region with every channel a country may use, for when you do not know your transmitter ("all possible channels").
For Neutrino it is the name of all files with transponders. See [Neutrino export](data/formats/neutrino.md) and [Cable
and terrestrial](how-it-works/cables-terrestrial.md).

### Service

The technical word for a channel: one television or radio programme in a transponder. See [Services](data/services.md).

### Site

The place of a terrestrial transmitter, a mast or tower. See [Cable and
terrestrial](how-it-works/cables-terrestrial.md).

### Source

Every place the data comes from: receiver scans, open lists, feeds and official sources. See [Sources and
weights](how-it-works/sources-and-weights.md).

### Station

In the lists of the United States and Canada a licensed television station. Elsewhere only in *main station* and *relay station*.
See [The lists per state](how-it-works/atsc.md#the-lists-per-state).

### Symbol rate

How fast the signal carries data, such as 22000 kS/s (22 million symbols per second). It has to be right for a lock. See
[Matching and voting](how-it-works/voting.md).

### System

The standard of a transponder, such as DVB-S or DVB-S2. An old DVB-S tuner can not receive DVB-S2. See [Matching and
voting](how-it-works/voting.md).

### T2MI

A terrestrial DVB-T2 signal packed inside a satellite transponder, to bring it to the transmitters (in the standard
"T2-MI"). See [Sources and weights](how-it-works/sources-and-weights.md).

### Transponder

One signal of a satellite, on one frequency and polarization, that carries several channels. The files also use the word
for a cable frequency and a terrestrial multiplex. See [enigma2's lists](data/formats/enigma2.md).

### Trusted receiver

A receiver of an account on the list `curated/trusted-receivers.json`. Its scans count in full; what another account
reports alone is only a proposal. See [Receiver scans](how-it-works/receiver-scans.md).

### TSID

The transport stream ID, a number in the signal for the transponder itself. See [ONID](#onid).

### Tuner

The part of the box that receives the signal. It is made for satellite, cable or terrestrial, and some can do more than
one. See [Supported images and tuners](users/supported-images.md).

### Upstream

The original repository of the project, seen from your own copy (the *fork*). See [Tokens](users/tokens.md).

### Vote

How the generator chooses between sources that differ: every source has a *weight*, and the value with the most weight
wins. See [Matching and voting](how-it-works/voting.md).

### Weight

How much a source counts in the vote. A receiver scan counts more than a list on a website. See [Sources and
weights](how-it-works/sources-and-weights.md).
