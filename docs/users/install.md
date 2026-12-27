# Install the plugin

The plugin works on images with Python 3.9 or newer, such as OpenATV, OpenPLi and OpenViX. Do you have another image?
See [Which plugin for which image](supported-images.md#which-plugin-for-which-image).

You need no account.

## Install on a box

1. Log in to the box with telnet or ssh and run:

   ```
   wget -O /tmp/channellistsupdate.ipk https://github.com/kevinrossnl/dvb-tuning/releases/latest/download/enigma2-plugin-extensions-channellistsupdate_all.ipk
   opkg install /tmp/channellistsupdate.ipk && init 4 && sleep 5 && init 3
   ```

   The TV picture is gone for a moment, because the software of the box restarts.
2. Open **Menu > Plugins > Channel Lists Update**.

   ![The Channel Lists Update tile in the Plugin Browser](images/plugin-browser-tile.png)

3. Answer **Yes, keep up to date**. The box now looks for a new list once a week, in standby.

The question only comes when you open the plugin, not after the restart. Your channels and favourites do not change.
Next: [First start and the main screen](first-start.md).

**The download fails?** Download the file from the
[latest release](https://github.com/kevinrossnl/dvb-tuning/releases/latest) on a PC. Copy it to
`/tmp/channellistsupdate.ipk` on the box, for example with WinSCP or FileZilla. Then run only the `opkg install` line.

## New versions

New versions of the plugin come with the software update of your image. By hand: `opkg update && opkg upgrade`.

You do not want that? See [Switching the feed off](../plugin/update-chain.md#switching-the-feed-off).

## Your language

English, German and Dutch are in the plugin. For another language the plugin asks once whether it should install the
**language pack**. That needs an internet connection.

Did you answer no, or did it fail? Choose **Install the language pack** at the bottom of the main screen. Without the
pack everything works too, mostly in English.

You can also install it by hand. The last part is the language code, for example `fr`, `pl`, `es` or `pt-br`:

```
opkg update
opkg install channellistsupdate-locale-fr
```

A box without internet:

1. On a PC, download `channellistsupdate-locale-<language>_<version>_all.ipk` from the
   [latest release](https://github.com/kevinrossnl/dvb-tuning/releases/latest).
2. Copy it to `/tmp` on the box and run `opkg install` on that file.
3. Restart the GUI.

## Remove

Use the plugin browser of your image: Menu > Plugins > red button. Or by hand:

```
opkg remove enigma2-plugin-extensions-channellistsupdate
```

What stays on the box, and what to do when something is left: see the [FAQ](faq.md#removing-the-plugin).

To remove only a language pack: `opkg remove channellistsupdate-locale-fr`.

## Good to know

- The brand of the box does not matter.
- The settings page for the phone needs OpenWebif.
- After an update in standby only the software of the box restarts. The TV stays as it is, with two exceptions. In
  OpenViX with HDMI-CEC on, and in OpenPLi with "Handle deep standby events" on, the image itself can switch the TV on.
  The plugin then lets it be switched off again.

**Something wrong?** See [Something goes wrong](something-goes-wrong.md).
