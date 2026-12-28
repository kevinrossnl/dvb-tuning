# Advanced

You hardly ever need these settings. Everything works with the defaults.

![Advanced](images/advanced.png)

| Setting | Default | What it does |
|---|---|---|
| **Catch up a missed time** | *Always* | How long after the planned time an update or scan may still start. See [Update lists](update-lists.md#when-the-new-list-is-used) |
| **Show what's new after an update** | On | Shows [a short note on the TV](whats-new.md#the-note-on-the-tv) when something changed for you |
| **Report problems** | Off | Tells you when the self-test finds a problem after an update. See [Report problems](test-and-report.md#report-problems-after-an-update) |
| **Add new channels automatically** | Off | Searches new transponders after an update and adds the channels. See [New channels](new-channels.md) |
| **Send right after the scan** | On | Off keeps a scan on the receiver until you press **Send now** |
| **Also scan behind a positioner** | Off | Also scans satellites that need the motor. This moves the dish |
| **Update my fork automatically** | Off | Read [what it allows](tokens.md#update-my-fork-automatically) before you switch it on |
| **Set up from your phone** | | Shows the QR code of the [settings page](settings-page.md) |

Does **Catch up a missed time** say *Own setting (see the settings file)*? Then the file has two different values, for the
update and for the scan. The screen keeps them until you choose another value.

## For developers

At the end is a block **For developers: only change this if you know what you are doing**. It has the repository, the
upload mode, the owner of the fork, the branch for pull requests and the source of the lists. Leave these as they are.

![Advanced: the fields for developers, apart](images/advanced-developers.png)
