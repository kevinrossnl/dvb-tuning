# The enigma2 plugin

For developers of the enigma2 plugin "Channel Lists Update". The code is in `clients/`. Do you use a box? Read the [user
guide](../users/README.md).

## Pages

Start with [Architecture](architecture.md): the parts of the plugin and how they work together.

**The lists on the box**

- [Updating the lists on the box](updating-the-lists.md): how the plugin checks, installs and restores a list
- [The region or provider of a tuner](region-choice.md): how a tuner keeps its region when the names change
- [The update chain: from the sources to the box](update-chain.md): every step, and what `SHA256SUMS` protects

**Scans and contributions**

- [The automatic scan](automatic-scan.md): the quick scan, the full scan and when they run
- [New channels after an update](new-channels.md): the search that adds channels, and why nothing else changes
- [What is uploaded](what-is-uploaded.md): every field of a contribution
- [GitHub: sign-in, uploads and pull requests](github.md): how a contribution reaches the repository

**Screens and texts**

- [The setup screens](setup-screens.md): the screens on the TV and their rules
- [The settings page: protection](settings-page-protection.md): how the page for the phone is protected
- [Languages](languages.md): translations
- [Self-test as JSON](self-test-json.md): the format, and "Report problems"
- [Test: the lists from JSON](json-test.md): a setting to try the draft of the JSON lists

**Making a version**

- [Versions and compatibility](compatibility.md): what the plugin needs, and what must keep working
- [Tests](tests.md): which test file covers what
- [Releases](releases.md): what is in a release, and the changes per version
