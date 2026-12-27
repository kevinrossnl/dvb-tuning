# Test: the lists from JSON

The [JSON lists](../data/tuning-list.md) are a draft. The plugin and its command line can already make the lists of a receiver from them,
to try the format. It is off. There is no screen for it, and nobody needs it to keep a receiver up to date.

## Switching it on

Set `json_draft` in `[upload]` of `/etc/enigma2/channellistsupdate.conf` to the place of `json-draft/`:

```ini
json_draft = /media/hdd/json-draft
```

- A folder of the receiver, or an `https://` address. A token is never sent to it.
- It works for lists of chosen countries and positions ([Lists per country](updating-the-lists.md#lists-per-country-and-per-position)). A box that takes a full list gets the xml.
- The settings screens do not show it, and saving keeps it. Empty: off.

Try it without installing something:

```sh
channel-lists-update --update-satellites --dry-run
```

The line "test: 4 of the 4 parts were made from the JSON lists" says that it worked.

## What it does

1. The choice of the countries and positions, and the search lists, are those of the xml lists (`index.json` of `formats/enigma2/`).
2. For every country and position it reads the JSON file, checks its SHA-256 against the JSON index and makes the xml part from it
   (`tuninglists.py`).
3. A file that is damaged, is not there or has fewer transponders than the xml part is not used. A line says so, and the xml is taken.
4. The result goes through the same checks as always, and is installed as `satellites.xml`, `cables.xml` or `terrestrial.xml`.

So enigma2 does not notice it. Only a program that reads the JSON itself loads less ([measurements](#measured)).

## What differs from the xml

- A value that the standard of a system does not have is not in the JSON, such as a code rate for DVB-C. In the xml it becomes "auto".
- The flags of a few cable providers: always 9.

## Measured

2026-12-27, reading the published lists with the Python of the box (3.14), the middle of five times:

| Lists | VU+ Solo4K, xml | JSON | VU+ Zero 4K, xml | JSON |
|---|---:|---:|---:|---:|
| terrestrial, NL, DE and BE (854 transponders) | 25 ms | 10 ms | 29 ms | 12 ms |
| terrestrial, all (15194) | 447 ms | 213 ms | 509 ms | 236 ms |
| cable, NL (1914) | 47 ms | 22 ms | 54 ms | 26 ms |
| cable, all (15667) | 344 ms | 181 ms | 390 ms | 216 ms |
| satellites, four positions (254) | 8 ms | 5 ms | 10 ms | 6 ms |
| satellites, all (3344) | 153 ms | 90 ms | 170 ms | 103 ms |

JSON takes half the time of xml, and about the same memory. The larger gain is in reading only the countries and positions in use: that
is 10 to 40 times as fast, with either format. enigma2 reads its xml in C++, which is faster than Python: 183 ms for a `cables.xml` of
816 kB and 145 ms for a `terrestrial.xml` of 368 kB on the Zero 4K.
