# Contribute scans

Your box can check which transponders it receives and send the result to this project. That makes the lists better for
everyone. It is optional and needs a free GitHub account.

- **When:** in standby, once a week if you like. It never interrupts TV or a recording.
- **Public:** your GitHub name and account number, the name and country of the receiver, and the dish sizes. Also the
  transponders with their signal values, the name of the tuner, and the channels on them.
- **Never sent:** what you watch, recordings, favourites, your IP address.

The full list is in [What is uploaded](../plugin/what-is-uploaded.md).

No enigma2 box, but TVHeadend? See [Contribute scans from TVHeadend](contribute-tvheadend.md).

## Switch it on

1. Open *Contribute scans* and switch it on.
2. Check the country, the dish sizes and the receiver name: [what you fill in](#what-you-fill-in). Press GREEN, **Agree, continue**.
3. Scan the QR code with your phone, log in to GitHub, type the code and press *Authorize*. This gives the box access to
   all your public repositories. [Your own token](tokens.md) can do less.
4. Press YELLOW, **Send now**, for a first result. Or wait for the next scan.

![Contribute scans, step 1 of 2: what happens and what becomes public](images/consent.png)

![Contribute scans, step 2 of 2: the QR code and the code to type on GitHub (example)](images/link-github.png)

### What you fill in

At step 2:

- **Country**: only the two-letter code is sent, for example `NL`. The plugin suggests the country of the time zone of
  your box.
- **Dishes**: choose the size of every dish. *Don't know* is a fine answer, but you have to choose something. With the
  size, the signal values of different receivers can be compared.
- **Receiver name**: the plugin suggests the model of the box. The name is public, so never use the name of a room or a
  person.
- **Send the channels too**: on by default. Off sends only the transponders. You can change this later on the screen
  Contribute scans, or on the [settings page](settings-page.md).

Did the plugin guess your dishes wrong? Open **Dishes > Which dish each satellite is on**. Give satellites that are on
the same dish the same number.

RED, **Cancel**, leaves contributing off. Without a link to GitHub it also stays off.

To use your own token at step 3, press BLUE, **Token via phone**. Or press YELLOW, **Token on the TV**, and type it with
the number keys or a USB keyboard. The TV never shows the token, only
dots. In this picture nothing is typed yet:

![The screen for the token on the TV, still empty](images/token-on-tv.png)

## When it is on

![Contribute scans, on and linked](images/contribute-scans.png)

- **GitHub**: link again, or remove the link of this receiver.
- **Dishes**: did you add a dish? Then choose its size here. Scans are not sent while a dish has no size.
- **When and what**: when the receiver scans, and which satellites.
- YELLOW, **Send now**: sends the last scan. The TV first shows what it will send.
- BLUE, **Test connection**: checks the link with GitHub.

Your scan arrives at the project as a proposal, a *pull request*. It is checked and merged automatically when it passes.
The result is a comment on the pull request, with what you can do when it does not pass.

**Merged, but nothing changed?** That is normal. One account alone only makes a proposal. The value counts when a second
account reports the same. More: [How scans count](../how-it-works/receiver-scans.md#how-scans-count).

## When and what

![When and what](images/when-and-what.png)

- **Automatic scan**: *Not automatically*, *Weekly* or *Daily*, with the day and time.
- **Scan type**: see the table.
- **Satellites**: which satellites to scan. All or none switched on means all, also satellites you add later.
- YELLOW, **Scan now**: starts a scan at once and stops live TV during the scan. Closing the screen stops the scan.

| Scan type | What it does | Time |
|---|---|---|
| **Quick: known transponders** (the default) | Checks the transponders in the list, and tries at most 20 new frequencies that providers announce. Your channel list does not change | About 25 minutes for four satellites |
| **Thorough: full scan** | Also finds other new transponders. Your channel list is put back afterwards | Up to 45 minutes |
| **No scan: the box's channel list** | Sends the channel list of the box | None |

Use the quick scan unless you know that you want more.

**A motor dish:** satellites that need the motor are skipped, because checking them turns the dish. To include them,
switch on **Advanced > Also scan behind a positioner**.

**Weak transponders:** after a scan the TV can show a list such as "19.2E 11229 V: 0.4 dB". These transponders only just
work. Look at them when you point the dish more precisely.

## Cable and terrestrial (opt-in)

This is off until you switch it on. Read this first:

> **This becomes public on GitHub: your account, your country and your cable provider or transmitter region. From that, others
> can see roughly where you live. It stays in the history, also when you stop later.**

Satellite scans do not show where you live.

1. Open **Contribute scans > Share cable and terrestrial**. You only see this line with a cable or terrestrial tuner.
2. Switch on **Share cable transponders and channels** or **Share terrestrial transponders and channels**. The TV shows
   the warning and asks whether you are sure. On the phone page you tick that you understand it.
3. Fill in the provider or region, or leave it empty. Empty means the provider that most of your channels name. Never
   fill in a town or a street.

A maintainer reads a new name before it is accepted.

**Only a Yes on your own receiver counts.** Settings that you copied from another receiver do not share anything. The TV then asks
when you open **Contribute scans**.

**To stop:** switch it off in the same place. Nothing new is sent. What was sent before stays in the history on GitHub.

Only the quick scan and the channel list of the box send cable and terrestrial. The full scan only scans satellites.

**The tuner receives cable or antenna, but not both at once?** On OpenATV the quick scan checks both. Switch off what you
do not use in the tuner setup; that saves a lot of time. On other images the scan only checks what the tuner is set to.
**When and what** shows what the last scan skipped. More: [The automatic scan](../plugin/automatic-scan.md).

## Translations

Do you see a wrong text in your language? You can correct it: [Languages](../plugin/languages.md).
