# Satellite meter Satlink ST-6986

## EXPERIMENTAL: read this first

- Tested on one Satlink ST-6986 with firmware 3.26 only. **Do not load it on another model.**
- **It replaces everything in the database of the meter:** all channels, all satellites and transponders, and all settings
  per satellite (LNB, DiSEqC, motor).
- Receivers and meters of other makes use the same kind of file, but with other record sizes. A file that looks the same can
  still be wrong for your model.
- **Make a backup of `User DB` first**, and keep it.
- In USB Upgrade choose only `User DB`. **Never choose `All Code` or `Maincode`.**
- **Keep the power and the USB stick connected** until it is done. The manual warns that the meter may not start again
  otherwise.
- You use it at your own risk. This project gives no guarantee.
- It is not made, checked or endorsed by Satlink.

The file `user_db.bin` gives this meter the newest Ku band satellites and transponders. It is made again with every run of the lists.

## Before you start

- You need the meter, its power supply, a USB stick (FAT32) and a computer.
- Do you want to keep your channels or your settings? Then do not load this file: it can not be mixed with what is in the meter.
- Look up the firmware version in the meter. Only 3.26 was tested.

## Download

Get [`user_db.bin`](https://github.com/kevinrossnl/dvb-tuning/raw/results/formats/satlink/user_db.bin). The list of satellites in it is
[`satellites.txt`](https://github.com/kevinrossnl/dvb-tuning/blob/results/formats/satlink/satellites.txt). Is `user_db.bin` not there? Then
the last run could not make it. Try again a day later.

## Make a backup

1. Connect the meter to its power supply and put the USB stick in.
2. Choose `Setting` > `USB Backup` > `User DB` > `Start`.
3. Copy the file to your computer and keep it. It is your way back.

## Check your backup

The numbers in your backup must be **68, 40 and 200**. They are the sizes of the records in the file, and they differ per model.

Windows, in PowerShell, with the full path of your backup:

```
[IO.File]::ReadAllBytes("C:\Users\me\user_db.bin")[16,24,32]
```

Linux or macOS; look at the first, third and fifth number:

```
od -An -tu4 -j16 -N20 user_db.bin
```

**Other numbers? Stop.** This file is not for your meter. The same numbers are no guarantee for another model or firmware.

## Load it

1. Remove your backup from the stick, so that you can not mix up the two files.
2. Put the new `user_db.bin` on the stick, with this name.
3. Choose `Setting` > `USB Upgrade` > `User DB`, choose the file, and press `Start`.
4. Wait until it is done. Do not touch the power or the stick.

## After loading

1. **Set DiSEqC.** It is off for every satellite. Is there more than one satellite on your cable? Then set the port of each one.
   With a wrong port you get no signal, or that of another satellite.
2. **Check the LNB.** Every satellite has a universal LNB (9750 and 10600 MHz). Change it when yours is another one.
3. **Scan** a transponder or a satellite. There are no channels until you do.
4. Make a new backup, so that you do not have to do this again.

## Go back

Load your own backup in the same way: `Setting` > `USB Upgrade` > `User DB`. Does that not work? `Factory Setting` in the menu resets
all settings and the database. After that, load your backup again.

## What it can not do

- It has at most 87 satellites and 1669 transponders. The satellites nearest to 10 degrees east come first. `satellites.txt` names those
  that are left out.
- It has no C band, no cable and no terrestrial channels.
- It has no transponders the manual does not name: below 2000 or above 45000 kS/s, 32APSK, multistream and T2MI.
- It does not keep anything of what was in the meter.

## Other receivers and meters

Now only the ST-6986 is supported, tested on one meter. Do you have another model that saves its list as `user_db.bin` on a USB stick,
and can load it again? Then we can try to add it, if you want to test. There is no promise that it works, or when.

- **Never load the file of the ST-6986 on another model.**
- Testing is at your own risk. First make a backup, and keep it safe on your computer.

Open an issue with the form [Test another device](https://github.com/kevinrossnl/dvb-tuning/issues/new?template=test-another-device.yml). It asks for:

1. the brand and the model;
2. the firmware version;
3. whether the device can load its own backup again;
4. the three record sizes in the backup: the numbers at byte 16, 24 and 32. [Check your backup](#check-your-backup) shows how to read
   them. The first 64 bytes are good too.

**Do not post the whole backup.** An issue is public, and your channels are in that file.

What is in the file, byte by byte: [the format](../data/formats/satlink.md).
