# GitHub: sign-in, uploads and pull requests

The plugin sends a scan as a pull request from a fork in the user's own account. It uses the token of that user. What is
in the files: [What is uploaded](what-is-uploaded.md). Which token to choose: [GitHub access for your
receiver](../users/tokens.md).

## How a scan is contributed

1. The tool finds the fork of the user. With a sign-in or a classic token it makes the fork when there is none.
2. It writes the files to the branch `receiver/<name>` of the fork. A new branch starts at `main` of the project.
3. It opens a pull request to `main` of the project. Is there already an open one from that branch? Then the new commit
   updates it. So there is one open pull request per receiver.
4. The workflow `receiver-uploads` checks the pull request and merges it when it passes. The subject is
   `receiver: <account>/<name>: transponders (#N)`, or `transponders and services`.
5. The workflow then starts `tests` and `results` on `main`, because its own merge starts no other workflows.

To see if anything changed, the tool compares with the branch, or with `main` of the project when there is no branch.

## With a fine-grained token

Such a token only reaches the repositories chosen when it was made. Two steps are different:

- **It can not make the fork.** The user forks the project once on github.com. The tool and **Test connection** say so
  when the fork is missing.
- **It can not open the pull request**, because the project is not a repository of the user (403). The files are still
  written to the fork. The status says "open the pull request on GitHub", and the result gives the link:
  `https://github.com/<owner>/<repo>/compare/main...<you>:receiver/<name>?expand=1`.

Later uploads find that pull request and update it. After it was merged, the next change needs a new one.

## When the fork is behind

What happens is the choice of the user: **Update my fork automatically** (`sync_fork`), off by default. The plugin never
changes a saved value.

**Off.** The tool leaves the fork alone. GitHub normally accepts a branch that starts at `main` of the project, also when
the fork is behind. When GitHub refuses:

- A first upload starts at the old `main` of the fork. It only adds files, so that works.
- A later upload would give a merge conflict. The tool then removes the branch, opens no pull request, and asks the user
  to press **Sync fork** and upload again.

**On.** The tool brings the fork up to date before every new branch (`merge-upstream`). When the project changed a workflow
file, GitHub only allows this with the permission **workflow**:

- a classic token: the scope `workflow`;
- a fine-grained token: *Workflows: Read and write* on the fork;
- the sign-in: it asks for `workflow` only while this setting is on. So switching it on asks the user to link again.

When GitHub refuses, the upload still goes on where it can. An upload that needs the new fork stops, and the message names
the missing permission.

**The risk of `workflow`:** the token can change files that run code on GitHub, in every repository it can write to. For a
fine-grained token that is only the fork. For the sign-in and a classic token it is every public repository of the user.

GitHub tells the scopes of a classic token and of the sign-in. For a fine-grained token it does not, so **Test connection**
says "unknown" and the tool just tries.

## A branch that no longer fits

The tool removes the branch `receiver/<name>` and makes it again from `main` of the project when:

- GitHub reports a merge conflict for its open pull request; or
- it has no open pull request, while the project already has files of this receiver.

Removing the branch closes its pull request, and the upload opens a new one. With **Update my fork automatically** on, the
fork is updated first. When GitHub refuses that, the branch stays as it is and the message asks for **Sync fork**.

Can GitHub not merge a pull request that passes the check? Then `receiver-uploads` says so once in a comment, with the same
advice.

## Sign in with GitHub

This is GitHub's OAuth device flow, with the OAuth App "Channel Lists Update" of the project:

1. The receiver asks GitHub for a code (`POST https://github.com/login/device/code`). The scope is `public_repo`, plus
   `workflow` while **Update my fork automatically** is on.
2. The TV shows the code and a QR code of `https://github.com/login/device`.
3. The receiver asks for the token at the interval GitHub gives. The answer `slow_down` adds 5 seconds. The code expires
   after 15 minutes.
4. The token is saved in the token file, and the GitHub user (`GET /user`) becomes the owner of the fork.

These tokens do not expire. `public_repo` is the smallest scope an OAuth App can ask for this: write access to **all**
public repositories of the user.

The client ID is public and built in (`GITHUB_CLIENT_ID`); there is no client secret. A fork of the project can use its own
app: `github_client_id` in `[upload]` of the settings file. The screens do not show it, and saving keeps it. See
[Registering the OAuth App](../maintainers/configuration.md#registering-the-oauth-app-once-by-the-maintainer).

## The calls to GitHub

The server is always `https://api.github.com`; it is not a setting.

| Call | Why |
|---|---|
| `GET /user` | The account: owner of the fork, and the folder of the scan |
| `POST /repos/<upstream>/forks` | Make the fork |
| `POST /repos/<fork>/merge-upstream` | Bring the fork up to date |
| `POST`, `DELETE /repos/<fork>/git/refs` | The branch of the receiver |
| `GET`, `PUT /repos/<fork>/contents/...` | Read and write the files |
| `GET`, `POST /repos/<upstream>/pulls` | Find or open the pull request |

The lists themselves are downloaded from `raw.githubusercontent.com` without a token. Only when that answers 404 and a
token is set, the tool asks the contents API with it.

## How the token is protected

- It only goes into the `Authorization` header: never into a URL, an argument, the output or the log.
- It is not sent along when a server redirects to another host, or from https to http. A write is never redirected.
- It is in `/etc/enigma2/channellistsupdate.token`, mode 600. A backup of `/etc/enigma2` includes it.
- `state.json` keeps the user name and a fingerprint of the token: the first 16 hex digits of its SHA-256. The token can
  not be found from that.
- The self-test and the report leave it out.
- Nothing larger than 2 MB is read from the network. A download that takes longer than 120 seconds is given up and tried
  again later.

## Without the screens

1. Make a token, and fork the project when it is a fine-grained one.
2. On the box run `echo '<token>' > /etc/enigma2/channellistsupdate.token` and
   `chmod 600 /etc/enigma2/channellistsupdate.token`.
3. Fill in `name` and `region` in `/etc/enigma2/channellistsupdate.conf`. The example is
   `clients/common/channellistsupdate.conf.example`.
4. Run `channel-lists-update --test`.
