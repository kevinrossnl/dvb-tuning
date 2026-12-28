# Going back to the list that came with your box

The list that came with your box is still there. To use it again:

1. Open **Menu > Plugins > Channel Lists Update > Update lists**.
2. Choose **Restore**, then **Use the list that came with the box again**.
3. Answer **Yes**, and restart the GUI when the plugin asks.
4. You want no new updates? Set **Automatic update** to *Not automatically* and press GREEN.

To go back only one update, choose **Restore the previous satellites.xml** in step 2.

**Cable and terrestrial:** choose **Use the cables.xml that came with the box again** or the same line for
`terrestrial.xml`. To stop new versions of that file, switch off **Also update cables.xml** in **Update lists > Which
lists**. The region or provider of your tuner gets its earlier name back after the restart.

**Your own list:** did you put a `satellites.xml` of your own in `/etc/enigma2` before the first update, for example with
a settings package? The plugin kept a copy of it. **Restore > Put your own satellites.xml back** brings it back, also
after many updates. The same goes for `cables.xml` and `terrestrial.xml`.

**Channels that were added automatically:** choose **Remove the channels that were added automatically**. See [New
channels](new-channels.md#removing-the-channels).

Did you already remove the plugin? See the [FAQ](faq.md#removing-the-plugin).
