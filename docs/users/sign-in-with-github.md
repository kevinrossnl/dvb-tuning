# Sign in with GitHub

This links your receiver to your GitHub account with a code, so that it can [contribute scans](contribute-scans.md).

**Know this first:** GitHub gives the receiver write access to **all your public repositories**, not only to your copy of
this project. On most boxes anyone in your home network can read this key. Do you have public repositories that matter
to you? Use [your own token](tokens.md#recommended-a-fine-grained-token-for-your-fork-only) instead.

1. On the TV open *Contribute scans > GitHub*. You also come here when you switch contributing on.
2. The TV shows a code and a QR code. Scan the QR code with your phone, or open `https://github.com/login/device`.
3. Log in to GitHub, or create a free account.
4. Type the code from the TV and press **Authorize**.

The TV goes on by itself when GitHub says yes. The code works for 15 minutes.

You can also start this on the [settings page](settings-page.md) on your phone. That is only possible when OpenWebif asks
for a password, or when you opened the page with the QR code.

**To stop:** choose *Contribute scans > GitHub > **Remove the link of this receiver***. Then revoke it on github.com:
Settings > Applications > Authorized OAuth Apps > Channel Lists Update. The link does not end by itself.

With **Update my fork automatically** on, the receiver may also change the workflow files of those repositories. The TV
says so before you sign in. See [Update my fork automatically](tokens.md#update-my-fork-automatically).

The technical side: [GitHub: sign-in, uploads and pull requests](../plugin/github.md#sign-in-with-github).
