# The setup screens

Every screen has the same form: lines to choose from, a grey explanation of the selected line, status lines, and the four
colour buttons. What each screen does for the user is in the [user guide](../users/README.md). This page has the rules
behind the screens. The lines of every screen are in `rows` in `layout.py`.

## The screens

| Screen | Opened from | Buttons |
|---|---|---|
| Main screen: four lines with their state | The plugin menu | |
| Update lists | Main screen | YELLOW: update now |
| Which lists | Update lists | |
| Contribute scans, with the lines Dishes and Send the channels too | Main screen | YELLOW: send now, BLUE: test connection |
| Step 1 of 2: consent | Switching contributing on | GREEN: agree, RED: leave it off |
| Step 2 of 2: link to GitHub | Step 1, or the line GitHub | YELLOW: token on the TV, BLUE: token via phone |
| When and what, Satellites | Contribute scans | YELLOW: scan now |
| Share cable and terrestrial | Contribute scans, with such a tuner | |
| Test and report a problem | Main screen | GREEN: self-test, YELLOW: tune test, BLUE: report |
| Advanced | Main screen | |

The phone page has the same four parts in the same order.

## Rules for every screen

- **Short labels, no jargon.** The grey line explains the selected line (`DESCRIPTIONS` in `layout.py`).
- **Nothing is saved until GREEN.** The actions use the values on the screen. Leaving with changes asks "Save the
  changes?". A screen opened from a line only asks about its own values.
- **RED** reads *Close* while nothing changed, and *Cancel* after a change. A button without a task is not drawn.
- **A line that can not work is not shown.** Without a cable tuner there is nothing about cable.
- **A public action asks first.** "Send now" names the file, the number of transponders, the positions and the receiver,
  and says that it becomes public. The default is No.
- **The token is never readable**, only dots. It is never typed in the virtual keyboard.
- **The status lines tell the truth.** They say what is in use, what waits for a GUI restart, and the result of the last
  action or why it failed.

## Times and dates

Times follow the short time format of enigma2 (`config.usage.time.short`). Dates follow the order that the user chose in
the image, else the one of the language: 13-12 in Dutch, 13.12 in German, 12/13 in US English. This also works on an image
without the locale of that language (`DATE_FORMATS` in `scanlogic.py`).

Every date on the TV and the phone page comes from `clock_date`. The report, the stored settings and the time fields of the
phone page keep a fixed form: 2026-12-13 and HH:MM.

## The first question

The plugin asks once whether it should keep the lists up to date. It asks when the plugin is opened, never over live TV,
in standby or during a recording. The default is **Yes, keep up to date**: a weekly update.

A new installation gets its own day and time for the update and for the scan, between 01:00 and 06:00. They come from the
random salt of the box (`box-salt`), so that not all boxes ask GitHub at the same minute. A saved day and time is never
changed.

Contributing is off until the user switches it on. A token or a name in the settings does not switch it on.

## Step 1: consent

The screen says when the receiver scans, what becomes public and what never does. The user checks the country, the dishes,
the receiver name and "Send the channels too".

- **Country:** starts at the country of the time zone, else of the language. A language without a country, such as plain
  `en`, gives no suggestion.
- **Dishes:** found in the tuner setup. A motor is one dish. Positions of one tuner within 16 degrees are one dish with
  several LNBs. Tuners that share a cable share their dishes. The user can correct this.
- GREEN only goes on when every dish has a size. *Don't know* counts as a size.

## Step 2: link to GitHub

The screen shows the code and the QR code of the [sign-in](github.md#sign-in-with-github). It is skipped when the receiver
still has a token.

## Test and report a problem

- The self-test shows warnings and failures first, each with what to do, in the language of the box. The technical lines
  follow under Details.
- The tune test tries the transponders that locked in the last scan first. It uses a free tuner and names it.
- A tuner that shares its cable with live TV can only receive the same position, band and polarization. Only such
  transponders are then tried. If there are none, the result says that the cable is in use.
- The report opens the phone page. Without OpenWebif the QR code is a short GitHub link of at most 500 characters. A link
  from the phone page stays under 6000 characters; a longer report must be copied.

## The settings file

`/etc/enigma2/channellistsupdate.conf` is INI, with `config_version = 1` in `[upload]`. A file without that line counts as
version 1. The example with every option is `clients/common/channellistsupdate.conf.example`.

A file that can not be read, or of a newer version, is not guessed at. The plugin goes on with the default settings, keeps
the file as `channellistsupdate.conf.broken` (mode 600) and says so once. The token file stays.

`window` is in `[satellites]` and in `[scan]`. The screen has one choice for both, **Catch up a missed time**. While the two
differ, it shows "Own setting (see the settings file)" and keeps them.
