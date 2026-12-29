# FAQ

**Does the plugin change my channel list?**
No, unless you ask for it. It only updates the lists that the channel search uses. Your channels and favourites stay as
they are. Run a channel search after an update to find new channels, or let the plugin [add new
channels](new-channels.md). That is off by default, and it only adds.

**Is the satellites.xml of my image lost?**
No. It is never changed. See [Going back](going-back.md).

**Do I need a GitHub account?**
Only to contribute scans. Updating the lists needs no account.

**Will a scan interrupt TV or a recording?**
No. Scans and updates run by themselves only in standby. They wait while the receiver records or streams, or when a timer
starts soon. A scan stops when a recording starts or when you switch the receiver on. Only **Scan now** stops live TV,
because you start it yourself.

**Which receivers work?**
Most enigma2 receivers with a recent image. See [Supported images](supported-images.md).

**In which languages is the plugin?**
In English and 45 other languages; it follows the language of your box. All except English, German and Dutch need a small [language
pack](install.md#your-language). Dutch was checked by hand. The other languages are a machine translation. Corrections
are [welcome](../plugin/languages.md).

**The plugin says my region has another name now. What does that mean?**
The regions in our `terrestrial.xml` follow the official source of the country. So a region can have another name than in
the list of your box. The plugin changes your setting by itself. Your channels, favourites and timers stay as they are.
Was your region split? Then the plugin asks once which part you use. You can choose another region at any time in the
tuner configuration.

**Which region has my town?**
Look at [the maps](https://kevinrossnl.github.io/dvb-tuning/map/index.html): choose your country, then tap your area or type your
town. The page shows the name of the region as your receiver has it, and its channels.

Is there no map of your country? Open [the reports](https://github.com/kevinrossnl/dvb-tuning/tree/results/reports) > `terrestrial` > your country, for example
`nl.md`. Search the page for your town. The column "Places" shows the region it is in.

**Why is there no terrestrial list for my country?**
An enigma2 receiver knows DVB-T and DVB-T2 for television through an aerial. Some countries use [another
system](../how-it-works/cables-terrestrial-values.md#countries-with-another-television-system), which your tuner can not
receive, so a list would not help you:

- **DTMB:** China, Hong Kong, Macau and Cuba, for example. Pakistan tests with it.
- **ISDB-T:** Japan and Brazil, for example.
- **ATSC:** the United States, for example. A receiver with an ATSC tuner uses [`atsc.xml`](update-lists.md).

For any other country without a list we have no good source yet. Do you know one? [Open an
issue](https://github.com/kevinrossnl/dvb-tuning/issues/new/choose).

**Why is a transponder or channel not in the list?**
Open [the reports](https://github.com/kevinrossnl/dvb-tuning/tree/results/reports), then the page of your satellite or country. Look under
"Not in the list": the reason stands behind the line. Is the list wrong? [Open an
issue](https://github.com/kevinrossnl/dvb-tuning/issues/new/choose).

**Something does not work.**
See [Something goes wrong](something-goes-wrong.md).

## Removing the plugin

**How do I remove the plugin?**
Menu > Plugins > red button (Remove Plugins). Or on the box: `opkg remove enigma2-plugin-extensions-channellistsupdate`.

**What happens to my settings and lists?**

- **The GitHub token** is removed from the box. Revoke it on GitHub too: see [Stop, or after a
  leak](tokens.md#stop-or-after-a-leak).
- **The other settings** stay, so a new installation starts with them.
- **The lists** in `/etc/enigma2` stay, also the ones the plugin installed. There is one exception. Did the plugin give
  the region or provider of a tuner another name? Then you get your earlier list and your earlier name back.

**How do I get the satellites.xml of my image back?**
The easiest is before you remove the plugin: see [Going back](going-back.md). After removing, do this on the box:

1. Run `rm /etc/enigma2/satellites.xml`. For the other lists it is `cables.xml` or `terrestrial.xml`.
2. Did you have a file of your own before the first update? Then copy it back instead:
   `cp /etc/enigma2/channellistsupdate/satellites.xml.own /etc/enigma2/satellites.xml`.
3. Restart the GUI or the receiver.

**I removed the plugin, but it is still there. What now?**
A removal can stop halfway. Install the plugin again and remove it once more. Or clean up by hand:

1. Run `rm -rf /usr/lib/enigma2/python/Plugins/Extensions/ChannelListsUpdate`.
2. Run `rm -f /etc/opkg/channellistsupdate-feed.conf`.
3. Remove the GitHub token: `rm -f /etc/enigma2/channellistsupdate.token`.
4. Look in `/etc/enigma2/channellistsupdate.conf`. Does `token_file =` name another file? Remove that file. Is there a
   token behind `token =` or `token:`? Remove that text.
5. Restart the GUI.
6. Always revoke the token on github.com: see [Stop, or after a leak](tokens.md#stop-or-after-a-leak). Only then a copy
   of it is useless.

**There is a file `channellistsupdate-feed.conf-opkg` in `/etc/opkg`. What is it?**
It is the feed file of the new version. The one on your box was different, so `opkg` kept both. Compare them with
`cat /etc/opkg/channellistsupdate-feed.conf*`.

- You changed nothing yourself? Take the new one:
  `mv -f /etc/opkg/channellistsupdate-feed.conf-opkg /etc/opkg/channellistsupdate-feed.conf`
- You changed the feed yourself, for example to switch it off? Keep yours and remove the other one:
  `rm -f /etc/opkg/channellistsupdate-feed.conf-opkg`

Is the file still there after you removed the plugin? Remove it with the same `rm`.
