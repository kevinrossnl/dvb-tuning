# Add new channels automatically

After an update of the lists the plugin can search the new transponders for you, and add the channels it finds. This is
off by default.

It was tested on one receiver, a Vu+ Solo4K with OpenATV 8.0, also with a recording and a power cut in the middle of a search. Make a backup
of your settings before you switch it on, and please [tell us](test-and-report.md) how it goes on yours.

## Switch it on

1. Open **Menu > Plugins > Channel Lists Update > Advanced**.
2. Set **Add new channels automatically** to *On* and press GREEN.

The line is only there when a satellite is set in your tuners. You can also switch it on with the [settings
page](settings-page.md). The TV may then ask you to confirm it.

## What happens

- After an update the receiver first restarts its software in standby, as always. Then it searches, still in standby.
- It only searches transponders that are new or changed in the list, on satellites that your tuners receive.
- It adds the channels that were not in your channel list yet.
- It searches at most 40 transponders in one go. The rest follows the next night.
- It searches each transponder once. Was there no reception that night? Then run a channel search yourself.

It waits while the receiver records or streams, and when a timer starts soon. It stops when a recording starts or when you
switch the receiver on. Your channel list is then as it was, and the search is tried again later.

A satellite that needs the motor of the dish is only searched with **Also scan behind a positioner** on.

## What does not change

Your own channels, their names and order, your bouquets and your favourites stay as they are. The plugin never removes a
channel by itself. Nothing is sent, and you need no GitHub account.

A new channel is not put in a bouquet. Look for it in the channel list, under the satellite or its provider. Most images also show
new channels in a list of their own, **New**.

**What's new** in **Update lists** says which channels were added. The [note on the TV](whats-new.md#the-note-on-the-tv)
says how many.

## Removing the channels

1. Open **Update lists > Restore**.
2. Choose **Remove the channels that were added automatically** and answer **Yes**.

Channels that you put in a bouquet, or that a timer uses, stay.

## What it can not do yet

- **Cable and terrestrial:** only satellites are searched.
- **A transponder that moved to another frequency:** your channels on it stay on the old frequency. **What's new** says how
  many there are. Run a channel search for them.
- **The first update:** there is nothing to compare with, so nothing is searched.
- **An update by the command line or the shell script:** only updates by the plugin itself count.
