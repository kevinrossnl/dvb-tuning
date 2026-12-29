# The settings page (phone or computer)

You can change all settings in a browser on your phone or computer. That is easier than typing with the remote control.

1. Connect the phone or computer to the same network as the receiver.
2. On the TV choose **Advanced > Set up from your phone** and scan the QR code. Or open
   `http://<receiver>/channellistsupdate` yourself. OpenWebif also lists the page under **Extras**.
3. Change what you want and press **Save** in that part of the page.

The page needs OpenWebif. When OpenWebif is not there, the TV says so.

![Set up from your phone: the QR code on the TV (example address)](images/phone-setup-qr.png)

The QR code works for one phone and one save, for at most 10 minutes, while its screen is open on the TV. "This link was
already used." means: open the QR code screen on the TV again.

## What is on the page

The page has the same four parts as the main screen on the TV: [Update lists](update-lists.md), [Contribute
scans](contribute-scans.md), [Test and report a problem](test-and-report.md) and [Advanced](advanced.md). A problem is
shown at the field it is about.

<details>
<summary>Show a picture of the whole page (it is long)</summary>

<img src="images/phone-page.png" alt="The settings page on the phone, from top to bottom (example values)" width="320">

</details>

## Keep it safe

- **Without an OpenWebif password anyone on your network can control this receiver completely.** They can also change
  this page and press Yes on the TV through OpenWebif. Do you not trust every device on your network? Switch on *Enable
  HTTP Authentication* in the settings of OpenWebif, and set a root password on the box with `passwd`.
- **The page is not encrypted.** Someone who can read the traffic of your network can see what you type, also a new
  token. Use the page only on a network you trust.
- The page never shows a saved token. Leave the field empty to keep the token.

## Why the TV sometimes asks for Yes

Some changes decide where your data goes or which list is installed. The page saves these only after you answer **Yes**
on the TV. This question prevents mistakes, not attacks.

The TV asks this when you change:

- the token, the GitHub account, the repository or the source of the lists;
- **Contribute scans** or **Send right after the scan**, to on;
- the sharing of cable or terrestrial data, to on (the page first wants a tick below the warning);
- the scan type to the full scan, or scanning behind a positioner to on.

While you contribute, the TV also asks when more data would leave the box. That is when you switch on an automatic scan
or **Send the channels too**, or choose the channel list of the box as scan type.

The question waits 5 minutes. In standby it comes when you switch the receiver on. Until you answer, the phone
shows "Look at the TV and choose Yes."; **Cancel** takes the change back.

When you switch on Contribute scans, the question names everything that goes with it and what becomes public.

Did the settings change on the TV while the page was open? Then the page saves nothing. It shows the current settings, so you can choose
again.

The TV does **not** ask when:

- OpenWebif asks for a password, because then you already logged in; or
- you opened the page with the QR code, because then you are at the TV.

The first lines of the page say which of the two ways is on. How the page is protected: [The settings page:
protection](../plugin/settings-page-protection.md).
