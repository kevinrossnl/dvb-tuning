# Something goes wrong

Look for your problem on this page. Is it not here, or does it not help? Run the [self-test and send a
report](test-and-report.md).

## The plugin does not install

- **The download fails, or `wget` gives an error.** Download the file on a PC and copy it to the box. See
  [Install](install.md#install-on-a-box).
- **`opkg` says that `python3-core` is missing.** Your image has Python 2, or is too old. See [Which plugin for which
  image](supported-images.md#which-plugin-for-which-image).
- **`opkg update` gives an error for `channellistsupdate-feed`.** The box can not reach GitHub at that moment. The other
  feeds of your image are still read. Does it stay? Then you can [switch the feed
  off](../plugin/update-chain.md#switching-the-feed-off).

## The lists are not updated

Look at the bottom of **Update lists**, or run the self-test.

| What you see | What to do |
|---|---|
| Automatic update is *Not automatically* | Choose *Weekly* or *Daily* and press GREEN |
| "the server could not be reached" | Check the network connection of the receiver |
| "GitHub's limit for this internet connection was reached" | Wait. The plugin tries again later |
| "GitHub has a problem (server error)" | Wait. The plugin tries again later |
| "repository not found or private", or a 404 | Set the repository in **Advanced** back to `kevinrossnl/dvb-tuning` |
| "no space left on the flash of the receiver" | Remove files or plugins you do not need, then update again |
| "the clock of the receiver is wrong" | Set the time, or a time server, in the settings of your image |
| "not installed: very different from the file in use" | Probably a mistake in the list of the project. Wait for the next version. With **Update now** you can look at the numbers and decide yourself |

When an update fails, the receiver keeps using the list it has.

## The lists are updated, but I see no new channels

An update does not change your channels. Restart the GUI if the plugin says that a new file waits. Then run a channel
search on that satellite, region or provider. For satellites the plugin can [do that for you](new-channels.md).

## The scan does nothing or finds little

- **"No satellites configured for the tuners."** Set up your tuners first, in Menu > Setup > Service searching > Tuner
  configuration.
- **Satellites are skipped.** They need the motor of the dish. See [A motor
  dish](contribute-scans.md#when-and-what).
- **Transponders are missing that you do receive.** With Unicable, JESS or an FBC tuner tuning can take longer. See
  [Slow tuners](supported-images.md#slow-tuners).
- **The scan stopped.** A recording started, or someone switched the receiver on. The scan is tried again later.

## My scan is not sent

- **"Choose the size of every dish", or "Choose the country of the receiver".** Fill it in on the screen **Contribute
  scans**. *Don't know* is a fine answer for a dish.
- **"the access token was not accepted (401)".** The token ended or was revoked. Link again with **Contribute scans >
  GitHub**.
- **"already uploaded today".** A receiver sends at most once a day. Try again tomorrow.
- **"open the pull request on GitHub".** You use your own token. Open your fork on github.com and press *Compare & pull
  request*, then *Create pull request*. You do this once.

### Your fork is behind

Your copy of the project on GitHub is too old, and the receiver may not update it. The TV gives three choices:

- **Do it myself**: open your fork on GitHub with the QR code and press **Sync fork**. Then choose **Try again** on the
  TV.
- **Automatically from now on**: the plugin updates your fork itself from now on. This needs an extra permission. Read
  [what that permission allows](tokens.md#update-my-fork-automatically) first.
- **Later**: the scan stays on the receiver and is sent at the next try.

## The TV switches on after an update

In some images this happens when the GUI restarts. See [Good to know](install.md#good-to-know).

## I want everything as it was

See [Going back to the list that came with your box](going-back.md) and [Removing the plugin](faq.md#removing-the-plugin).
