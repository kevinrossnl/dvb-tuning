# Versions and compatibility

## What the plugin needs

- **Python 3.9 or newer.** The self-test fails and the command line stops on an older one.
- **opkg.** The package is for every processor (`all`). It depends on `enigma2`, on `ca-certificates`, and on the parts of
  the Python library that images pack apart. opkg installs what a bare image lacks.
- **Some functions of enigma2.** At the start the plugin checks them: the raw channel, the tuning parameters,
  `eComponentScan`, NimManager and the GUI restart. When one is missing, only the part that needs it is switched off, with
  a message. Updating the lists and sending the channel list of the box keep working.

## The format of a contribution

- `<name>.json` has a `format`: `1`, or `2` with the dish sizes. The plugin always asks for the dish sizes, so it sends
  `2`. The command line on its own sends `1`. See [What is uploaded](what-is-uploaded.md#namejson).
- The check of a pull request only accepts formats it knows. Scans already in the repository keep working.
- A new version of the plugin alone is no reason to upload: `version` and `format` are not compared.

## The minimum version

Before every upload the tool reads `clients/common/minimum-version.json` of the upstream repository:

```json
{"minimum": "1.0", "message": "..."}
```

An older plugin uploads nothing and says that it must be updated. The check of the pull request refuses it too. Without
this file uploads go on as usual.

## The channel list of the box

With the scan type "No scan: the box's channel list" the plugin reads the `lamedb5` or `lamedb` of the box. It only
accepts the versions `/5/` and `/4/`, as the generator does. Anything else is refused with a message.

## Screens are dicts

enigma2's `Screen` is a subclass of `dict`: its widgets are the items. The skin code of an image calls the methods of
`dict` on every screen; OpenATV 7.x calls `screen.keys()`.

So never set an attribute on a screen with the name of a method of `dict` or `Screen`, such as `keys`, `values`, `items`,
`get`, `update` or `pop`. The rows of a setup screen are in `row_keys`. `tests/clients/enigma2/test_screen_names.py`
checks every screen.
