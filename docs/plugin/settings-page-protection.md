# The settings page: protection

OpenWebif serves the settings page at `http://<receiver>/channellistsupdate`. Anyone on the network can open it. This page
says how the plugin limits what they can change. How to use the page: [The settings
page](../users/settings-page.md). Code: `webconfig.py`.

**What this can not do:** without a password in OpenWebif, anyone on the network controls the receiver completely.
OpenWebif can press the keys of the remote control, also Yes on the question of the plugin. It can also install packages.
The question prevents mistakes, not attacks. The self-test warns when a token is set and OpenWebif has no password.

## Three ways to save

| How the page was opened | What happens to a sensitive change |
|---|---|
| OpenWebif asks for a password (`config.OpenWebif.auth`, or `https_auth` for https) | Applied at once |
| With the QR code, while its screen is open on the TV | Applied at once |
| Any other way | Waits for **Yes on the TV** |

Changes that are not sensitive are always applied at once. The choice of **Which lists** is one of them: it goes to
`/etc/channel-lists-update.conf` and reveals nothing.

## Sensitive changes

- **Where data goes:** the token, the upstream repository, the fork owner, the branch for pull requests, the upload mode
  and branch, and `github_client_id`.
- **Which file is installed:** the source of the lists (branch:path).
- **Switched on:** contributing, sending right after the scan, and sharing cable or terrestrial.
- **What a scan does to the box:** the full scan as scan type, scanning behind a positioner, and adding new channels
  automatically.
- **Only while contributing is on:** an automatic scan switched on, the channel list of the box as scan type, and "Send the
  channels too" switched on.

Switching any of these off is not sensitive. **Forget the token** is.

## The question on the TV

- It says exactly what changes. Of a token it only says "new token" or "will be removed". The default is No.
- Sharing cable or terrestrial shows the warning about what becomes public. The page itself wants a tick below that warning, also when a
  change is applied at once.
- Switching contributing on names every value that goes with it, and what becomes public. Yes switches on exactly those values.
- The page shows the outcome until the next save, for at most 5 minutes.
- It expires after 5 minutes. One change waits at a time; a new one replaces it.
- In standby it appears when the receiver is switched on.
- Meanwhile the phone shows a page without the form, which refreshes itself every 5 seconds. So nothing typed is lost.

**Sign in with GitHub** saves a token. From a page without a password or QR code it is therefore not offered; the user
starts it on the TV. The page then only says that a sign-in runs. The code and Cancel are on the TV.

## The QR code

The QR code has a key in its address. The key is valid for one save, while the screen is open, and for at most 10 minutes.
The first request with the key gives its rights to the session cookie of that browser. The page then reloads without the
key. So a copy of the link, for example from the debug log of enigma2, is useless.

## Other protection

- **Another website can not change anything.** Every change needs a form token of the page and a session cookie
  (`SameSite=Strict`, `HttpOnly`). The `Origin` or `Referer` must be the receiver. Opening the page never changes anything.
- **DNS rebinding.** The page only answers to an IP address or the host name of the receiver, also with `.local`, `.lan`,
  `.home`, `.home.arpa`, `.internal`, `.fritz.box` or `.localdomain`. Any other name in the `Host` header gets 403, with the advice to use the
  IP address.
- **An old page saves nothing.** When the settings changed elsewhere, on the TV or in another browser, the page says so and shows them as they
  are now.
- **Another repository, no old token.** Changing the upstream repository without a new token removes the saved token. So a
  token never goes to a repository it was not made for.
- **The token is never sent back.** The page only says whether there is one.
- **Limits.** Test connection and the report run one at a time. Without a password or QR code each runs at most once a
  minute.
- **Headers.** No caching, no framing, and the referrer only goes to the receiver itself.
- **Not encrypted.** The page is plain HTTP on the own network. Who can read the traffic can read a new token.
