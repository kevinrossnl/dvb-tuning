# TVHeadend client

`channel_lists_update_tvheadend.py` puts the transponders of this project into [TVHeadend](https://tvheadend.org) as
muxes, through its HTTP API.

## Install

It is one file, and needs only Python 3:

```sh
curl -fsSLO https://raw.githubusercontent.com/kevinrossnl/dvb-tuning/main/clients/tvheadend/channel_lists_update_tvheadend.py
```

Run it on the TVHeadend machine, or on any machine that reaches its web port.

## Use

This makes a network for one satellite, with all its transponders:

```sh
TVH_PASSWORD=... python3 channel_lists_update_tvheadend.py --user admin install 19.2E
```

Other commands:

```sh
python3 channel_lists_update_tvheadend.py list 19.2E          # the list names that contain 19.2E
python3 channel_lists_update_tvheadend.py -n install 19.2E    # dry run: TVHeadend is only read
python3 channel_lists_update_tvheadend.py --tvh http://tvheadend:9981 install dvb-s/Astra-1N-1P-19.2E dvb-c/nl-Example_Kabel
python3 channel_lists_update_tvheadend.py --network "Astra 19.2E" --scan install ./Astra-1N-1P-19.2E
```

A name is the full name of a list (`dvb-s/Astra-1N-1P-19.2E`), or a part that only one name contains. The path of an
existing file is read as a dvbv5 file, without a checksum.

## What it does

1. Reads the names of the lists and their checksums from `formats/dvbv5/SHA256SUMS` of the `results` branch
   ([the format](../../docs/data/formats/dvbv5.md)).
2. Downloads the chosen files and checks each against its checksum.
3. Converts every transponder. When one can not be converted (for example an unknown modulation), it stops before any
   change.
4. Finds the network by its name, or creates it (DVB-S, DVB-C or DVB-T). The name is the file name, or that of
   `--network`. A DVB-S network gets the orbital position at the end of the file name. An existing network of another
   kind, or for another position, is refused.
5. Creates the muxes the network does not have, and corrects muxes with other tuning values. Every other mux stays and is
   only counted: the script never deletes one.
6. With `--scan`: queues the network for a scan. TVHeadend scans new muxes by itself once a tuner of the network is free. A
   network made while its tuners were disabled can stay in "pending" until you use `--scan`, or Force scan in the web
   interface.

It does not scan by itself.

A mux and a transponder are the same when all of these agree:

- the polarization, and the stream ID (DVB-S2 multistream) or the PLP (DVB-T2);
- the frequency, within half the symbol rate (at least 100 kHz, at most 1 MHz). For DVB-C and DVB-T within 100 kHz.

Muxes that are equal in everything are matched first, so several transponders on one frequency stay apart.

## Options

| option | |
|---|---|
| `--tvh URL` | TVHeadend's web address (default `http://localhost:9981`, or `TVH_URL`) |
| `--user NAME` | a TVHeadend user with admin rights (or `TVH_USER`; none: no login), with digest or basic login |
| `--password-file FILE` | a file with the password on its first line. Without it the password comes from `TVH_PASSWORD`, never from the command line |
| `--network NAME` | the network name (one file only) |
| `--scan` | queue the network for a scan afterwards |
| `-u URL` | the results branch (default `https://raw.githubusercontent.com/kevinrossnl/dvb-tuning/results`) |
| `-s DIR` | a local copy of the results branch, or an unpacked `dvbv5.tar.gz` (then without checksums) |
| `-n`, `-q` | dry run; quiet (only the summary line per file) |

Exit code 0: done, unchanged or dry run; 1: refused or failed; 2: wrong usage.

## Why not TVHeadend's own reader of these files

TVHeadend can read dvbv5 files itself ("DVB scan files path", pre-defined muxes), but then every APSK transponder is
missing. It does not know the libdvbv5 names `APSK/16`, `APSK/32` and `APSK/64` (only `16APSK`, `32APSK`, `64APSK`), and
skips a transponder with an unknown `MODULATION` with only a trace message. That goes for the files of this project and
for those of dtv-scan-tables. This script uses the names TVHeadend knows, so every transponder arrives.

## Values TVHeadend has no name for

A value TVHeadend cannot hold is set to `AUTO` with a note (code rate 6/7, DVB-T transmission mode 4K). A modulation
that TVHeadend does not know, or one that does not fit the delivery system, refuses the whole run.

## SAT>IP

With a SAT>IP server as tuner, TVHeadend's SAT>IP client sends `mtype=qpsk` for a 16APSK or 32APSK mux (its table of
SAT>IP modulations has only QPSK and 8PSK; 4.3), so such a mux does not lock through SAT>IP even with the right
values; with `AUTO` it sends no `mtype` and the server picks its default (minisatip: 8PSK). Local DVB tuners get the
modulation as set.

## Send back what TVHeadend found

`clients/common/scan_import.py` sends the muxes and channels TVHeadend found to this project, as a pull request:
[Contribute scans from TVHeadend](../../docs/users/contribute-tvheadend.md).

## Tests

`tests/clients/tvheadend/test_tvheadend_client.py`: the conversion, also of every value the generator writes,
the matching, and whole runs against a fake TVHeadend API with a local results folder. `test_scan_import.py` next to it does the same
for sending scans, with a fake GitHub.
