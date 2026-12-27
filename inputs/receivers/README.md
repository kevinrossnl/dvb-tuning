# Receiver scans

The scans that receivers send in, one folder per GitHub account:

- `account.json`: the number and name of the account;
- `<name>.lamedb5`: the transponders of a receiver, and the channels when they are shared;
- `<name>.json`: a description of the receiver and the scan.

[What is uploaded](../../docs/plugin/what-is-uploaded.md) says exactly what is in these files. The model of the box and its
image are not in them, unless you use the model as the name of the receiver.

**These files are public, and they stay in the history of the repository, also when they are removed later.** A satellite scan does not
say where a receiver is. A cable or terrestrial scan has the country and the cable provider or transmitter region, in the folder of the
account: others can see roughly where its owner lives. So the plugin warns about it, and sends it only after a Yes on the receiver.

The files only arrive by pull request, from the plugin or its [command line](../../clients/README.md). The workflow
`receiver-uploads` checks and merges them. Do not edit them by hand.

A scan counts for 90 days. Scans of an account or receiver in `inputs/denylist.json` do not count. Cable and terrestrial
transponders only count with their own opt-in. More: [Receiver scans](../../docs/how-it-works/receiver-scans.md).
