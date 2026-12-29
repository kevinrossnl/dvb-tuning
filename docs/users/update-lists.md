# Update lists

The plugin can update your lists by itself in standby, or when you press a button. Open **Menu > Plugins > Channel Lists
Update > Update lists**:

![The screen Update lists](images/update-lists.png)

- **To update by itself:** set **Automatic update** to *Weekly* or *Daily*, choose the time, and press GREEN.
- **To update now:** press YELLOW, **Update now**.
- **To see what changed:** choose **What's new**. This line appears after an update. See [What's new](whats-new.md).
- **To go back:** choose **Restore**. This line appears once there is a way back. See [Going back](going-back.md).

An update does not change your channels. To find new channels, run a channel search afterwards, or let the plugin [add new
channels automatically](new-channels.md).

## When the new list is used

The receiver reads the lists when its software (the GUI) starts.

- **After an automatic update** the plugin restarts the GUI in standby. The TV stays off.
- **After Update now** the plugin asks **Restart the GUI now?** With **No** the new list is used after the next restart,
  for example when you switch the receiver on from deep standby.

![Restart the GUI now?](images/restart-gui-question.png)

The plugin never restarts the GUI by itself while the receiver records, streams to another device, or has a timer that
starts soon.

**Was the receiver on or recording at the chosen time?** Then the update follows later, as soon as the receiver is in
standby. That can be at night. To limit this, choose for example *only within 60 min* in **Advanced > Catch up a missed
time**. The same setting counts for scans.

## A list that is very different

Is a new list very different from the one you use, for example with many positions missing? Then the plugin does not
install it by itself. This can be a mistake in the list of the project.

With **Update now** the plugin shows the numbers and asks whether to install it anyway. The default is No. Did you say
yes and is it wrong? Choose **Restore > Restore the previous satellites.xml**.

The first update does not ask this. The list that came with your box is often years old, so a big difference is normal.

## Cable and terrestrial receivers

Do you have a cable (DVB-C) or terrestrial (DVB-T/T2) tuner? Then the plugin also updates `cables.xml` or
`terrestrial.xml`, at the same time as the satellite list. This is on by default. You can switch it off in **Which
lists** with **Also update cables.xml** and **Also update terrestrial.xml**.

**Restore** brings back the previous or the original version of each file.

**ATSC** (United States, Canada, Bahamas, Dominican Republic, Mexico, South Korea): a
receiver with an ATSC or QAM-B tuner has the line **Also update
atsc.xml**. After the update, choose the list of your country or cable in the tuner setup of your receiver. This is not
tested with a real ATSC tuner yet. Please tell us how it goes.

## Which lists

**Which lists** is a line on the screen [Update lists](#update-lists). Press OK on it to choose which satellites and
countries are in your lists. Smaller lists let an older receiver start faster and use less memory. You can leave
everything at the default.

**Satellites:**

| Choice | What you get |
|---|---|
| *Default of this box* | All satellites. On a weak box (MIPS, or less than 512 MB of memory) only your positions |
| *All satellites* | All satellites, also on a weak box |
| *My positions* | The satellites set in your tuners |
| *Visible arc* | For a motor dish: the positions at least 10° above the horizon at your place |
| 30W-45E, 60W-75E | A fixed range |

**Countries in cables.xml** and **Countries in terrestrial.xml:**

| Choice | What you get |
|---|---|
| *Proposal* | The country of the region or provider set in your tuner, else of the time zone of the box |
| *All countries* | Everything |
| *Chosen countries* | The countries you tick |

Do you live near a border? Then the screen says so and shows the neighbouring countries first.

**Search lists for cable:** *Short* is enough for most receivers. *Extended* adds every search list.

**All lists for now** installs the full lists once. Use it to set up a new tuner, region or provider, because the tuner
setup only shows what is in the lists. The next update takes your own choice again.

A region, provider or position that is set in a tuner is always in the list, also when you did not choose its country.
Did you change the tuner setup? Then the plugin updates the lists again at its next check in standby.

The [lite plugin and the script](supported-images.md) use the same choice. How it works: [Lists per
country](../how-it-works/lists-per-country.md).
