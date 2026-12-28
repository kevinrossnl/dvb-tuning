# What's new

After an update, **Update lists** shows a line "What's new" with the date. Choose it to see which satellites and
transponders are new, gone or changed.

![The screen What's new](images/whats-new.png)

To find the channels of a new transponder, scan that satellite or region again. For satellites the plugin can also [add new
channels automatically](new-channels.md). The list then starts with the channels it added.

## How to read it

The list starts with your own satellites, and the region or provider set in your tuner:

- `+` is a new transponder;
- `-` is a transponder that is gone;
- `~` is a transponder with other values.

Below it, "Newest version of the satellite list" says what changed for everyone in the version you just got. The two
parts can differ, because your box may have skipped a few versions.

On a cable or terrestrial receiver the list ends with a line per file, for example "cables.xml: 12 transponders added, 3
removed".

- **After the first update** there is nothing to compare with. The screen then only says how many satellites and
  transponders the new file has.
- **After you chose other countries** the line says "cables.xml: the list now follows your choice of countries". Only
  real changes in the countries you kept are counted.

## The note on the TV

Did an update in standby change something for your own satellites or region? Then a note shows it once, for ten seconds,
shortly after you switch the receiver on:

![Changed for your satellites and regions](images/whats-new-note.png)

- You need no button to close it, and it takes no key of the remote control.
- It only shows over live TV, also while the box records in the background.
- It does not show after deep standby. **What's new** always has the details.

You can switch the note off with **Advanced > Show what's new after an update**.
