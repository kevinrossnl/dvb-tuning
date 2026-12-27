# The Satlink file

The [format for the Satlink ST-6986](../data/formats/satlink.md) is experimental. It was tested on one meter, and a wrong file can cost
someone their channels or their meter. So when in doubt: publish none.

## How it is made

1. `scripts/results/compare.sh` calls `scripts/results/export_format.py satlink` in every run, as for every format.
2. The [register](adding-a-format.md) takes out what only a restricted list has.
3. `dvbgen/formats/satlink.py` chooses the satellites and writes `user_db.bin` and `satellites.txt`.
4. The check reads the file back, makes it again and compares every byte.

The same lists give the same bytes. There is no date in the file.

## When it breaks

**A run never stops on this format.** Its folder then has only the README, and `reports/run.md` says "experimental, not made in this run"
with the reason.

1. Look up the reason in `reports/run.md`.
2. Make the file on your computer: `python3 scripts/results/export_format.py satlink satellites.xml out/satlink`.
3. Write a test in `tests/formats/test_satlink.py` that fails, and then the fix.

A published file that is damaged does stop the publication: the checksums or the check of the folder say so.

## When someone reports a problem

- **It does not load, or the meter acts up.** Ask for the model, the firmware and the [record sizes](../users/satlink.md#check-your-backup). Let
  them go back with their own backup. Never ask them to load `All Code` or `Maincode`.
- **Is the file itself the cause, or is that not clear?** Take it away first: remove the `Format` entry in `dvbgen/formats/registry.py`. The
  next run then removes the folder. Remove the lines about it in the documentation in the same commit; the tests say where.
- **Never put a backup of a user in this repository.** It holds the lists of the manufacturer and the channels of that person.

## When you change it

- **A changed byte is a new file for the meter.** Load it into a real ST-6986 before it is published: make a backup, load, scan, make a
  backup again, and compare.
- **The limits** in `MODEL` of `dvbgen/formats/satlink.py` are what the meter was seen to hold. Raise them only after a test on a meter.
- **Someone wants to test another device** (the form "Test another device"): promise nothing, and never send them the file of the ST-6986. Ask
  for a backup only in private, never in the issue.
- **Another model** needs a `Model` of its own, with its records and limits, and its own backups and test. Never guess one model from
  another.
- Put the result in the [test overview](testing-register.md) and under "Tested" on the page of the format.

It can stop being experimental after tests on more meters. Then take `experimental=True` out of the register, move the folder to
"fixed" in `dvbgen/layout.py`, and change the texts.
