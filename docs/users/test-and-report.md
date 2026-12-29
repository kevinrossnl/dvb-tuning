# Test and report a problem

Something does not work? Open **Menu > Plugins > Channel Lists Update > Test and report a problem**.

![Test and report a problem](images/test-and-report.png)

1. Press GREEN, **Self-test**. At the top you see what needs attention, and what you can do about it. Is all well, then
   it says "Everything OK" with the number of checks.
2. Is it about reception? Press YELLOW, **Tune test**. It tries up to three transponders of a satellite on a free tuner.
   It never interrupts live TV or a recording. If the cable to the dish is in use, it says so: try again in standby.
3. Still a problem? Press BLUE, **Report**, and scan the QR code with your phone. The phone must be on the same network.
4. On your phone choose **Open a GitHub issue with this report**. Read the report before you send it: **an issue is
   public**. Is the report too long for the link? Choose **Copy report** first and paste it into the issue.

After the self-test the screen looks like this:

![The result of the self-test](images/self-test.png)

Without OpenWebif the QR code opens a new issue with a short summary.

![Report a problem: the QR code for the report page](images/report-qr.png)

Common problems and what to do: [Something goes wrong](something-goes-wrong.md).

## What is in the report, and what is not

In the report:

- the model of the box, the image and its version, and the versions of Python and the plugin;
- the tuners, and which functions of enigma2 the image offers;
- which lists the box uses, with their date and size;
- whether the box can reach this project and the files pass the checks;
- the free space, and the last scan, upload and update;
- when you contribute: whether the token works.

Not in the report:

- the access token, or anything that looks like one;
- IP and MAC addresses, and the host names on your network;
- serial numbers and chip IDs;
- GitHub user names: your account is written as `<account>`, another owner of the fork as `<other account>`;
- the region or provider set in your tuners, which is written as `<region>`.

## Report problems after an update

Switch on **Advanced > Report problems** to hear about a problem by yourself. It is off by default.

The plugin then runs the self-test after every update of the lists. When a check fails, the TV shows the report screen
once, with the QR code. In standby it waits until you switch the box on. The same problem is not shown again.

Nothing is sent by itself. You decide whether to open an issue.

## From the command line

Log in to the box with telnet or ssh:

```
channel-lists-update --self-test
channel-lists-update --report
```

The report is also saved as `/tmp/channellistsupdate/report.txt`. The command line can not ask enigma2 about the tuners,
so the TV checks more. For scripts there is [the self-test as JSON](../plugin/self-test-json.md).
