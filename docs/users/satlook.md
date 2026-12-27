# Satlook Micro+, G2 and HD: update the transponder list

A new satellite list for the Emitor Satlook Micro+, Micro G2 and Micro HD, and how to load it. The last lists of the manufacturer,
EuroG206 and EuroHD06, are from 2012. Looking for something else? Go to [the firmware](#update-the-firmware) or
[problems](#problems).

## EXPERIMENTAL: read this first

- **For the Satlook Micro+, Micro G2 and Micro HD of Emitor only.** Emitor describes one file for these three. Tested on
  one Micro G2 with firmware smG2HD-125-EU: the list loads and comes back the same, and the meter found
  Astra 19.2E and 28.2E with it. No other model was tried.
- **It does not fit the Satlook Lite, the Satlook Digital NIT, the Satlook Color HD or a Combolook.** The Satlook Micro HD Color is
  not known.
- **It replaces all 100 transponders and the 5 EasyFind profiles of the meter.** So make a backup first, and keep it.
- Use a full battery or the charger, and do not pull out the cable while it sends.
- You use it at your own risk. This project gives no guarantee.
- It is not made, checked or endorsed by Emitor.

A Satlook Micro has a list of 100 transponders in its memory. These files give it the newest ones. They are made again with every run
of the lists.

## Which meter

| Meter | This list | What it loads |
|---|---|---|
| Satlook Micro+, Micro G2 | made for it | `.smd` |
| Satlook Micro HD | made for it, but only DVB-S | `.smd` |
| Satlook Micro HD Color | not known | not known |
| Satlook Lite | **no** | a `.csv` list, with the program LiteEdit |
| Satlook Digital NIT, Satlook Color HD | **no** | not known |

A Micro G2 can show "Satlook Micro G2-HD" at the start: the G2 and the HD have the same firmware. It still receives only DVB-S.

## Choose your file

The memory is too small for the whole world, so there is a file per part of it. Take the one for the place where you stand:

| Where you are | File |
|---|---|
| Europe | [`europe.smd`](https://github.com/kevinrossnl/dvb-tuning/raw/results/formats/satlook/europe.smd) |
| The Middle East and Africa | [`middle-east-africa.smd`](https://github.com/kevinrossnl/dvb-tuning/raw/results/formats/satlook/middle-east-africa.smd) |
| Asia, Australia and the Pacific | [`asia-pacific.smd`](https://github.com/kevinrossnl/dvb-tuning/raw/results/formats/satlook/asia-pacific.smd) |
| North and South America | [`americas.smd`](https://github.com/kevinrossnl/dvb-tuning/raw/results/formats/satlook/americas.smd) |

[`satellites.txt`](https://github.com/kevinrossnl/dvb-tuning/blob/results/formats/satlook/satellites.txt) shows what is in every file. No
`.smd` files there? Then the last run could not make them. Try again a day later.

## Before you start

- You need the RS232 cable of the meter. A computer without such a port needs a USB to RS232 adapter. An adapter for TTL (loose wires,
  3.3 or 5 V) does not fit.
- Download the package "Satlook Micro (G2, HD, plus)" from the
  [manufacturer](https://www.emitor.se/emitor_support_sd1.htm). The program Emitor Editor is in it. You do not need new firmware for a new list,
  and you do not need the older program `micromem.exe`.
- The program looks for the meter on COM1 to COM9. Does your adapter have a higher number? Change it in the Device Manager of Windows.

## Make a backup

1. Connect the cable. Turn the meter on, and leave it in the menu, not in Digital or Spectrum.
2. Start Emitor Editor, choose your model at the left, and choose `Load from Satlook`.
3. Choose `Save` and keep the file. `Save Text File` is only to read: the meter can not load it.

## Load the list

1. Use a full battery or the charger.
2. Open the `.smd` file of your part of the world in Emitor Editor.
3. Choose `Send to Satlook`, and wait for `Send Complete`.
4. Choose `Load from Satlook` again to see that it is in the meter.

The meter shows the version `dvbgen` and the date of the list in `Setup` > `Version`.

## How the transponders are chosen

There is room for only a few per satellite. So the list has the ones that help you most when you align a dish:

1. **Fast carriers first.** They are wide, so easy to find.
2. **Then the ones that only one satellite has.** A lock then tells you that the dish points to the right one. Many satellites use the same
   frequency, polarization and symbol rate as another.
3. **Then one of every band and voltage** (13 and 18 V, with and without the 22 kHz tone). So you also see that the LNB and the switch work.
4. **Then the ones that are surely there:** found by a receiver (only for Europe), known by the most sources, with television or radio
   channels.

**Not every satellite has one of its own.** In
[`satellites.txt`](https://github.com/kevinrossnl/dvb-tuning/blob/results/formats/satlook/satellites.txt) such a line ends with "also" and the other
satellites. A lock there proves nothing: look at the name and the orbital position the meter shows.

EasyFind takes one that only that satellite has, if there is one. On a Micro HD that also searches for DVB-S2, a lock on a neighbour with
DVB-S2 is still possible.

## Use it

- **The name ends with the orbital position:** `Astra19E` is 19.2E. A `C` before it is C band: `SES4C22W`.
- **EasyFind shows one profile at a time**, with six satellites. Choose the profile in `Setup` > `EasyFind`: there are five, from west to
  east. `19-28E` has the satellites from 19.2E to 28.2E. `All Sats` has everything in the memory. You can also choose other satellites
  for a profile there.
- **No signal does not always mean a wrong dish.** Many beams cover only a part of the region, and some satellites need a large dish.
- **Another LNB?** The list has a universal LNB for Ku band and 5150 MHz for C band. In `americas.smd` Ku band has 10750 MHz, and 11250
  MHz for circular polarization.

## Go back

Open your backup in Emitor Editor and send it in the same way.

## Update the firmware

You do not need this for a new list. The newest version we know is **smG2HD-132-EU** of July 2013. It is for the Micro+, the G2 and the
HD. `Setup` > `Version` on the meter shows yours.

| Version | What is new, from the notes of the manufacturer |
|---|---|
| 126 | easier UniCable, DiSEqC commands with GoToX, a faster knob |
| 127 | some meters crashed while charging |
| 128 | a better spectrum, new list for Check Transponder |
| 129, 131 | LNB types for C band with 5.95 and 5.75 GHz |
| 130 | a Sat-CR LNB of Ellies |
| 132 | a better BER for DVB-S2 (HD) |

The firmware is not in this project. It is in the same package of the
[manufacturer](https://www.emitor.se/emitor_support_sd1.htm), with the steps in "Read Me - Loading New Firmware". Keep to these rules:

- **Only with a good battery and the charger connected.** The meter may not start again when the power fails while it loads.
- Only a file that starts with `smG2HD` or, for the HD, `smHD`. Any other is for another meter.
- Make a backup of your list first.
- It takes about 10 minutes. Do not touch anything until `Download Complete`.

Tested in December 2026: a Micro G2 went from version 125 to 132 without errors, and kept the list that was in it. That
was without a battery, on external power only. It can work, but one loose plug is enough to go wrong. Not tested on a Micro+ or an HD.

## Problems

- **Windows says "PL2303HXA PHASED OUT SINCE 2012".** The new driver refuses this old chip in USB to RS232 adapters. The old Prolific
  driver 3.3.11.152 works: choose it in the Device Manager with `Update driver` > `Let me pick`. Or use an adapter with another chip.
- **"Cannot find Satlook Micro G2/HD on any serial ports".** Turn the meter on and leave it in the menu. Close other programs that use the
  port, and look at the number of the COM port.
- **The meter does not turn on, or only for a moment.** Often the battery is worn out. The type is NB-2x5, a NiMH pack of 12 V with a
  plug of four wires. Never put another kind of battery in it: the charger is made for NiMH.
- **No signal on every satellite.** Put the cable on **LNB A**, the green one next to the knob, not on LNB B. Then look at the DiSEqC
  port. The list does not set it: send it with `DiSEqC Command` in the menu, `LNB1` to `LNB4` for ports 1 to 4.
- **Only some transponders of a satellite.** Look in `satellites.txt` which ones work. When only V below 11700 MHz works, the 18 V or
  the 22 kHz does not reach the LNB. Try the same cable on a receiver: when that has all channels, the meter is the likely cause, not the
  list.

## Did you load it?

Tell us in an [issue](https://github.com/kevinrossnl/dvb-tuning/issues): the model, the firmware version and what worked. For a meter that is
not in the table, use the form
[Test another device](https://github.com/kevinrossnl/dvb-tuning/issues/new?template=test-another-device.yml).

What is in the file, byte by byte: [the format](../data/formats/satlook.md).
