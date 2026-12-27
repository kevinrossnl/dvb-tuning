# The Satlook lists

The [format for the Satlook Micro](../data/formats/satlook.md) is experimental. A wrong list can cost someone the transponders in the meter,
but not the meter itself: the firmware is another file.

## How it is made

1. `scripts/results/compare.sh` calls `scripts/results/export_format.py satlook` in every run, as for every format.
2. The [register](adding-a-format.md) takes out what only a restricted list has.
3. `dvbgen/formats/evidence.py` counts per transponder the sources, the scans and whether it has channels.
4. `dvbgen/formats/satlook.py` [chooses the transponders](../data/formats/satlook.md#which-transponders-of-a-satellite) per region and writes the `.smd` files and `satellites.txt`.
5. The check reads every file back, makes it again and compares every byte.

The date in the file is that of `satellites.xml`, so the same lists give the same bytes.

## When it breaks

**A run never stops on this format.** Its folder then has only the README, and `reports/run.md` has the reason. Make the files on your
computer with `python3 scripts/results/export_format.py satlook satellites.xml out/satlook`, and write a test that fails before the fix.

## When you change it

- **Another region or more transponders per satellite:** `REGIONS` and `PER_SATELLITE`. The meter never holds more than 100.
- **Someone loaded a list:** put the model, the firmware and the date under "Tested" on the page of the format and in the
  [test overview](testing-register.md), and change the warning. `WARNING` in the module and the two pages must be the same text.
- **Another Satlook** has another file until someone shows that it does not. Never guess one model from another.
- **Never put a backup of a user in this repository.** It holds the list of the manufacturer.
