# New channels after an update

With `new_channels = yes` in `[satellites]` the plugin searches the new and changed satellite transponders of an update, and
adds the channels it finds to the channel list. It is off by default. Off, no update keeps anything for it and no search
starts. For the user: [Add new channels automatically](../users/new-channels.md).

**Not tested on a receiver yet.** The tests run on a stand-in for enigma2 (`tests/clients/enigma2/test_new_channels.py`).
The steps for a real receiver are in the [box checklist](../users/box-checklist.md#new-channels-after-an-update).

## Which transponders

`queue_new_transponders` in `channel_lists_update.py` compares the list that was replaced with the new one, in the same way as
[What's new](../users/whats-new.md). It keeps the new and changed transponders of the positions in the tuners in
`state.json`, under `new_channels`:

| Key | What |
|---|---|
| `queue` | The transponders that wait, at most 200 |
| `searched` | What was searched and when. A line that leaves the list and comes back within 60 days is not searched again |
| `tries`, `next_at`, `running` | The tries of this search, when the next one may start, and whether one runs |
| `last` | The result of the last search |
| `news` | The channels for "What's new" and the note on the TV |

Nothing is kept after the first installation, or for a satellite that was not in the old list.

Just before the search, each line is looked up in the list that enigma2 has loaded. A line that is not there any more, or
without a tuner that may be used, is dropped. For a positioner the rule of the [scans](automatic-scan.md#the-quick-scan)
counts.

## When

The scheduler starts it by the same rules as a [scan](automatic-scan.md#when-a-scan-runs): standby, nothing records, no timer
soon, a free tuner, no other job. It also waits until enigma2 has read the new list. The [time
window](automatic-scan.md#time-window) does not count, because the search always comes after the update.

One search takes at most 40 transponders. What is left waits 20 hours. The expected time is 20 seconds per transponder and 5
minutes.

**When it is stopped** it is tried again after 15, 30 and 60 minutes, and then once per 20 hours. After six tries it is given up.
A try is counted before it starts. So a receiver that crashes in the search does not do it over and over.

## Why nothing else changes

enigma2's service scan does more than add channels. It also gives known channels the name of the provider, changes
transponders, and replaces the LastScanned bouquet. So the plugin does not keep the result of the scan. `NewChannelsJob` in
`plugin.py` is the [full scan](automatic-scan.md#the-full-scan) with these differences:

1. **Save.** enigma2 first writes its channel list, because it keeps some choices only in memory. Not on a full flash.
2. **Backup.** The same backup and marker as the full scan.
3. **Scan.** Only the transponders of the search, without a network search. The channels in memory stay there.
4. **Restore.** The channel list of before is put back and checked, as after a full scan.
5. **Add.** `add_channels` in `scanlogic.py` adds the channels that were not in the list to `lamedb` and `lamedb5`. Every old
   line must still be there in the same order, else nothing is written. Then enigma2 loads the list again.

A power cut up to step 4 leaves the marker, so the next start restores the list. In step 5 each file is replaced in one step. When
a file can not be written, both get their old content again.

**Which channels are new:** those with a service ID, namespace, TSID and ONID that the list does not have, on a searched
transponder. enigma2 gives them its own mark for new channels (flag 64). A `lamedb` of another form than version 4 or 5 is
not touched.

**A transponder on another frequency.** With the same IDs in the list on another carrier, the transponder is left alone and
counted. Adding its new channels would put them on the old frequency.

## Taking the channels back

`new-channels.json` has the IDs of every channel that was added. It is written before the channel list. `take_channels_back`
removes those channels, except the ones that a bouquet or a timer names. An empty transponder can stay behind; it does
no harm.
