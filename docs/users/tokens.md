# GitHub access for your receiver

You only need this to [contribute scans](contribute-scans.md). Updating the lists works without it.

The box keeps a key to your GitHub account, called a token. **On most boxes anyone in your home network can log in as
root, often without a password, and read it.** So choose the key that can do the least, and set a root password on the
box.

## Which token?

There are two ways to link the receiver:

| | Own token (safest) | Sign in with a code (easiest) |
|---|---|---|
| You do | Make a token on github.com and give it to the box | Type a code on your phone |
| Can change | Only your copy (fork) of this project | **All your public repositories** |
| Permissions | Contents and Pull requests, read and write | `public_repo`; GitHub has nothing smaller for this kind of sign-in |
| First upload | You press *Create pull request* once | Nothing to do |
| Ends | On the date you choose | When you revoke it |
| If someone steals it | They can change your fork | They can change every public repository you own |

Do you have other public repositories that matter to you? Then use your own token. Otherwise you can [sign in with
GitHub](sign-in-with-github.md).

A classic token with the scope `public_repo` also works. It has the same risk as the sign-in.

## Recommended: a fine-grained token for your fork only

1. Open `https://github.com/kevinrossnl/dvb-tuning` and press **Fork**. This makes your own copy of the project.
2. On GitHub, open Settings > Developer settings > Personal access tokens > **Fine-grained tokens** > Generate new token.
   Choose a name and an end date.
3. Under *Repository access* choose **Only select repositories**, and choose only your fork, `<you>/dvb-tuning`.
4. Under *Repository permissions* set **Contents** and **Pull requests** to *Read and write*. GitHub adds *Metadata*
   itself. Choose nothing else.
5. Copy the token; it starts with `github_pat_`. Give it to the box with your phone: *Contribute scans > GitHub* >
   BLUE, **Token via phone**. Paste it under **Or paste an access token** and press **Save**.
6. Press **Test connection**. It says whether the fork is there and whether the token can write to it.

After the first upload the status says **open the pull request on GitHub**. Open your fork on github.com, press
*Compare & pull request*, and then *Create pull request*. You do this once: later uploads update the same pull request.
After it is merged, the next change needs a new one.

When the token ends, make a new one and give it to the box in the same way.

## Update my fork automatically

This setting is in **Advanced** and is off by default.

- **Off:** now and then your fork is behind the project. The plugin then asks you to press **Sync fork** on github.com.
- **On:** the plugin updates the fork itself. For this the token also needs the permission to change workflow files.
  Workflow files run code on GitHub.

With your own token that extra permission is *Workflows: Read and write*, and it only counts for your fork. With the
sign-in or a classic token it is the scope `workflow`, and it counts for **all your public repositories**. When you
switch the setting on, the plugin asks you to link again.

**Test connection** and the self-test say whether the token has this permission. For a fine-grained token they say
"unknown", because GitHub does not tell.

## Where the token is kept

The token is in the file `/etc/enigma2/channellistsupdate.token`, which only root can read. The plugin never shows it
again and never writes it in a log or report. It only sends it to GitHub.

**The settings backup of your image has the token in it, as plain text.** OpenATV, OpenPLi and OpenViX copy all of
`/etc/enigma2/` to `enigma2settingsbackup.tar.gz`. So after you restore a backup, contributing goes on without linking
again. Treat such a backup like a password. Do you want to share it? Remove the link first.

## Stop, or after a leak

1. On the box choose *Contribute scans > GitHub > **Remove the link of this receiver***. On the phone page this is
   **Forget the token**. Removing the plugin also removes the token.
2. On GitHub, revoke it. Your own token: Settings > Developer settings > Personal access tokens. The sign-in: Settings >
   Applications > Authorized OAuth Apps.
3. You want to go on? Link again with a new token.

Always do step 2 when someone else may have seen the token or a backup. Only then a copy of it is useless.

What the plugin sends to GitHub: [GitHub: sign-in, uploads and pull requests](../plugin/github.md).
