# Box tests: lists per country and per position

What to test on a receiver before the cells of [the lists per country and position](https://github.com/kevinrossnl/dvb-tuning/blob/results/reports/testing-matrix-lists.md) turn ✅.

Before a test: a backup of `/etc/enigma2` without token files (`tar --exclude='*.token'`), afterwards the settings back.
Write down per test: box, image, plugin or script version (commit), result; add it [as evidence](testing-register.md#adding-a-result)
to `testing-matrix.json`.

## Plugin (OpenATV 8.0, OpenPLi 9.2, OpenViX 6.9; a box with satellite, and if possible cable or terrestrial)

1. Update lists shows **Which lists** with a short value; OK opens the screen (Satellites, Also update ..., Countries in
   ..., Search lists for cable, All lists for now). Texts in English and Dutch fit on the screen.
2. Countries in terrestrial.xml without a choice: *Proposal: NL* (time zone). Set a region of DE in the tuner setup
   (after **All lists for now** and a GUI restart), update: the proposal becomes DE, the list holds DE (+ the common
   part), the region stays chosen in the tuner setup after the GUI restart.
3. *Chosen countries*: the proposal is ticked, the border area (neighbours) comes first; tick a second country, save,
   update: `terrestrial.xml` holds both countries; `state.json` → `terrestrial.selection` names the parts.
4. A region set in a tuner whose country is not chosen stays in the list (the status line says "also DE: set in a
   tuner"); in the tuner setup the region is still selected after the GUI restart.
5. Satellites: *My positions* → `satellites.xml` holds exactly the positions of the tuners (a box with 1–4 positions),
   the channel scan and the tuner setup still work; *All satellites* back.
6. A box with a positioner and USALS: *Visible arc* is offered and gives a range of positions.
7. Cable (if available): *Short* holds only CableBruteforce Kurz, *Extended* all seven.
8. **All lists for now**: the full lists are installed (also with a choice), the next update takes the choice again.
9. Change the tuner setup (another position), put the box in standby: at the next check the lists are updated again
   (log: "the tuner setup changed").
10. The phone page shows the same choice; a change there is in `/etc/channel-lists-update.conf` and on the TV.
11. Performance (performance page): start time of enigma2 and RSS after the start with all lists and with one country /
    the own positions (Solo4K, Zero 4K, an old box).

## Script (VTi 15/16, a Python 2 image, OpenPLi 9.2, DreamOS if available)

1. `channel-lists-update.sh suggest` shows the box strength, the time zone and per list the proposal and the border area.
2. `channel-lists-update.sh -c nl update`: `terrestrial.xml`/`cables.xml` hold NL and the common part; the log names the
   parts; `*.channel-lists-update.selection` next to the list.
3. `-c auto` with a region set in enigma2's settings (OpenATV `dvbt.terrestrial`, OpenPLi/VTi `terrestrial`): its country.
4. `-p auto` with the tuners file of the lite plugin or the settings; `-p 30W-45E`.
5. A box with BusyBox only (no GNU awk, sed, sha256sum from BusyBox): the parts are put together and checked.
6. `countries terrestrial`, `set COUNTRIES=nl,de`, `status` (line "lists:"), `cron` with `-c nl` in the job.
7. Back with `-c all -p all update`; `restore` removes the selection files; `previous` puts the list back with its
   choice: `-c nl`, `-c all`, `previous` leaves `*.selection` = `_common,nl`, and the next `-c all update` installs
   without `-f`.

## Lite plugin (VTi, a Python 2 image)

1. The menu line **Which lists** shows the choice; Satellites, Cable, Terrestrial, Search lists, All lists for now.
2. Terrestrial: *Border area: also BE,DE* saves `TERRESTRIAL_COUNTRIES=nl,be,de`; *Choose countries* ticks one by one.
3. After the GUI start the tuners file `/etc/enigma2/channellistsupdate/tuners` has the positions of the tuners.
4. Update now after a choice: the console shows "put together from N parts", the restart question follows.
